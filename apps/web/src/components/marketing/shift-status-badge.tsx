import { cn } from '@/lib/utils';

export type ShiftStatusKey =
  | 'checked_in'
  | 'late'
  | 'backfill_active'
  | 'open'
  | 'offline_pending'
  | 'sync_conflict'
  | 'completed';

export interface ShiftStatusDefinition {
  label: string;
  classes: string;
  transient?: boolean;
}

export const SHIFT_STATUS_DEFINITIONS: Record<
  ShiftStatusKey,
  ShiftStatusDefinition
> = {
  checked_in: {
    label: 'Checked In',
    classes:
      'bg-status-checked-in-bg text-status-checked-in-fg border-status-checked-in-border',
  },
  late: {
    label: 'Late',
    classes:
      'bg-status-late-bg text-status-late-fg border-status-late-border',
  },
  backfill_active: {
    label: 'Backfill Active',
    classes:
      'bg-status-backfill-bg text-status-backfill-fg border-status-backfill-border',
    transient: true,
  },
  open: {
    label: 'Open',
    classes:
      'bg-status-open-bg text-status-open-fg border-status-open-border',
  },
  offline_pending: {
    label: 'Offline Pending',
    classes:
      'bg-status-offline-bg text-status-offline-fg border-status-offline-border',
  },
  sync_conflict: {
    label: 'Time mismatch',
    classes:
      'bg-status-conflict-bg text-status-conflict-fg border-status-conflict-border',
  },
  completed: {
    label: 'Completed',
    classes:
      'bg-status-completed-bg text-status-completed-fg border-status-completed-border',
  },
};

function StatusGlyph({
  status,
  transient,
}: {
  status: ShiftStatusKey;
  transient?: boolean;
}) {
  const baseClass = cn('h-3 w-3 shrink-0', transient && 'animate-transient');

  switch (status) {
    case 'checked_in':
      return (
        <svg viewBox="0 0 12 12" className={baseClass} aria-hidden="true">
          <circle cx="6" cy="6" r="4" fill="currentColor" />
        </svg>
      );
    case 'late':
      return (
        <svg viewBox="0 0 12 12" className={baseClass} aria-hidden="true">
          <polygon points="6,1.5 10.8,10 1.2,10" fill="currentColor" />
        </svg>
      );
    case 'backfill_active':
      return (
        <svg
          viewBox="0 0 12 12"
          className={baseClass}
          fill="none"
          aria-hidden="true"
        >
          <circle
            cx="6"
            cy="6"
            r="4.5"
            stroke="currentColor"
            strokeWidth="1.5"
          />
          <circle cx="6" cy="6" r="2" fill="currentColor" />
        </svg>
      );
    case 'open':
      return (
        <svg
          viewBox="0 0 12 12"
          className={baseClass}
          fill="none"
          aria-hidden="true"
        >
          <circle
            cx="6"
            cy="6"
            r="4.25"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeDasharray="2.5 2"
          />
        </svg>
      );
    case 'offline_pending':
      return (
        <svg
          viewBox="0 0 12 12"
          className={baseClass}
          fill="none"
          aria-hidden="true"
        >
          <circle
            cx="6"
            cy="6"
            r="4.5"
            stroke="currentColor"
            strokeWidth="1.4"
          />
          <path
            d="M6 3.2V6L8.2 7.2"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      );
    case 'sync_conflict':
      return (
        <svg viewBox="0 0 12 12" className={baseClass} aria-hidden="true">
          <polygon points="6,1 11,6 6,11 1,6" fill="currentColor" />
        </svg>
      );
    case 'completed':
      return (
        <svg
          viewBox="0 0 12 12"
          className={baseClass}
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M2.2 6.3L4.8 8.8L9.8 3.2"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      );
  }
}

export function ShiftStatusBadge({
  status,
  className,
}: {
  status: ShiftStatusKey;
  className?: string;
}) {
  const def = SHIFT_STATUS_DEFINITIONS[status];

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap',
        def.classes,
        className,
      )}
    >
      <StatusGlyph status={status} transient={def.transient} />
      <span>{def.label}</span>
    </span>
  );
}
