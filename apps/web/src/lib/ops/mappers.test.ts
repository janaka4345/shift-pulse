import { describe, expect, it } from 'vitest';

import {
  formatConflictReason,
  formatCurrencyCents,
  formatRoleLabel,
  mapShiftToVisualStatus,
} from '@/lib/ops/mappers';
import type { ConflictReason, Shift } from '@/lib/ops/types';

const BASE_SHIFT: Shift = {
  id: 'shift-1',
  org_id: 'org-1',
  client_tenant_id: 'tenant-1',
  work_site_id: 'site-1',
  assigned_worker_id: 'worker-1',
  role_required: 'Receiving Associate',
  starts_at: '2026-12-29T08:00:00Z',
  ends_at: '2026-12-29T16:00:00Z',
  pay_rate_cents: 2450,
  currency: 'USD',
  status: 'ASSIGNED',
  version: 1,
  notes: null,
  created_at: '2026-12-28T10:00:00Z',
  updated_at: '2026-12-28T10:00:00Z',
};

describe('Ops domain mappers & plain-language rules', () => {
  it('maps Shift lifecycle states into the 7-state WCAG visual status matrix', () => {
    const beforeStart = Date.parse('2026-12-29T07:45:00Z');
    const twentyMinsLate = Date.parse('2026-12-29T08:20:00Z');

    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'IN_PROGRESS' }, beforeStart),
    ).toBe('checked_in');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'EXCEPTION_REVIEW' }, beforeStart),
    ).toBe('sync_conflict');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'BACKFILL_IN_PROGRESS' }, beforeStart),
    ).toBe('backfill_active');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'NO_SHOW_RISK' }, beforeStart),
    ).toBe('late');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'ASSIGNED' }, twentyMinsLate),
    ).toBe('late');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'PUBLISHED', assigned_worker_id: null }, beforeStart),
    ).toBe('open');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'COMPLETED' }, beforeStart),
    ).toBe('completed');
    expect(
      mapShiftToVisualStatus({ ...BASE_SHIFT, status: 'APPROVED' }, beforeStart),
    ).toBe('completed');
  });

  it('translates all ConflictReason codes into plain operational language without jargon', () => {
    const allReasons: ConflictReason[] = [
      'geofence_out_of_range',
      'gps_unavailable',
      'gps_poor_accuracy',
      'clock_skew_out_of_window',
      'clock_skew_online_drift',
      'shift_reassigned',
      'shift_already_completed',
      'shift_already_approved',
      'shift_invalid_state',
      'biometric_not_verified',
    ];

    for (const reason of allReasons) {
      const label = formatConflictReason(reason);
      expect(label.length).toBeGreaterThan(5);
      expect(label).not.toMatch(/clock skew|sync conflict|ecdsa|rls|workos|sse/i);
    }

    expect(formatConflictReason('geofence_out_of_range')).toContain('Work Site');
    expect(formatConflictReason('clock_skew_online_drift')).toContain('Time mismatch');
  });

  it('formats canonical Glossary role labels and pay rates', () => {
    expect(formatRoleLabel('org_admin')).toBe('Organization Admin');
    expect(formatRoleLabel('ops_dispatcher')).toBe('Ops Dispatcher');
    expect(formatRoleLabel('site_manager')).toBe('Site Manager');
    expect(formatRoleLabel('payroll_admin')).toBe('Payroll Admin');
    expect(formatRoleLabel('worker')).toBe('Worker');
    expect(formatCurrencyCents(2450, 'USD')).toBe('$24.50');
  });
});
