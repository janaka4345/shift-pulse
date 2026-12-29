import type { ShiftStatusKey } from '@/components/marketing/shift-status-badge';
import type {
  AttendanceEvent,
  ConflictReason,
  CurrentPrincipal,
  Role,
  Shift,
  TimesheetStatus,
} from '@/lib/ops/types';

const LATE_GRACE_MS = 5 * 60 * 1000;

export function mapShiftToVisualStatus(
  shift: Shift,
  nowMs: number = Date.now(),
  attendanceEvents?: AttendanceEvent[],
): ShiftStatusKey {
  switch (shift.status) {
    case 'EXCEPTION_REVIEW':
    case 'DISPUTED':
      return 'sync_conflict';
    case 'BACKFILL_IN_PROGRESS':
      return 'backfill_active';
    case 'NO_SHOW_RISK':
      return 'late';
    case 'IN_PROGRESS':
      return 'checked_in';
    case 'COMPLETED':
    case 'APPROVED':
    case 'LOCKED_FOR_PAYROLL':
      return 'completed';
    case 'ASSIGNED': {
      const hasOfflineDelayedEvent = attendanceEvents?.some(
        (ev) =>
          ev.shift_id === shift.id &&
          Date.parse(ev.server_received_at) - Date.parse(ev.client_recorded_at) >
            60_000,
      );
      if (hasOfflineDelayedEvent) {
        return 'offline_pending';
      }
      const startsAtMs = Date.parse(shift.starts_at);
      if (!Number.isNaN(startsAtMs) && nowMs > startsAtMs + LATE_GRACE_MS) {
        return 'late';
      }
      return 'open';
    }
    case 'DRAFT':
    case 'PUBLISHED':
    default:
      return 'open';
  }
}

const CONFLICT_REASON_LABELS: Record<ConflictReason, string> = {
  geofence_out_of_range: 'Outside Work Site check-in area',
  gps_unavailable: 'Location signal unavailable on phone',
  gps_poor_accuracy: 'Low location accuracy (over 100m)',
  clock_skew_out_of_window: 'Time mismatch outside Shift window',
  clock_skew_online_drift: 'Time mismatch between phone and system',
  shift_reassigned: 'Shift was already reassigned to another Worker',
  shift_already_completed: 'Shift was already completed',
  shift_already_approved: 'Shift was already approved for payroll',
  shift_invalid_state: 'Shift status changed before check-in arrived',
  biometric_not_verified: 'Device biometric confirmation missing',
};

export function formatConflictReason(reason: ConflictReason): string {
  return CONFLICT_REASON_LABELS[reason] ?? 'Needs manager review';
}

const ROLE_LABELS: Record<Role, string> = {
  org_admin: 'Organization Admin',
  ops_dispatcher: 'Ops Dispatcher',
  site_manager: 'Site Manager',
  payroll_admin: 'Payroll Admin',
  worker: 'Worker',
};

export function formatRoleLabel(role: Role): string {
  return ROLE_LABELS[role] ?? role;
}

const TIMESHEET_STATUS_LABELS: Record<TimesheetStatus, string> = {
  PENDING_APPROVAL: 'Pending Approval',
  APPROVED: 'Approved',
  LOCKED_FOR_PAYROLL: 'Locked for Payroll',
};

export function formatTimesheetStatus(status: TimesheetStatus): string {
  return TIMESHEET_STATUS_LABELS[status] ?? status;
}

export function formatCurrencyCents(
  cents: number,
  currency: string = 'USD',
): string {
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
    }).format(cents / 100);
  } catch {
    return `$${(cents / 100).toFixed(2)}`;
  }
}

export function formatShortTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function formatDualTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
}

export function hasPermission(
  principal: CurrentPrincipal | null | undefined,
  permission: string,
): boolean {
  if (!principal) return false;
  return principal.permissions.includes(permission);
}

export function deriveExceptionResolutionWindow(
  shift: Shift,
  events: AttendanceEvent[],
): { check_in_at: string; check_out_at: string } {
  const shiftEvents = events.filter((ev) => ev.shift_id === shift.id);
  const checkInEvent = shiftEvents.find((ev) => ev.event_type === 'CHECK_IN');
  const checkOutEvent = [...shiftEvents]
    .reverse()
    .find((ev) => ev.event_type === 'CHECK_OUT');

  const checkInAt = checkInEvent?.client_recorded_at ?? shift.starts_at;
  const candidateOut = checkOutEvent?.client_recorded_at ?? shift.ends_at;
  const checkOutAt =
    Date.parse(candidateOut) > Date.parse(checkInAt)
      ? candidateOut
      : shift.ends_at;

  return { check_in_at: checkInAt, check_out_at: checkOutAt };
}

export function shortWorkerId(workerId: string | null | undefined): string {
  if (!workerId) return 'Unassigned';
  return `Worker ${workerId.slice(0, 8)}`;
}
