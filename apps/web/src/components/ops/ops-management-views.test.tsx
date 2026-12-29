import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { RosterManager } from '@/components/ops/roster-manager';
import { SitesManager } from '@/components/ops/sites-manager';
import { TimesheetsManager } from '@/components/ops/timesheets-manager';
import type {
  ClientTenant,
  CurrentPrincipal,
  Shift,
  Timesheet,
  WorkSite,
} from '@/lib/ops/types';

const BANNED_JARGON =
  /\b(WorkOS|AuthKit|SAML|OIDC|PKCE|PostgreSQL|RLS|ECDSA|SSE|Clock skew|Sync Conflict|Device claimed|Server received)\b/i;

const ORG_ADMIN: CurrentPrincipal = {
  user_id: 'u-admin',
  org_id: 'org-1',
  role: 'org_admin',
  email: 'admin@northgate.com',
  permissions: [
    'org:read',
    'org:write',
    'tenant:read',
    'tenant:write',
    'site:read',
    'site:write',
    'shift:read',
    'shift:write',
    'attendance:read',
    'exception:read',
    'exception:resolve',
    'timesheet:read',
    'timesheet:approve',
  ],
};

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

const PAYROLL_ADMIN: CurrentPrincipal = {
  user_id: 'u-pay',
  org_id: 'org-1',
  role: 'payroll_admin',
  email: 'payroll@northgate.com',
  permissions: [
    'org:read',
    'tenant:read',
    'site:read',
    'shift:read',
    'attendance:read',
    'timesheet:read',
    'timesheet:approve',
  ],
};

