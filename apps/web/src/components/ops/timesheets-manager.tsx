'use client';

import { useState } from 'react';

import { Button } from '@/components/ui/button';
import {
  formatCurrencyCents,
  formatDualTimestamp,
  formatTimesheetStatus,
  hasPermission,
  shortWorkerId,
} from '@/lib/ops/mappers';
import {
  OpsApiError,
  type CurrentPrincipal,
  type Shift,
  type Timesheet,
  type WorkSite,
} from '@/lib/ops/types';

export interface TimesheetsManagerProps {
  principal: CurrentPrincipal;
  sites: WorkSite[];
  shifts: Shift[];
  timesheets: Timesheet[];
  onApproveTimesheet: (
    shiftId: string,
    payload: {
      shift_version: number;
      timesheet_version: number;
    },
  ) => Promise<void>;
  onConflictRefresh?: () => void;
}

export function TimesheetsManager({
  principal,
  sites,
  shifts,
  timesheets,
  onApproveTimesheet,
  onConflictRefresh,
}: TimesheetsManagerProps) {
  const canApprove = hasPermission(principal, 'timesheet:approve');
  const siteMap = new Map(sites.map((s) => [s.id, s]));
  const shiftMap = new Map(shifts.map((s) => [s.id, s]));

  const [busyId, setBusyId] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const pendingCount = timesheets.filter(
    (t) => t.status === 'PENDING_APPROVAL',
  ).length;
  const approvedCount = timesheets.filter(
    (t) => t.status === 'APPROVED' || t.status === 'LOCKED_FOR_PAYROLL',
  ).length;
  const totalPayableMinutes = timesheets.reduce(
    (acc, t) => acc + t.payable_minutes,
    0,
  );
  const totalGrossCents = timesheets.reduce(
    (acc, t) => acc + t.gross_pay_cents,
    0,
  );

  const handleApprove = async (ts: Timesheet) => {
    const shift = shiftMap.get(ts.shift_id);
    setBusyId(ts.id);
    setBanner(null);
    try {
      await onApproveTimesheet(ts.shift_id, {
        shift_version: shift?.version ?? 1,
        timesheet_version: ts.version,
      });
      setBanner('Timesheet approved for payroll.');
    } catch (err) {
      if (err instanceof OpsApiError && err.isConflict) {
        setBanner(
          'This Timesheet was updated by another manager. Loaded the latest version — please review again.',
        );
        onConflictRefresh?.();
      } else {
        setBanner(
          err instanceof Error ? err.message : 'Unable to approve Timesheet.',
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

      {/* Unified Hairline-Divided Payroll Summary Strip */}
      <div className="grid grid-cols-2 divide-y divide-border overflow-hidden rounded-xl border border-border bg-surface sm:grid-cols-4 sm:divide-x sm:divide-y-0">
        <div className="px-5 py-3.5">
          <div className="text-xs text-muted-foreground">Pending Approval</div>
          <div className="mt-1 text-2xl font-semibold text-status-late-fg tabular-data">
            {pendingCount}
          </div>
        </div>
        <div className="px-5 py-3.5">
          <div className="text-xs text-muted-foreground">Approved</div>
          <div className="mt-1 text-2xl font-semibold text-status-checked-in-fg tabular-data">
            {approvedCount}
          </div>
        </div>
        <div className="px-5 py-3.5">
          <div className="text-xs text-muted-foreground">Payable Hours</div>
          <div className="mt-1 text-2xl font-semibold text-foreground tabular-data">
            {(totalPayableMinutes / 60).toFixed(2)} h
          </div>
        </div>
        <div className="px-5 py-3.5">
          <div className="text-xs text-muted-foreground">Gross Pay</div>
          <div className="mt-1 text-2xl font-semibold text-primary-text tabular-data">
            {formatCurrencyCents(totalGrossCents, timesheets[0]?.currency ?? 'USD')}
          </div>
        </div>
      </div>

      <section className="overflow-hidden rounded-xl border border-border bg-surface">
        <div className="border-b border-border px-5 py-3.5">
          <h2 className="text-sm font-semibold text-foreground">
            Derived Timesheets ({timesheets.length})
          </h2>
        </div>

        {timesheets.length === 0 ? (
          <div className="px-6 py-10 text-center text-sm text-muted-foreground">
            No Timesheets derived yet. Timesheets appear automatically when a
            Shift completes or an Exception Review is resolved.
          </div>
        ) : (
          <div className="divide-y divide-border">
            {timesheets.map((ts) => {
              const site = siteMap.get(ts.work_site_id);
              const isPending = ts.status === 'PENDING_APPROVAL';
              return (
                <div
                  key={ts.id}
                  className="flex flex-col justify-between gap-3 px-5 py-3.5 lg:flex-row lg:items-center"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-foreground">
                        {site?.name ?? 'Work Site'} · {shortWorkerId(ts.worker_id)}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                          isPending
                            ? 'border-status-late-border bg-status-late-bg text-status-late-fg'
                            : 'border-status-checked-in-border bg-status-checked-in-bg text-status-checked-in-fg'
                        }`}
                      >
                        {isPending ? (
                          <svg
                            viewBox="0 0 12 12"
                            className="h-3 w-3 shrink-0"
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
                            />
                          </svg>
                        ) : (
                          <svg
                            viewBox="0 0 12 12"
                            className="h-3 w-3 shrink-0"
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
                        )}
                        {formatTimesheetStatus(ts.status)}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-data">
                      <span>
                        {formatDualTimestamp(ts.check_in_at)} →{' '}
                        {formatDualTimestamp(ts.check_out_at)}
                      </span>
                      <span>Scheduled {(ts.scheduled_minutes / 60).toFixed(2)} h</span>
                      <span>Break {ts.unpaid_break_minutes}m</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4">
                    <div className="text-right tabular-data">
                      <div className="text-sm font-semibold text-foreground">
                        {ts.payable_hours} h
                      </div>
                      <div className="text-xs text-muted-foreground">
                        {formatCurrencyCents(ts.gross_pay_cents, ts.currency)}
                      </div>
                    </div>

                    {canApprove && isPending && (
                      <Button
                        size="sm"
                        disabled={busyId === ts.id}
                        onClick={() => void handleApprove(ts)}
                      >
                        Approve Timesheet
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
