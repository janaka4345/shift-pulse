import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { LiveOpsBoard } from '@/components/ops/live-ops-board';
import {
  OpsApiError,
  type AttendanceEvent,
  type ClientTenant,
  type CurrentPrincipal,
  type Shift,
  type WorkSite,
} from '@/lib/ops/types';

const BANNED_JARGON =
  /\b(WorkOS|AuthKit|SAML|OIDC|PKCE|PostgreSQL|RLS|ECDSA|SSE|Clock skew|Sync Conflict|Device claimed|Server received)\b/i;

const NOW = Date.parse('2026-12-29T10:00:00Z');

const TENANTS: ClientTenant[] = [
  {
    id: 'tenant-1',
    org_id: 'org-1',
    name: 'Northgate Retail',
    slug: 'northgate-retail',
    is_active: true,
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
];

const SITES: WorkSite[] = [
  {
    id: 'site-1',
    org_id: 'org-1',
    client_tenant_id: 'tenant-1',
    name: 'Midtown Retail Flagship',
    address: '100 Main St',
    latitude: 40.75,
    longitude: -73.98,
    radius_meters: 100,
    timezone: 'UTC',
    is_active: true,
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
];

const SHIFTS: Shift[] = [
  {
    id: 'shift-exc-1',
    org_id: 'org-1',
    client_tenant_id: 'tenant-1',
    work_site_id: 'site-1',
    assigned_worker_id: 'worker-aaaa1111',
    role_required: 'Stockroom Lead',
    starts_at: '2026-12-29T08:00:00Z',
    ends_at: '2026-12-29T16:00:00Z',
    pay_rate_cents: 2500,
    currency: 'USD',
    status: 'EXCEPTION_REVIEW',
    version: 3,
    notes: null,
    created_at: '2026-12-28T00:00:00Z',
    updated_at: '2026-12-29T08:15:00Z',
  },
  {
    id: 'shift-live-2',
    org_id: 'org-1',
    client_tenant_id: 'tenant-1',
    work_site_id: 'site-1',
    assigned_worker_id: 'worker-bbbb2222',
    role_required: 'Cashier',
    starts_at: '2026-12-29T09:00:00Z',
    ends_at: '2026-12-29T17:00:00Z',
    pay_rate_cents: 2200,
    currency: 'USD',
    status: 'IN_PROGRESS',
    version: 2,
    notes: null,
    created_at: '2026-12-28T00:00:00Z',
    updated_at: '2026-12-29T09:01:00Z',
  },
];

const EVENTS: AttendanceEvent[] = [
  {
    id: 'att-1',
    org_id: 'org-1',
    event_id: 'ev-1',
    shift_id: 'shift-exc-1',
    worker_id: 'worker-aaaa1111',
    device_id: 'dev-1',
    event_type: 'CHECK_IN',
    client_recorded_at: '2026-12-29T07:59:10Z',
    server_received_at: '2026-12-29T08:13:20Z',
    monotonic_uptime_ms: 1000,
    lat: 40.7515,
    lng: -73.98,
    accuracy_meters: 15,
    distance_meters: 165,
    biometric_verified: true,
    sync_status: 'CONFLICT',
    conflict_reasons: ['geofence_out_of_range', 'clock_skew_online_drift'],
    exception_note: 'Basement stockroom had no signal',
  },
];

const DISPATCHER: CurrentPrincipal = {
  user_id: 'u-disp',
  org_id: 'org-1',
  role: 'ops_dispatcher',
  email: 'dispatch@northgate.com',
  permissions: [
    'org:read',
    'tenant:read',
    'site:read',
    'shift:read',
    'shift:write',
    'attendance:read',
    'exception:read',
    'exception:resolve',
    'timesheet:read',
  ],
};

function renderBoard(
  overrides?: Partial<React.ComponentProps<typeof LiveOpsBoard>>,
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <LiveOpsBoard
        principal={DISPATCHER}
        tenants={TENANTS}
        sites={SITES}
        shifts={SHIFTS}
        attendanceEvents={EVENTS}
        nowMs={NOW}
        onResolveException={vi.fn().mockResolvedValue(undefined)}
        onApproveShift={vi.fn().mockResolvedValue(undefined)}
        onPublishShift={vi.fn().mockResolvedValue(undefined)}
        {...overrides}
      />
    </QueryClientProvider>,
  );
}

describe('Live Operations Board (Variant B Split Timeline & Docked Exception Triage)', () => {
  it('renders KPI strip, 8h/24h/7d horizon switcher, Now cursor, dual timestamps, and plain-language copy', async () => {
    const user = userEvent.setup();
    const { container } = renderBoard();

    // Horizon controls
    const btn8h = screen.getByRole('button', { name: '8h' });
    const btn24h = screen.getByRole('button', { name: '24h' });
    const btn7d = screen.getByRole('button', { name: '7d' });
    expect(btn8h).toHaveAttribute('aria-pressed', 'true');

    await user.click(btn24h);
    expect(btn24h).toHaveAttribute('aria-pressed', 'true');
    await user.click(btn7d);
    expect(btn7d).toHaveAttribute('aria-pressed', 'true');

    // Live Now cursor present
    expect(screen.getByText('Now')).toBeInTheDocument();

    // Docked Exception Triage defaults to EXCEPTION_REVIEW shift with dual timestamps & plain-language reasons
    expect(screen.getByText(/Recorded on phone/i)).toBeInTheDocument();
    expect(screen.getByText(/Received by system/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Outside Work Site check-in area/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Time mismatch between phone and system/i),
    ).toBeInTheDocument();

    // Zero banned jargon anywhere in the rendered board
    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });

  it('calls onResolveException with optimistic shift_version and handles 409 Conflict cleanly', async () => {
    const user = userEvent.setup();
    const onResolveException = vi.fn().mockRejectedValueOnce(
      new OpsApiError({
        type: 'https://shiftpulse.io/problems/conflict',
        title: 'Version conflict',
        status: 409,
        detail: 'Shift version mismatch',
      }),
    );

    renderBoard({ onResolveException });

    await user.click(screen.getByRole('button', { name: /Approve Event/i }));

    await waitFor(() => {
      expect(onResolveException).toHaveBeenCalledWith(
        'shift-exc-1',
        expect.objectContaining({
          shift_version: 3,
        }),
      );
    });

    expect(
      await screen.findByText(/updated by another manager/i),
    ).toBeInTheDocument();
  });
});
