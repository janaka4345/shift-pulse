'use client';

import { useEffect, useMemo, useState } from 'react';
import { CheckCircle, MapPin, WarningDiamond } from '@phosphor-icons/react';

import { ShiftStatusBadge } from '@/components/marketing/shift-status-badge';
import { Button } from '@/components/ui/button';
import {
  deriveExceptionResolutionWindow,
  formatConflictReason,
  formatCurrencyCents,
  formatDualTimestamp,
  formatShortTime,
  hasPermission,
  mapShiftToVisualStatus,
  shortWorkerId,
} from '@/lib/ops/mappers';
import {
  OpsApiError,
  type AttendanceEvent,
  type ClientTenant,
  type CurrentPrincipal,
  type Shift,
  type WorkSite,
} from '@/lib/ops/types';

export type TimelineHorizon = '8h' | '24h' | '7d';

const HORIZON_CONFIG: Record<
  TimelineHorizon,
  { backMs: number; forwardMs: number; label: string }
> = {
  '8h': {
    backMs: 2 * 3600_000,
    forwardMs: 6 * 3600_000,
    label: '8-hour active window',
  },
  '24h': {
    backMs: 6 * 3600_000,
    forwardMs: 18 * 3600_000,
    label: '24-hour coverage window',
  },
  '7d': {
    backMs: 24 * 3600_000,
    forwardMs: 6 * 24 * 3600_000,
    label: '7-day staffing outlook',
  },
};

export interface LiveOpsBoardProps {
  principal: CurrentPrincipal;
  tenants: ClientTenant[];
  sites: WorkSite[];
  shifts: Shift[];
  attendanceEvents: AttendanceEvent[];
  nowMs?: number;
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
  onApproveShift: (
    shiftId: string,
    payload: { shift_version: number },
  ) => Promise<void>;
  onPublishShift: (shiftId: string, version: number) => Promise<void>;
  onConflictRefresh?: () => void;
}