const TENANTS: ClientTenant[] = [
  {
    id: 'tenant-1',
    org_id: 'org-1',
    name: 'Northgate Logistics',
    slug: 'northgate-logistics',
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
    name: 'Northgate Dock A',
    address: '42 Harbor Way',
    latitude: 12.9716,
    longitude: 77.5946,
    radius_meters: 100,
    timezone: 'UTC',
    is_active: true,
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
];

const SHIFTS: Shift[] = [
  {
    id: 'shift-draft-1',
    org_id: 'org-1',
    client_tenant_id: 'tenant-1',
    work_site_id: 'site-1',
    assigned_worker_id: null,
    role_required: 'Dock Operator',
    starts_at: '2026-12-30T08:00:00Z',
    ends_at: '2026-12-30T16:00:00Z',
    pay_rate_cents: 2400,
    currency: 'USD',
    status: 'DRAFT',
    version: 1,
    notes: null,
    created_at: '2026-12-28T00:00:00Z',
    updated_at: '2026-12-28T00:00:00Z',
  },
  {
    id: 'shift-completed-2',
    org_id: 'org-1',
    client_tenant_id: 'tenant-1',
    work_site_id: 'site-1',
    assigned_worker_id: 'worker-11112222',
    role_required: 'Forklift Lead',
    starts_at: '2026-12-29T06:00:00Z',
    ends_at: '2026-12-29T14:00:00Z',
    pay_rate_cents: 2800,
    currency: 'USD',
    status: 'COMPLETED',
    version: 4,
    notes: null,
    created_at: '2026-12-28T00:00:00Z',
    updated_at: '2026-12-29T14:05:00Z',
  },
];

const TIMESHEETS: Timesheet[] = [
  {
    id: 'ts-1',
    org_id: 'org-1',
    shift_id: 'shift-completed-2',
    worker_id: 'worker-11112222',
    client_tenant_id: 'tenant-1',
    work_site_id: 'site-1',
    check_in_at: '2026-12-29T06:00:00Z',
    check_out_at: '2026-12-29T14:00:00Z',
    scheduled_minutes: 480,
    worked_minutes: 480,
    unpaid_break_minutes: 30,
    payable_minutes: 450,
    payable_hours: '7.50',
    pay_rate_cents: 2800,
    gross_pay_cents: 21000,
    currency: 'USD',
    status: 'PENDING_APPROVAL',
    resolution_note: null,
    approved_by_user_id: null,
    approved_at: null,
    version: 2,
    created_at: '2026-12-29T14:05:00Z',
    updated_at: '2026-12-29T14:05:00Z',
  },
];

describe('Ops Management Views (Sites, Roster & Timesheets)', () => {
  it('enforces role write permissions on Client Tenants and Work Site Geofence editor', async () => {
    const user = userEvent.setup();
    const onUpdateWorkSite = vi.fn().mockResolvedValue(undefined);

    const { container, rerender } = render(
      <SitesManager
        principal={DISPATCHER}
        tenants={TENANTS}
        sites={SITES}
        onCreateTenant={vi.fn()}
        onDeactivateTenant={vi.fn()}
        onCreateWorkSite={vi.fn()}
        onUpdateWorkSite={onUpdateWorkSite}
      />,
    );

    // Ops Dispatcher has read-only access to Client Tenants & Work Sites
    expect(
      screen.queryByRole('button', { name: /Save Check-In Area/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: /Add Client Tenant/i }),
    ).not.toBeInTheDocument();

    // Organization Admin can edit Geofence and save
    rerender(
      <SitesManager
        principal={ORG_ADMIN}
        tenants={TENANTS}
        sites={SITES}
        onCreateTenant={vi.fn()}
        onDeactivateTenant={vi.fn()}
        onCreateWorkSite={vi.fn()}
        onUpdateWorkSite={onUpdateWorkSite}
      />,
    );

    const saveBtn = screen.getByRole('button', { name: /Save Check-In Area/i });
    await user.click(saveBtn);

    await waitFor(() => {
      expect(onUpdateWorkSite).toHaveBeenCalledWith(
        'site-1',
        expect.objectContaining({ radius_meters: 100 }),
      );
    });

    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });

  it('publishes a DRAFT Shift with optimistic version in RosterManager', async () => {
    const user = userEvent.setup();
    const onPublishShift = vi.fn().mockResolvedValue(undefined);

    const { container } = render(
      <RosterManager
        principal={DISPATCHER}
        tenants={TENANTS}
        sites={SITES}
        shifts={SHIFTS}
        onCreateShift={vi.fn()}
        onPublishShift={onPublishShift}
        onAssignShift={vi.fn()}
      />,
    );

    await user.click(screen.getByRole('button', { name: /Publish Shift/i }));

    await waitFor(() => {
      expect(onPublishShift).toHaveBeenCalledWith('shift-draft-1', 1);
    });

    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });

  it('allows Payroll Admin to approve Pending Timesheets and hides approval for Ops Dispatcher', async () => {
    const user = userEvent.setup();
    const onApproveTimesheet = vi.fn().mockResolvedValue(undefined);

    const { container, rerender } = render(
      <TimesheetsManager
        principal={DISPATCHER}
        sites={SITES}
        shifts={SHIFTS}
        timesheets={TIMESHEETS}
        onApproveTimesheet={onApproveTimesheet}
      />,
    );

    expect(
      screen.queryByRole('button', { name: /Approve Timesheet/i }),
    ).not.toBeInTheDocument();

    rerender(
      <TimesheetsManager
        principal={PAYROLL_ADMIN}
        sites={SITES}
        shifts={SHIFTS}
        timesheets={TIMESHEETS}
        onApproveTimesheet={onApproveTimesheet}
      />,
    );

    expect(screen.getAllByText('7.50 h').length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('$210.00').length).toBeGreaterThanOrEqual(2);

    await user.click(
      screen.getByRole('button', { name: /Approve Timesheet/i }),
    );

    await waitFor(() => {
      expect(onApproveTimesheet).toHaveBeenCalledWith('shift-completed-2', {
        shift_version: 4,
        timesheet_version: 2,
      });
    });

    expect(container.textContent ?? '').not.toMatch(BANNED_JARGON);
  });
});
