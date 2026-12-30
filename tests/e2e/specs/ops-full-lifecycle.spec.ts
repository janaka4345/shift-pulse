import { expect, test } from '@playwright/test';

import {
  generateEcP256KeyPair,
  generateUuidV7,
  seedE2EOrganization,
  signAttendancePayload,
  toCanonicalUtcIso,
  toDateTimeLocalValue,
} from '../helpers/stack-seed';

test.describe('Full-Stack Operations Lifecycle (Web + Edge + FastAPI + Postgres 18)', () => {
  test('sign-in -> Live Ops Board -> Work Site & Shift create/publish/claim -> offline Attendance sync -> Exception Review -> Timesheet approval', async ({
    page,
    request,
  }) => {
    const fixtures = seedE2EOrganization();

    // 1. Authenticate as Organization Admin via /ops/sign-in local test_jwks flow
    await page.goto('/ops/sign-in');
    await page.getByLabel('Work email').fill(fixtures.adminEmail);
    await page.getByRole('button', { name: 'Continue with Company Sign-In' }).click();

    const localTokenInput = page.getByLabel('Local session token');
    await expect(localTokenInput).toBeVisible();
    await localTokenInput.fill(fixtures.adminToken);
    await page.getByRole('button', { name: 'Start local session' }).click();

    // 2. Verify /ops Live Operations Board loads cleanly
    await expect(page).toHaveURL(/\/ops$/);
    await expect(
      page.getByRole('heading', { name: 'Live Shifts Timeline' }),
    ).toBeVisible();
    await expect(page.getByText('Checked In')).toBeVisible();
    await expect(page.getByText('Needs Review')).toBeVisible();

    // 3. Create Client Tenant & Work Site with circular Geofence via /ops/sites
    await page.goto('/ops/sites');
    await expect(page.getByRole('heading', { name: 'Client Tenants' })).toBeVisible();

    await page.getByLabel('Client Tenant name').fill('Harbor Cold Logistics');
    await page.getByLabel('Short code').fill('harbor-cold');
    await page.getByRole('button', { name: 'Add Client Tenant' }).click();
    await expect(page.getByText('Client Tenant added.')).toBeVisible();
    await expect(page.getByText('Harbor Cold Logistics')).toBeVisible();

    await page.getByRole('button', { name: 'New Work Site' }).click();
    await page.getByPlaceholder('Metro Depot B2').fill('Metro Depot B2');
    await page.getByPlaceholder('220 Freight Ave').fill('220 Freight Ave');
    await page.getByRole('button', { name: 'Create Work Site' }).click();
    await expect(
      page.getByText('Work Site created with circular Geofence.'),
    ).toBeVisible();
    await expect(page.getByRole('button', { name: /Metro Depot B2/ })).toBeVisible();

    // 4. Create & publish two Shifts via /ops/roster (anchored around current time)
    const now = Date.now();
    const shiftStart = new Date(now - 2 * 60 * 60 * 1000);
    const shiftEnd = new Date(now + 2 * 60 * 60 * 1000);
    const startLocal = toDateTimeLocalValue(shiftStart);
    const endLocal = toDateTimeLocalValue(shiftEnd);

    await page.goto('/ops/roster');
    await expect(page.getByRole('heading', { name: 'Create Draft Shift' })).toBeVisible();

    // Shift A: will receive an out-of-geofence offline Attendance Event -> Exception Review
    await page.getByLabel('Required role').fill('Stockroom Associate');
    await page.getByLabel('Start').fill(startLocal);
    await page.getByLabel('End').fill(endLocal);
    await page.getByRole('button', { name: 'Create Shift' }).click();
    await expect(page.getByText('Draft Shift created.')).toBeVisible();
    await expect(page.getByText('Stockroom Associate')).toBeVisible();

    // Shift B: will receive verified in-geofence Check-In + Check-Out -> Pending Timesheet -> Approve
    await page.getByLabel('Required role').fill('Dock Receiver');
    await page.getByLabel('Start').fill(startLocal);
    await page.getByLabel('End').fill(endLocal);
    await page.getByRole('button', { name: 'Create Shift' }).click();
    await expect(page.getByText('Dock Receiver')).toBeVisible();

    // Publish both Draft Shifts via the UI
    const publishButtons = page.getByRole('button', { name: 'Publish Shift' });
    await expect(publishButtons).toHaveCount(2);
    await publishButtons.first().click();
    await expect(page.getByText('Shift published.')).toBeVisible();
    await expect(publishButtons).toHaveCount(1);
    await publishButtons.first().click();
    await expect(publishButtons).toHaveCount(0);

    // Fetch Shift IDs through the Caddy edge API as Worker
    const workerHeaders = {
      authorization: `Bearer ${fixtures.workerToken}`,
      'content-type': 'application/json',
    };
    const shiftsRes = await request.get('/api/v1/shifts', {
      headers: workerHeaders,
    });
    expect(shiftsRes.status()).toBe(200);
    const shiftsBody = (await shiftsRes.json()) as {
      items: Array<{ id: string; role_required: string; status: string }>;
    };
    const exceptionShift = shiftsBody.items.find(
      (s) => s.role_required === 'Stockroom Associate',
    );
    const cleanShift = shiftsBody.items.find(
      (s) => s.role_required === 'Dock Receiver',
    );
    expect(exceptionShift).toBeDefined();
    expect(cleanShift).toBeDefined();

    // 5. Worker claims both published Shifts atomically through Caddy edge
    for (const shift of [exceptionShift!, cleanShift!]) {
      const claimRes = await request.post(`/api/v1/shifts/${shift.id}/claim`, {
        headers: workerHeaders,
      });
      expect(claimRes.status()).toBe(200);
      const claimed = (await claimRes.json()) as {
        status: string;
        assigned_worker_id: string;
      };
      expect(claimed.status).toBe('ASSIGNED');
      expect(claimed.assigned_worker_id).toBe(fixtures.workerUserId);
    }

    // Re-claiming an already assigned Shift must fail with 409 Conflict
    const doubleClaim = await request.post(
      `/api/v1/shifts/${exceptionShift!.id}/claim`,
      { headers: workerHeaders },
    );
    expect(doubleClaim.status()).toBe(409);

    // 6. Worker enrolls an EC P-256 software test device key
    const keyPair = generateEcP256KeyPair();
    const deviceRes = await request.post('/api/v1/devices', {
      headers: workerHeaders,
      data: {
        device_identifier: 'e2e-playwright-device-01',
        platform: 'android',
        public_key_pem: keyPair.publicKeyPem,
        storage_mode: 'software_test',
      },
    });
    expect(deviceRes.status()).toBe(201);
    const device = (await deviceRes.json()) as { id: string };

    // 7. Offline Attendance Event sync (out-of-geofence) -> Exception Review + idempotent replay
    const conflictEventId = generateUuidV7();
    const conflictRecordedAt = toCanonicalUtcIso(new Date(now - 75 * 60 * 1000));
    const conflictInput = {
      event_id: conflictEventId,
      shift_id: exceptionShift!.id,
      event_type: 'CHECK_IN' as const,
      client_recorded_at: conflictRecordedAt,
      monotonic_uptime_ms: 42000,
      // ~5 km away from 12.9716, 77.5946 -> geofence_out_of_range
      lat: 13.0166,
      lng: 77.5946,
      accuracy_meters: 12.5,
      biometric_verified: true,
      device_id: device.id,
      exception_note: 'Basement stockroom GPS drift',
    };
    const conflictSignature = signAttendancePayload(
      keyPair.privateKeyPem,
      conflictInput,
    );

    const conflictSyncRes = await request.post('/api/v1/sync/attendance', {
      headers: workerHeaders,
      data: {
        events: [{ ...conflictInput, signature: conflictSignature, is_online: false }],
      },
    });
    expect(conflictSyncRes.status()).toBe(200);
    const conflictSyncBody = (await conflictSyncRes.json()) as {
      results: Array<{
        status: string;
        reasons: string[];
        shift_status: string;
      }>;
    };
    expect(conflictSyncBody.results[0].status).toBe('conflict_flagged');
    expect(conflictSyncBody.results[0].reasons).toContain('geofence_out_of_range');
    expect(conflictSyncBody.results[0].shift_status).toBe('EXCEPTION_REVIEW');

    // Replaying the exact same UUIDv7 event must return HTTP 200 duplicate (idempotent)
    const replayRes = await request.post('/api/v1/sync/attendance', {
      headers: workerHeaders,
      data: {
        events: [{ ...conflictInput, signature: conflictSignature, is_online: false }],
      },
    });
    expect(replayRes.status()).toBe(200);
    const replayBody = (await replayRes.json()) as {
      results: Array<{ status: string }>;
    };
    expect(replayBody.results[0].status).toBe('duplicate');

    // 8. Clean offline Check-In + Check-Out -> COMPLETED + derived PENDING_APPROVAL Timesheet
    const checkInInput = {
      event_id: generateUuidV7(),
      shift_id: cleanShift!.id,
      event_type: 'CHECK_IN' as const,
      client_recorded_at: toCanonicalUtcIso(new Date(now - 90 * 60 * 1000)),
      monotonic_uptime_ms: 50000,
      lat: 12.9716,
      lng: 77.5946,
      accuracy_meters: 8.5,
      biometric_verified: true,
      device_id: device.id,
      exception_note: null,
    };
    const checkOutInput = {
      event_id: generateUuidV7(),
      shift_id: cleanShift!.id,
      event_type: 'CHECK_OUT' as const,
      client_recorded_at: toCanonicalUtcIso(new Date(now - 10 * 60 * 1000)),
      monotonic_uptime_ms: 5300000,
      lat: 12.9716,
      lng: 77.5946,
      accuracy_meters: 9.5,
      biometric_verified: true,
      device_id: device.id,
      exception_note: null,
    };
    const cleanSyncRes = await request.post('/api/v1/sync/attendance', {
      headers: workerHeaders,
      data: {
        events: [
          {
            ...checkInInput,
            signature: signAttendancePayload(keyPair.privateKeyPem, checkInInput),
            is_online: false,
          },
          {
            ...checkOutInput,
            signature: signAttendancePayload(keyPair.privateKeyPem, checkOutInput),
            is_online: false,
          },
        ],
      },
    });
    expect(cleanSyncRes.status()).toBe(200);
    const cleanSyncBody = (await cleanSyncRes.json()) as {
      results: Array<{
        status: string;
        shift_status: string;
        timesheet_id: string | null;
      }>;
    };
    expect(cleanSyncBody.results[0].status).toBe('accepted');
    expect(cleanSyncBody.results[0].shift_status).toBe('IN_PROGRESS');
    expect(cleanSyncBody.results[1].status).toBe('accepted');
    expect(cleanSyncBody.results[1].shift_status).toBe('COMPLETED');
    expect(cleanSyncBody.results[1].timesheet_id).toBeTruthy();

    // 9. Manager resolves Exception Review in /ops/exceptions (with dual timestamps)
    await page.goto('/ops/exceptions');
    await expect(
      page.getByText('Metro Depot B2 — Stockroom Associate'),
    ).toBeVisible();
    await expect(page.getByText('Recorded on phone')).toBeVisible();
    await expect(page.getByText('Received by system')).toBeVisible();
    await expect(page.getByText('Basement stockroom GPS drift')).toBeVisible();

    await page.getByRole('button', { name: 'Approve Event' }).click();
    await expect(
      page.getByText('Exception Review approved and Timesheet updated.'),
    ).toBeVisible();
    await expect(page.getByText('All Exception Reviews are clear')).toBeVisible();

    // 10. Manager approves derived Timesheet in /ops/timesheets
    await page.goto('/ops/timesheets');
    await expect(page.getByRole('heading', { name: /Derived Timesheets \(2\)/ })).toBeVisible();
    const approveTimesheetBtn = page.getByRole('button', {
      name: 'Approve Timesheet',
    });
    await expect(approveTimesheetBtn).toHaveCount(1);
    await approveTimesheetBtn.click();
    await expect(page.getByText('Timesheet approved for payroll.')).toBeVisible();
    await expect(approveTimesheetBtn).toHaveCount(0);

    // 11. Confirm /ops Live Operations Board reflects the active site and shifts
    await page.goto('/ops');
    await expect(page.getByText('Metro Depot B2').first()).toBeVisible();
  });
});
