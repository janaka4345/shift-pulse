'use client';

import { useState, type FormEvent } from 'react';
import { Plus } from '@phosphor-icons/react';

import { ShiftStatusBadge } from '@/components/marketing/shift-status-badge';
import { Button } from '@/components/ui/button';
import {
  formatCurrencyCents,
  formatShortTime,
  hasPermission,
  mapShiftToVisualStatus,
  shortWorkerId,
} from '@/lib/ops/mappers';
import {
  OpsApiError,
  type ClientTenant,
  type CurrentPrincipal,
  type Shift,
  type WorkSite,
} from '@/lib/ops/types';

export interface RosterManagerProps {
  principal: CurrentPrincipal;
  tenants: ClientTenant[];
  sites: WorkSite[];
  shifts: Shift[];
  onCreateShift: (input: {
    work_site_id: string;
    role_required: string;
    starts_at: string;
    ends_at: string;
    pay_rate_cents: number;
    notes?: string | null;
  }) => Promise<void>;
  onPublishShift: (shiftId: string, version: number) => Promise<void>;
  onAssignShift: (
    shiftId: string,
    input: { worker_id: string; version: number },
  ) => Promise<void>;
  onConflictRefresh?: () => void;
}

export function RosterManager({
  principal,
  tenants,
  sites,
  shifts,
  onCreateShift,
  onPublishShift,
  onAssignShift,
  onConflictRefresh,
}: RosterManagerProps) {
  const canWrite = hasPermission(principal, 'shift:write');
  const siteMap = new Map(sites.map((s) => [s.id, s]));
  const tenantMap = new Map(tenants.map((t) => [t.id, t]));

  const [siteFilter, setSiteFilter] = useState('all');
  const [workSiteId, setWorkSiteId] = useState(sites[0]?.id ?? '');
  const [roleRequired, setRoleRequired] = useState('');
  const [startsAt, setStartsAt] = useState('2026-12-30T08:00');
  const [endsAt, setEndsAt] = useState('2026-12-30T16:00');
  const [hourlyRate, setHourlyRate] = useState('24.00');
  const [notes, setNotes] = useState('');
  const [assignInputs, setAssignInputs] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const visibleShifts =
    siteFilter === 'all'
      ? shifts
      : shifts.filter((s) => s.work_site_id === siteFilter);

  const runMutation = async (fn: () => Promise<void>, successText: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await fn();
      setBanner(successText);
    } catch (err) {
      if (err instanceof OpsApiError && err.isConflict) {
        setBanner(
          'This Shift was updated by another manager. Loaded the latest version — please try again.',
        );
        onConflictRefresh?.();
      } else {
        setBanner(
          err instanceof Error ? err.message : 'Unable to save Shift changes.',
        );
      }
    } finally {
      setBusy(false);
    }
  };

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    const targetSite = workSiteId || sites[0]?.id;
    if (!targetSite || !roleRequired.trim()) return;
    const rateCents = Math.round(Number(hourlyRate) * 100);
    void runMutation(async () => {
      await onCreateShift({
        work_site_id: targetSite,
        role_required: roleRequired.trim(),
        starts_at: new Date(startsAt).toISOString(),
        ends_at: new Date(endsAt).toISOString(),
        pay_rate_cents: Number.isFinite(rateCents) && rateCents > 0 ? rateCents : 2000,
        notes: notes.trim() || null,
      });
      setRoleRequired('');
      setNotes('');
    }, 'Draft Shift created.');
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

      {canWrite && (
        <section className="rounded-xl border border-border bg-surface p-5">
          <h2 className="text-sm font-semibold text-foreground">
            Create Draft Shift
          </h2>
          <form
            onSubmit={handleCreate}
            className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6"
          >
            <div className="space-y-1 lg:col-span-2">
              <label htmlFor="roster-site" className="block text-xs font-medium">
                Work Site
              </label>
              <select
                id="roster-site"
                value={workSiteId || sites[0]?.id || ''}
                onChange={(e) => setWorkSiteId(e.target.value)}
                className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
              >
                {sites.map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.name} ({tenantMap.get(site.client_tenant_id)?.name ?? 'Client'})
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label htmlFor="roster-role" className="block text-xs font-medium">
                Required role
              </label>
              <input
                id="roster-role"
                type="text"
                required
                value={roleRequired}
                onChange={(e) => setRoleRequired(e.target.value)}
                placeholder="Stockroom Associate"
                className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="roster-start" className="block text-xs font-medium">
                Start
              </label>
              <input
                id="roster-start"
                type="datetime-local"
                required
                value={startsAt}
                onChange={(e) => setStartsAt(e.target.value)}
                className="h-9 w-full rounded-md border border-border-strong bg-input px-2 text-xs tabular-data"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="roster-end" className="block text-xs font-medium">
                End
              </label>
              <input
                id="roster-end"
                type="datetime-local"
                required
                value={endsAt}
                onChange={(e) => setEndsAt(e.target.value)}
                className="h-9 w-full rounded-md border border-border-strong bg-input px-2 text-xs tabular-data"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="roster-rate" className="block text-xs font-medium">
                Pay rate (USD/hr)
              </label>
              <input
                id="roster-rate"
                type="number"
                step="0.5"
                min="1"
                required
                value={hourlyRate}
                onChange={(e) => setHourlyRate(e.target.value)}
                className="h-9 w-full rounded-md border border-border-strong bg-input px-2.5 text-xs tabular-data"
              />
            </div>
            <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-6">
              <input
                type="text"
                aria-label="Shift notes"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional arrival instructions for Workers"
                className="h-9 flex-1 rounded-md border border-border-strong bg-input px-3 text-xs"
              />
              <Button type="submit" size="sm" disabled={busy || sites.length === 0}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Create Shift
              </Button>
            </div>
          </form>
        </section>
      )}

      <section className="overflow-hidden rounded-xl border border-border bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3">
          <h2 className="text-sm font-semibold text-foreground">
            Scheduled Shifts ({visibleShifts.length})
          </h2>
          <select
            aria-label="Filter Shifts by Work Site"
            value={siteFilter}
            onChange={(e) => setSiteFilter(e.target.value)}
            className="h-8 rounded-md border border-border-strong bg-input px-2.5 text-xs"
          >
            <option value="all">All Work Sites</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.name}
              </option>
            ))}
          </select>
        </div>

        <div className="divide-y divide-border">
          {visibleShifts.map((shift) => {
            const site = siteMap.get(shift.work_site_id);
            const workerInput = assignInputs[shift.id] ?? '';
            return (
              <div
                key={shift.id}
                className="flex flex-col justify-between gap-3 px-5 py-3.5 lg:flex-row lg:items-center"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-foreground">
                      {shift.role_required}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      · {site?.name ?? 'Work Site'}
                    </span>
                    <ShiftStatusBadge status={mapShiftToVisualStatus(shift)} />
                    <span className="text-[11px] text-muted-foreground tabular-data">
                      {shift.status} · v{shift.version}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-x-4 text-xs text-muted-foreground tabular-data">
                    <span>
                      {formatShortTime(shift.starts_at)} –{' '}
                      {formatShortTime(shift.ends_at)}
                    </span>
                    <span>
                      {formatCurrencyCents(shift.pay_rate_cents, shift.currency)}
                      /hr
                    </span>
                    <span>{shortWorkerId(shift.assigned_worker_id)}</span>
                  </div>
                </div>

                {canWrite && (
                  <div className="flex flex-wrap items-center gap-2">
                    {shift.status === 'DRAFT' && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() =>
                          void runMutation(
                            () => onPublishShift(shift.id, shift.version),
                            'Shift published.',
                          )
                        }
                      >
                        Publish Shift
                      </Button>
                    )}

                    {(shift.status === 'DRAFT' ||
                      shift.status === 'PUBLISHED') && (
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          aria-label={`Assign Worker ID for ${shift.role_required}`}
                          placeholder="Worker ID"
                          value={workerInput}
                          onChange={(e) =>
                            setAssignInputs((prev) => ({
                              ...prev,
                              [shift.id]: e.target.value,
                            }))
                          }
                          className="h-8 w-44 rounded-md border border-border-strong bg-input px-2 text-xs tabular-data"
                        />
                        <Button
                          size="sm"
                          disabled={busy || !workerInput.trim()}
                          onClick={() =>
                            void runMutation(
                              () =>
                                onAssignShift(shift.id, {
                                  worker_id: workerInput.trim(),
                                  version: shift.version,
                                }),
                              'Worker assigned to Shift.',
                            )
                          }
                        >
                          Assign
                        </Button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