export function LiveOpsBoard({
  principal,
  tenants,
  sites,
  shifts,
  attendanceEvents,
  nowMs,
  onResolveException,
  onApproveShift,
  onPublishShift,
  onConflictRefresh,
}: LiveOpsBoardProps) {
  const [liveNowMs, setLiveNowMs] = useState<number>(() => nowMs ?? Date.now());
  const effectiveNowMs = nowMs ?? liveNowMs;

  useEffect(() => {
    if (nowMs !== undefined) return;
    const timer = setInterval(() => setLiveNowMs(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, [nowMs]);
  const [horizon, setHorizon] = useState<TimelineHorizon>('8h');
  const [tenantFilter, setTenantFilter] = useState<string>('all');
  const [selectedShiftId, setSelectedShiftId] = useState<string | null>(null);
  const [resolutionNote, setResolutionNote] = useState(
    'Verified arrival with Site Manager',
  );
  const [busyAction, setBusyAction] = useState(false);
  const [actionBanner, setActionBanner] = useState<{
    kind: 'success' | 'conflict' | 'error';
    text: string;
  } | null>(null);

  const tenantMap = useMemo(
    () => new Map(tenants.map((t) => [t.id, t])),
    [tenants],
  );
  const siteMap = useMemo(
    () => new Map(sites.map((s) => [s.id, s])),
    [sites],
  );

  const filteredSites = useMemo(
    () =>
      tenantFilter === 'all'
        ? sites
        : sites.filter((s) => s.client_tenant_id === tenantFilter),
    [sites, tenantFilter],
  );

  const filteredShifts = useMemo(
    () =>
      tenantFilter === 'all'
        ? shifts
        : shifts.filter((s) => s.client_tenant_id === tenantFilter),
    [shifts, tenantFilter],
  );

  const kpis = useMemo(() => {
    let checkedIn = 0;
    let needsReview = 0;
    let late = 0;
    let open = 0;

    for (const shift of filteredShifts) {
      const visual = mapShiftToVisualStatus(shift, effectiveNowMs, attendanceEvents);
      if (visual === 'checked_in') checkedIn += 1;
      else if (visual === 'sync_conflict') needsReview += 1;
      else if (visual === 'late') late += 1;
      else if (
        shift.status === 'DRAFT' ||
        shift.status === 'PUBLISHED' ||
        shift.status === 'BACKFILL_IN_PROGRESS'
      ) {
        open += 1;
      }
    }

    return { checkedIn, needsReview, late, open };
  }, [filteredShifts, effectiveNowMs, attendanceEvents]);

  const activeShift = useMemo(() => {
    if (selectedShiftId) {
      const found = filteredShifts.find((s) => s.id === selectedShiftId);
      if (found) return found;
    }
    return (
      filteredShifts.find((s) => s.status === 'EXCEPTION_REVIEW') ??
      filteredShifts[0] ??
      null
    );
  }, [filteredShifts, selectedShiftId]);

  const activeShiftEvents = useMemo(() => {
    if (!activeShift) return [];
    return attendanceEvents.filter((ev) => ev.shift_id === activeShift.id);
  }, [activeShift, attendanceEvents]);

  const primaryEvent =
    activeShiftEvents.find((ev) => ev.sync_status === 'CONFLICT') ??
    activeShiftEvents[0] ??
    null;

  const { backMs, forwardMs, label: horizonLabel } = HORIZON_CONFIG[horizon];
  const windowStartMs = effectiveNowMs - backMs;
  const windowEndMs = effectiveNowMs + forwardMs;
  const windowSpanMs = windowEndMs - windowStartMs;
  const nowPercent = Math.min(
    100,
    Math.max(0, ((effectiveNowMs - windowStartMs) / windowSpanMs) * 100),
  );

  const ticks = useMemo(() => {
    const count = 6;
    return Array.from({ length: count }, (_, idx) => {
      const t = windowStartMs + (windowSpanMs * idx) / count;
      const d = new Date(t);
      if (horizon === '7d') {
        return d.toLocaleDateString('en-US', {
          weekday: 'short',
          day: 'numeric',
        });
      }
      return d.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      });
    });
  }, [windowStartMs, windowSpanMs, horizon]);

  const canResolve = hasPermission(principal, 'exception:resolve');
  const canApprove = hasPermission(principal, 'timesheet:approve');
  const canWriteShifts = hasPermission(principal, 'shift:write');

  const runAction = async (
    fn: () => Promise<void>,
    successMessage: string,
  ) => {
    setBusyAction(true);
    setActionBanner(null);
    try {
      await fn();
      setActionBanner({ kind: 'success', text: successMessage });
    } catch (err) {
      if (err instanceof OpsApiError && err.isConflict) {
        setActionBanner({
          kind: 'conflict',
          text: 'This Shift was updated by another manager. Loaded the latest version — please review and try again.',
        });
        onConflictRefresh?.();
      } else {
        setActionBanner({
          kind: 'error',
          text:
            err instanceof Error
              ? err.message
              : 'Unable to save changes. Please try again.',
        });
      }
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Top Toolbar: Tenant Filter + Horizon Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card px-5 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <span>Client Tenant</span>
            <select
              aria-label="Filter by Client Tenant"
              value={tenantFilter}
              onChange={(e) => setTenantFilter(e.target.value)}
              className="rounded-md border border-border-strong bg-surface px-2.5 py-1.5 text-xs font-medium text-foreground focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring"
            >
              <option value="all">
                All Client Tenants ({tenants.length})
              </option>
              {tenants.map((tenant) => (
                <option key={tenant.id} value={tenant.id}>
                  {tenant.name}
                </option>
              ))}
            </select>
          </label>
          <span className="text-xs text-muted-foreground">{horizonLabel}</span>
        </div>

        <div
          className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface p-1"
          role="group"
          aria-label="Timeline horizon"
        >
          {(['8h', '24h', '7d'] as TimelineHorizon[]).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={horizon === option}
              onClick={() => setHorizon(option)}
              className={`rounded-md px-3 py-1 text-xs font-semibold tabular-data transition-colors ${
                horizon === option
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-muted hover:text-foreground'
              }`}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      {/* Unified Hairline-Divided KPI Strip */}
      <div className="grid grid-cols-2 divide-y divide-border border-b border-border bg-surface sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="px-5 py-3">
          <div className="text-xs text-muted-foreground">Checked In</div>
          <div className="mt-1 text-2xl font-semibold text-foreground tabular-data">
            {kpis.checkedIn}
          </div>
        </div>
        <div className="px-5 py-3">
          <div className="text-xs font-medium text-status-conflict-fg">
            Needs Review
          </div>
          <div className="mt-1 text-2xl font-semibold text-status-conflict-fg tabular-data">
            {kpis.needsReview}
          </div>
        </div>
        <div className="px-5 py-3">
          <div className="text-xs font-medium text-status-late-fg">Late</div>
          <div className="mt-1 text-2xl font-semibold text-status-late-fg tabular-data">
            {kpis.late}
          </div>
        </div>
        <div className="px-5 py-3">
          <div className="text-xs text-muted-foreground">Open Shifts</div>
          <div className="mt-1 text-2xl font-semibold text-primary-text tabular-data">
            {kpis.open}
          </div>
        </div>
      </div>

      {/* Split Timeline Grid */}
      <div className="flex-1 overflow-auto p-5">
        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          {/* Timeline Header */}
          <div className="grid grid-cols-1 border-b border-border bg-card md:grid-cols-[240px_1fr]">
            <div className="border-b border-border px-4 py-2.5 text-xs font-semibold text-muted-foreground md:border-r md:border-b-0">
              Work Site / Client Tenant
            </div>
            <div className="relative grid grid-cols-6 px-3 py-2.5 text-xs text-muted-foreground tabular-data">
              {ticks.map((tick, idx) => (
                <span key={`${tick}-${idx}`}>{tick}</span>
              ))}
              <span
                style={{ left: `${nowPercent}%` }}
                className="pointer-events-none absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary px-2 py-0.5 text-[10px] font-semibold text-primary-foreground"
              >
                Now
              </span>
            </div>
          </div>

          {/* Site Rows */}
          {filteredSites.length === 0 ? (
            <div className="px-6 py-12 text-center text-sm text-muted-foreground">
              No Work Sites found for this selection. Add a Work Site to start
              scheduling Shifts.
            </div>
          ) : (
            <div className="divide-y divide-border">
              {filteredSites.map((site) => {
                const tenant = tenantMap.get(site.client_tenant_id);
                const siteShifts = filteredShifts.filter((s) => {
                  if (s.work_site_id !== site.id) return false;
                  const sStart = Date.parse(s.starts_at);
                  const sEnd = Date.parse(s.ends_at);
                  return sEnd >= windowStartMs && sStart <= windowEndMs;
                });

                return (
                  <div
                    key={site.id}
                    className="grid grid-cols-1 md:grid-cols-[240px_1fr]"
                  >
                    <div className="border-b border-border px-4 py-3 md:border-r md:border-b-0">
                      <div className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
                        <MapPin
                          className="h-3.5 w-3.5 shrink-0 text-primary-text"
                          weight="fill"
                          aria-hidden="true"
                        />
                        <span className="truncate">{site.name}</span>
                      </div>
                      <div className="mt-0.5 flex items-center justify-between gap-2 text-xs text-muted-foreground">
                        <span className="truncate">
                          {tenant?.name ?? 'Client Tenant'}
                        </span>
                        <span className="shrink-0 tabular-data">
                          {site.radius_meters}m
                        </span>
                      </div>
                    </div>

                    <div className="relative min-h-[72px] px-3 py-2.5">
                      {/* Live Now Vertical Cursor */}
                      <div
                        aria-hidden="true"
                        style={{ left: `${nowPercent}%` }}
                        className="pointer-events-none absolute inset-y-0 z-10 w-px bg-primary"
                      />

                      {siteShifts.length === 0 ? (
                        <div className="flex h-full items-center text-xs text-muted-foreground">
                          No Shifts scheduled
                        </div>
                      ) : (
                        <div className="relative flex flex-col gap-1.5">
                          {siteShifts.map((shift) => {
                            const startMs = Date.parse(shift.starts_at);
                            const endMs = Date.parse(shift.ends_at);
                            const clampedStart = Math.max(
                              windowStartMs,
                              Math.min(windowEndMs, startMs),
                            );
                            const clampedEnd = Math.max(
                              clampedStart + windowSpanMs * 0.14,
                              Math.min(windowEndMs, endMs),
                            );
                            const leftPct = Math.max(
                              0,
                              Math.min(
                                82,
                                ((clampedStart - windowStartMs) /
                                  windowSpanMs) *
                                  100,
                              ),
                            );
                            const widthPct = Math.max(
                              18,
                              Math.min(
                                100 - leftPct,
                                ((clampedEnd - clampedStart) / windowSpanMs) *
                                  100,
                              ),
                            );
                            const visualStatus = mapShiftToVisualStatus(
                              shift,
                              effectiveNowMs,
                              attendanceEvents,
                            );
                            const isSelected = activeShift?.id === shift.id;

                            return (
                              <button
                                key={shift.id}
                                type="button"
                                aria-pressed={isSelected}
                                onClick={() => {
                                  setSelectedShiftId(shift.id);
                                  setActionBanner(null);
                                }}
                                style={{
                                  marginLeft: `${leftPct}%`,
                                  width: `${widthPct}%`,
                                }}
                                className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring ${
                                  isSelected
                                    ? 'border-ring bg-accent'
                                    : 'border-border bg-card hover:bg-muted'
                                }`}
                              >
                                <div className="min-w-0">
                                  <div className="truncate text-xs font-semibold text-foreground">
                                    {shift.role_required} ·{' '}
                                    {shortWorkerId(shift.assigned_worker_id)}
                                  </div>
                                  <div className="text-[11px] text-muted-foreground tabular-data">
                                    {formatShortTime(shift.starts_at)} –{' '}
                                    {formatShortTime(shift.ends_at)} ·{' '}
                                    {formatCurrencyCents(
                                      shift.pay_rate_cents,
                                      shift.currency,
                                    )}
                                    /hr
                                  </div>
                                </div>
                                <ShiftStatusBadge status={visualStatus} />
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Docked Bottom Exception Triage Bar */}
      <section
        aria-label="Exception Triage"
        className="sticky bottom-0 z-20 border-t border-border bg-surface px-5 py-4"
      >
        {actionBanner && (
          <div
            role={actionBanner.kind === 'success' ? 'status' : 'alert'}
            className={`mb-3 flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium ${
              actionBanner.kind === 'success'
                ? 'border-status-checked-in-border bg-status-checked-in-bg text-status-checked-in-fg'
                : 'border-status-conflict-border bg-status-conflict-bg text-status-conflict-fg'
            }`}
          >
            {actionBanner.kind === 'success' ? (
              <CheckCircle className="h-4 w-4 shrink-0" weight="fill" aria-hidden="true" />
            ) : (
              <WarningDiamond className="h-4 w-4 shrink-0" weight="fill" aria-hidden="true" />
            )}
            <span>{actionBanner.text}</span>
          </div>
        )}

        {!activeShift ? (
          <div className="text-xs text-muted-foreground">
            Select any Shift on the timeline above to inspect check-in details
            or resolve exceptions.
          </div>
        ) : (
          <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center gap-2.5">
                <ShiftStatusBadge
                  status={mapShiftToVisualStatus(
                    activeShift,
                    effectiveNowMs,
                    attendanceEvents,
                  )}
                />
                <span className="text-sm font-semibold text-foreground">
                  {siteMap.get(activeShift.work_site_id)?.name ?? 'Work Site'} —{' '}
                  {activeShift.role_required} (
                  {shortWorkerId(activeShift.assigned_worker_id)})
                </span>
              </div>

              {primaryEvent && primaryEvent.conflict_reasons.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {primaryEvent.conflict_reasons.map((reason) => (
                    <span
                      key={reason}
                      className="rounded-md border border-status-conflict-border bg-status-conflict-bg px-2 py-0.5 text-xs font-medium text-status-conflict-fg"
                    >
                      {formatConflictReason(reason)}
                    </span>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs">
                <div>
                  <span className="text-muted-foreground">
                    Recorded on phone:{' '}
                  </span>
                  <span className="font-medium text-foreground tabular-data">
                    {primaryEvent
                      ? formatDualTimestamp(primaryEvent.client_recorded_at)
                      : 'No check-in recorded yet'}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    Received by system:{' '}
                  </span>
                  <span className="font-medium text-foreground tabular-data">
                    {primaryEvent
                      ? formatDualTimestamp(primaryEvent.server_received_at)
                      : 'Waiting for arrival'}
                  </span>
                </div>
                {primaryEvent?.distance_meters != null && (
                  <div>
                    <span className="text-muted-foreground">Distance: </span>
                    <span className="font-medium text-foreground tabular-data">
                      {Math.round(primaryEvent.distance_meters)}m
                    </span>
                  </div>
                )}
              </div>

              {primaryEvent?.exception_note && (
                <p className="text-xs text-muted-foreground">
                  Worker note: &ldquo;{primaryEvent.exception_note}&rdquo;
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {activeShift.status === 'EXCEPTION_REVIEW' && canResolve && (
                <>
                  <input
                    type="text"
                    aria-label="Resolution note"
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                    placeholder="Add resolution note"
                    className="h-9 w-56 rounded-md border border-border-strong bg-input px-2.5 text-xs text-foreground"
                  />
                  <Button
                    size="sm"
                    disabled={busyAction}
                    onClick={() => {
                      const resolvedWindow = deriveExceptionResolutionWindow(
                        activeShift,
                        activeShiftEvents,
                      );
                      void runAction(
                        () =>
                          onResolveException(activeShift.id, {
                            shift_version: activeShift.version,
                            check_in_at: resolvedWindow.check_in_at,
                            check_out_at: resolvedWindow.check_out_at,
                            unpaid_break_minutes: 0,
                            resolution_note:
                              resolutionNote.trim() ||
                              'Approved after manager review',
                            worker_id: activeShift.assigned_worker_id,
                          }),
                        'Exception approved and Timesheet updated.',
                      );
                    }}
                  >
                    Approve Event
                  </Button>
                </>
              )}

              {activeShift.status === 'COMPLETED' && canApprove && (
                <Button
                  size="sm"
                  disabled={busyAction}
                  onClick={() =>
                    void runAction(
                      () =>
                        onApproveShift(activeShift.id, {
                          shift_version: activeShift.version,
                        }),
                      'Shift and Timesheet approved.',
                    )
                  }
                >
                  Approve Timesheet
                </Button>
              )}

              {activeShift.status === 'DRAFT' && canWriteShifts && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busyAction}
                  onClick={() =>
                    void runAction(
                      () => onPublishShift(activeShift.id, activeShift.version),
                      'Shift published to eligible Workers.',
                    )
                  }
                >
                  Publish Shift
                </Button>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
