import {
  OpsApiError,
  type AttendanceEvent,
  type ClientTenant,
  type CurrentPrincipal,
  type ProblemDetail,
  type Shift,
  type ShiftApprovalResponse,
  type ShiftStatus,
  type Timesheet,
  type WorkSite,
} from '@/lib/ops/types';

export const opsQueryKeys = {
  all: ['ops'] as const,
  me: () => ['ops', 'me'] as const,
  clientTenants: () => ['ops', 'client-tenants'] as const,
  workSites: (clientTenantId?: string) =>
    clientTenantId
      ? (['ops', 'work-sites', clientTenantId] as const)
      : (['ops', 'work-sites'] as const),
  shifts: (filters?: {
    status_filter?: ShiftStatus;
    work_site_id?: string;
    client_tenant_id?: string;
  }) =>
    filters
      ? (['ops', 'shifts', filters] as const)
      : (['ops', 'shifts'] as const),
  attendance: (shiftId?: string) =>
    shiftId
      ? (['ops', 'attendance', shiftId] as const)
      : (['ops', 'attendance'] as const),
  timesheets: () => ['ops', 'timesheets'] as const,
};

async function opsFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has('accept')) {
    headers.set('accept', 'application/json');
  }
  if (init.body && !headers.has('content-type')) {
    headers.set('content-type', 'application/json');
  }

  const res = await fetch(`/api/ops/${path.replace(/^\/+/, '')}`, {
    ...init,
    headers,
    credentials: 'same-origin',
    cache: 'no-store',
  });

  if (!res.ok) {
    let problem: ProblemDetail = {
      type: 'https://shiftpulse.io/problems/error',
      title: res.statusText || 'Request failed',
      status: res.status,
      detail: 'Something went wrong while contacting the server.',
    };
    try {
      const parsed = (await res.json()) as Partial<ProblemDetail>;
      problem = {
        type: parsed.type ?? problem.type,
        title: parsed.title ?? problem.title,
        status: parsed.status ?? res.status,
        detail: parsed.detail ?? problem.detail,
        errors: parsed.errors ?? null,
      };
    } catch {
      // Keep default problem detail
    }
    throw new OpsApiError(problem);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export async function fetchMe(): Promise<CurrentPrincipal> {
  return opsFetch<CurrentPrincipal>('auth/me');
}

export async function listClientTenants(): Promise<ClientTenant[]> {
  const data = await opsFetch<{ items: ClientTenant[] }>('client-tenants');
  return data.items;
}

export async function createClientTenant(input: {
  name: string;
  slug: string;
}): Promise<ClientTenant> {
  return opsFetch<ClientTenant>('client-tenants', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export async function updateClientTenant(
  id: string,
  input: { name?: string; slug?: string; is_active?: boolean },
): Promise<ClientTenant> {
  return opsFetch<ClientTenant>(`client-tenants/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  });
}

export async function deactivateClientTenant(id: string): Promise<ClientTenant> {
  return opsFetch<ClientTenant>(
    `client-tenants/${encodeURIComponent(id)}/deactivate`,
    { method: 'POST' },
  );
}

export async function listWorkSites(
  clientTenantId?: string,
): Promise<WorkSite[]> {
  const qs = clientTenantId
    ? `?client_tenant_id=${encodeURIComponent(clientTenantId)}`
    : '';
  const data = await opsFetch<{ items: WorkSite[] }>(`work-sites${qs}`);
  return data.items;
}

export async function createWorkSite(input: {
  client_tenant_id: string;
  name: string;
  address: string;
  latitude: number;
  longitude: number;
  radius_meters: number;
  timezone: string;
}): Promise<WorkSite> {
  return opsFetch<WorkSite>('work-sites', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export async function updateWorkSite(
  id: string,
  input: Partial<{
    name: string;
    address: string;
    latitude: number;
    longitude: number;
    radius_meters: number;
    timezone: string;
    is_active: boolean;
  }>,
): Promise<WorkSite> {
  return opsFetch<WorkSite>(`work-sites/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  });
}

export async function listShifts(filters?: {
  status_filter?: ShiftStatus;
  work_site_id?: string;
  client_tenant_id?: string;
}): Promise<Shift[]> {
  const params = new URLSearchParams();
  if (filters?.status_filter) params.set('status_filter', filters.status_filter);
  if (filters?.work_site_id) params.set('work_site_id', filters.work_site_id);
  if (filters?.client_tenant_id) {
    params.set('client_tenant_id', filters.client_tenant_id);
  }
  const qs = params.toString() ? `?${params.toString()}` : '';
  const data = await opsFetch<{ items: Shift[] }>(`shifts${qs}`);
  return data.items;
}

export async function createShift(input: {
  work_site_id: string;
  role_required: string;
  starts_at: string;
  ends_at: string;
  pay_rate_cents: number;
  currency?: string;
  notes?: string | null;
}): Promise<Shift> {
  return opsFetch<Shift>('shifts', {
    method: 'POST',
    body: JSON.stringify({
      currency: 'USD',
      ...input,
    }),
  });
}

export async function updateShift(
  id: string,
  input: {
    version: number;
    role_required?: string;
    starts_at?: string;
    ends_at?: string;
    pay_rate_cents?: number;
    notes?: string | null;
  },
): Promise<Shift> {
  return opsFetch<Shift>(`shifts/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  });
}

export async function publishShift(
  id: string,
  version: number,
): Promise<Shift> {
  return opsFetch<Shift>(`shifts/${encodeURIComponent(id)}/publish`, {
    method: 'POST',
    body: JSON.stringify({ version }),
  });
}

export async function assignShift(
  id: string,
  input: { worker_id: string; version: number },
): Promise<Shift> {
  return opsFetch<Shift>(`shifts/${encodeURIComponent(id)}/assign`, {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export async function approveShift(
  id: string,
  input: {
    shift_version: number;
    timesheet_version?: number | null;
    unpaid_break_minutes?: number | null;
    resolution_note?: string | null;
  },
): Promise<ShiftApprovalResponse> {
  return opsFetch<ShiftApprovalResponse>(
    `shifts/${encodeURIComponent(id)}/approve`,
    {
      method: 'POST',
      body: JSON.stringify(input),
    },
  );
}

export async function listAttendanceEvents(filters?: {
  shift_id?: string;
  sync_status?: 'ACCEPTED' | 'CONFLICT';
}): Promise<AttendanceEvent[]> {
  const params = new URLSearchParams();
  if (filters?.shift_id) params.set('shift_id', filters.shift_id);
  if (filters?.sync_status) params.set('sync_status', filters.sync_status);
  const qs = params.toString() ? `?${params.toString()}` : '';
  const data = await opsFetch<{ items: AttendanceEvent[] }>(
    `attendance/events${qs}`,
  );
  return data.items;
}

export async function resolveException(
  shiftId: string,
  input: {
    shift_version: number;
    timesheet_version?: number | null;
    check_in_at: string;
    check_out_at: string;
    unpaid_break_minutes: number;
    resolution_note: string;
    worker_id?: string | null;
  },
): Promise<ShiftApprovalResponse> {
  return opsFetch<ShiftApprovalResponse>(
    `exceptions/${encodeURIComponent(shiftId)}/resolve`,
    {
      method: 'POST',
      body: JSON.stringify(input),
    },
  );
}

export async function listTimesheets(): Promise<Timesheet[]> {
  const data = await opsFetch<{ items: Timesheet[] }>('timesheets');
  return data.items;
}
