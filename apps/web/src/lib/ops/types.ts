export type Role =
  | 'org_admin'
  | 'ops_dispatcher'
  | 'site_manager'
  | 'payroll_admin'
  | 'worker';

export type ShiftStatus =
  | 'DRAFT'
  | 'PUBLISHED'
  | 'ASSIGNED'
  | 'IN_PROGRESS'
  | 'NO_SHOW_RISK'
  | 'BACKFILL_IN_PROGRESS'
  | 'COMPLETED'
  | 'EXCEPTION_REVIEW'
  | 'DISPUTED'
  | 'APPROVED'
  | 'LOCKED_FOR_PAYROLL';

export type AttendanceEventType = 'CHECK_IN' | 'CHECK_OUT';
export type SyncStatus = 'ACCEPTED' | 'CONFLICT';
export type TimesheetStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'LOCKED_FOR_PAYROLL';

export type ConflictReason =
  | 'geofence_out_of_range'
  | 'gps_unavailable'
  | 'gps_poor_accuracy'
  | 'clock_skew_out_of_window'
  | 'clock_skew_online_drift'
  | 'shift_reassigned'
  | 'shift_already_completed'
  | 'shift_already_approved'
  | 'shift_invalid_state'
  | 'biometric_not_verified';

export interface CurrentPrincipal {
  user_id: string;
  org_id: string;
  role: Role;
  permissions: string[];
  email?: string | null;
}

export interface ClientTenant {
  id: string;
  org_id: string;
  name: string;
  slug: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkSite {
  id: string;
  org_id: string;
  client_tenant_id: string;
  name: string;
  address: string;
  latitude: number;
  longitude: number;
  radius_meters: number;
  timezone: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Shift {
  id: string;
  org_id: string;
  client_tenant_id: string;
  work_site_id: string;
  assigned_worker_id?: string | null;
  role_required: string;
  starts_at: string;
  ends_at: string;
  pay_rate_cents: number;
  currency: string;
  status: ShiftStatus;
  version: number;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AttendanceEvent {
  id: string;
  org_id: string;
  event_id: string;
  shift_id: string;
  worker_id: string;
  device_id: string;
  event_type: AttendanceEventType;
  client_recorded_at: string;
  server_received_at: string;
  monotonic_uptime_ms: number;
  lat?: number | null;
  lng?: number | null;
  accuracy_meters?: number | null;
  distance_meters?: number | null;
  biometric_verified: boolean;
  sync_status: SyncStatus;
  conflict_reasons: ConflictReason[];
  exception_note?: string | null;
}

export interface Timesheet {
  id: string;
  org_id: string;
  shift_id: string;
  worker_id: string;
  client_tenant_id: string;
  work_site_id: string;
  check_in_at: string;
  check_out_at: string;
  scheduled_minutes: number;
  worked_minutes: number;
  unpaid_break_minutes: number;
  payable_minutes: number;
  payable_hours: string;
  pay_rate_cents: number;
  gross_pay_cents: number;
  currency: string;
  status: TimesheetStatus;
  resolution_note?: string | null;
  approved_by_user_id?: string | null;
  approved_at?: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ShiftApprovalResponse {
  shift_id: string;
  shift_status: ShiftStatus;
  shift_version: number;
  timesheet: Timesheet;
}

export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  errors?: Record<string, unknown>[] | null;
}

export type Permission =
  | 'org:read'
  | 'org:write'
  | 'tenant:read'
  | 'tenant:write'
  | 'site:read'
  | 'site:write'
  | 'shift:read'
  | 'shift:write'
  | 'shift:claim'
  | 'attendance:read'
  | 'attendance:write'
  | 'exception:read'
  | 'exception:resolve'
  | 'timesheet:read'
  | 'timesheet:approve'
  | 'audit:read';

export interface OpsStreamEvent {
  event_id: string;
  org_id: string;
  event_type: string;
  client_tenant_id?: string | null;
  work_site_id?: string | null;
  resource_type: string;
  resource_id: string;
  occurred_at: string;
  shift_id?: string;
  status?: ShiftStatus;
  shift_status?: ShiftStatus;
  version?: number;
  assigned_worker_id?: string | null;
  reasons?: ConflictReason[];
  timesheet_id?: string | null;
}

export class OpsApiError extends Error {
  readonly status: number;
  readonly problem: ProblemDetail;

  constructor(problem: ProblemDetail) {
    super(problem.detail || problem.title || `Request failed (${problem.status})`);
    this.name = 'OpsApiError';
    this.status = problem.status;
    this.problem = problem;
  }

  get isConflict(): boolean {
    return this.status === 409;
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  get isForbidden(): boolean {
    return this.status === 403;
  }
}
