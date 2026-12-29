'use client';

import { useState } from 'react';
import { WarningDiamond } from '@phosphor-icons/react';

import { ShiftStatusBadge } from '@/components/marketing/shift-status-badge';
import { Button } from '@/components/ui/button';
import {
  deriveExceptionResolutionWindow,
  formatConflictReason,
  formatDualTimestamp,
  hasPermission,
  shortWorkerId,
} from '@/lib/ops/mappers';
import {
  OpsApiError,
  type AttendanceEvent,
  type CurrentPrincipal,
  type Shift,
  type WorkSite,
} from '@/lib/ops/types';

export interface ExceptionsManagerProps {
  principal: CurrentPrincipal;
  sites: WorkSite[];
  shifts: Shift[];
  attendanceEvents: AttendanceEvent[];
  onResolveException: (
    shiftId: string,
    payload: {
      shift_version: number;
      check_in_at: string;
      check_out_at: string;
      unpaid_break_minutes: number;
      resolution_note: string;
      worker_id?: string | null;
    },
  ) => Promise<void>;
  onConflictRefresh?: () => void;
}

export function ExceptionsManager({
  principal,
  sites,
  shifts,
  attendanceEvents,
  onResolveException,
  onConflictRefresh,
}: ExceptionsManagerProps) {
  const canResolve = hasPermission(principal, 'exception:resolve');
  const siteMap = new Map(sites.map((s) => [s.id, s]));
  const exceptionShifts = shifts.filter((s) => s.status === 'EXCEPTION_REVIEW');

  const [notesByShift, setNotesByShift] = useState<Record<string, string>>({});
  const [breaksByShift, setBreaksByShift] = useState<Record<string, number>>(
    {},
  );
  const [banner, setBanner] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const handleResolve = async (shift: Shift, shiftEvents: AttendanceEvent[]) => {
    setBusyId(shift.id);
    setBanner(null);
    const resolvedWindow = deriveExceptionResolutionWindow(shift, shiftEvents);
    try {
      await onResolveException(shift.id, {
        shift_version: shift.version,
        check_in_at: resolvedWindow.check_in_at,
        check_out_at: resolvedWindow.check_out_at,
        unpaid_break_minutes: breaksByShift[shift.id] ?? 0,
        resolution_note:
          notesByShift[shift.id]?.trim() || 'Verified by Site Manager',
        worker_id: shift.assigned_worker_id,
      });
      setBanner('Exception Review approved and Timesheet updated.');
    } catch (err) {
      if (err instanceof OpsApiError && err.isConflict) {
        setBanner(
          'This Shift was updated by another manager. Loaded the latest version — please review again.',
        );
        onConflictRefresh?.();
      } else {
        setBanner(
          err instanceof Error
            ? err.message
            : 'Unable to resolve Exception Review.',
        );
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="flex flex-1 flex-col gap-5 p-5">
      {banner && (
        <div
          role="status"
          className="rounded-lg border border-border bg-card px-4 py-2.5 text-xs font-medium text-foreground"
        >
          {banner}
        </div>
      )}

      {exceptionShifts.length === 0 ? (
        <div className="rounded-xl border border-border bg-surface p-10 text-center">
          <p className="text-sm font-medium text-foreground">
            All Exception Reviews are clear
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Any out-of-area check-ins or time mismatches will appear here
            automatically.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {exceptionShifts.map((shift) => {
            const site = siteMap.get(shift.work_site_id);
            const events = attendanceEvents.filter(
              (ev) => ev.shift_id === shift.id,
            );
            const conflictEvent =
              events.find((ev) => ev.sync_status === 'CONFLICT') ?? events[0];

            return (
              <article
                key={shift.id}
                className="rounded-xl border border-border bg-surface p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <WarningDiamond
                        className="h-4 w-4 text-status-conflict-fg"
                        weight="fill"
                        aria-hidden="true"
                      />
                      <h2 className="text-sm font-semibold text-foreground">
                        {site?.name ?? 'Work Site'} — {shift.role_required}
                      </h2>
                      <ShiftStatusBadge status="sync_conflict" />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {shortWorkerId(shift.assigned_worker_id)}
                    </p>
                  </div>
                </div>

                {conflictEvent && (
                  <div className="mt-4 space-y-3 rounded-lg border border-border bg-card p-4">
                    <div className="flex flex-wrap gap-1.5">
                      {conflictEvent.conflict_reasons.map((reason) => (
                        <span
                          key={reason}
                          className="rounded-md border border-status-conflict-border bg-status-conflict-bg px-2 py-0.5 text-xs font-medium text-status-conflict-fg"
                        >
                          {formatConflictReason(reason)}
                        </span>
                      ))}
                    </div>

                    <div className="grid gap-3 text-xs sm:grid-cols-3">
                      <div>
                        <div className="text-muted-foreground">
                          Recorded on phone
                        </div>
                        <div className="mt-0.5 font-medium text-foreground tabular-data">
                          {formatDualTimestamp(
                            conflictEvent.client_recorded_at,
                          )}
                        </div>
                      </div>
                      <div>
                        <div className="text-muted-foreground">
                          Received by system
                        </div>
                        <div className="mt-0.5 font-medium text-foreground tabular-data">
                          {formatDualTimestamp(
                            conflictEvent.server_received_at,
                          )}
                        </div>
                      </div>
                      <div>
                        <div className="text-muted-foreground">
                          Distance to Work Site
                        </div>
                        <div className="mt-0.5 font-medium text-foreground tabular-data">
                          {conflictEvent.distance_meters != null
                            ? `${Math.round(conflictEvent.distance_meters)}m`
                            : 'Location unavailable'}
                        </div>
                      </div>
                    </div>

                    {conflictEvent.exception_note && (
                      <p className="text-xs text-muted-foreground">
                        Worker note: &ldquo;{conflictEvent.exception_note}&rdquo;
                      </p>
                    )}
                  </div>
                )}

                {canResolve && (
                  <div className="mt-4 flex flex-wrap items-end gap-3">
                    <div className="min-w-[220px] flex-1 space-y-1">
                      <label className="block text-xs font-medium text-foreground">
                        Resolution note
                      </label>
                      <input
                        type="text"
                        value={
                          notesByShift[shift.id] ??
                          'Verified arrival with Site Manager'
                        }
                        onChange={(e) =>
                          setNotesByShift((prev) => ({
                            ...prev,
                            [shift.id]: e.target.value,
                          }))
                        }
                        className="h-9 w-full rounded-md border border-border-strong bg-input px-3 text-xs"
                      />
                    </div>
                    <div className="w-36 space-y-1">
                      <label className="block text-xs font-medium text-foreground">
                        Unpaid break (min)
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={240}
                        value={breaksByShift[shift.id] ?? 0}
                        onChange={(e) =>
                          setBreaksByShift((prev) => ({
                            ...prev,
                            [shift.id]: Number(e.target.value) || 0,
                          }))
                        }
                        className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
                      />
                    </div>
                    <Button
                      size="sm"
                      disabled={busyId === shift.id}
                      onClick={() => void handleResolve(shift, events)}
                    >
                      Approve Event
                    </Button>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
