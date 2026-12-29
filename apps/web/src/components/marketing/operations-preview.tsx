'use client';

import { useState } from 'react';
import {
  ArrowCounterClockwise,
  CalendarBlank,
  CheckCircle,
  CloudArrowUp,
  MapPin,
  WarningDiamond,
} from '@phosphor-icons/react';

import { Button } from '@/components/ui/button';
import {
  ShiftStatusBadge,
  type ShiftStatusKey,
} from '@/components/marketing/shift-status-badge';
import { cn } from '@/lib/utils';

type Horizon = '8h' | '24h' | '7d';

interface HorizonSnapshot {
  label: string;
  checkedIn: number;
  late: number;
  offline: number;
  open: number;
}

const HORIZON_SNAPSHOTS: Record<Horizon, HorizonSnapshot> = {
  '8h': {
    label: '8-hour active window · 14 Client Tenants',
    checkedIn: 142,
    late: 4,
    offline: 3,
    open: 2,
  },
  '24h': {
    label: '24-hour coverage · 14 Client Tenants',
    checkedIn: 418,
    late: 7,
    offline: 5,
    open: 6,
  },
  '7d': {
    label: '7-day staffing outlook · 14 Client Tenants',
    checkedIn: 2890,
    late: 19,
    offline: 11,
    open: 24,
  },
};

interface PreviewShift {
  id: string;
  site: string;
  zone: string;
  worker: string;
  window: string;
  status: ShiftStatusKey;
  recordedOnPhone: string;
  receivedBySystem: string;
  detail: string;
  actionLabel: string;
}

const PREVIEW_SHIFTS: PreviewShift[] = [
  {
    id: 'SHF-8841',
    site: 'Midtown Retail Flagship',
    zone: 'Floor 2 · Stockroom',
    worker: 'Maya Patel',
    window: '07:30 – 15:30',
    status: 'sync_conflict',
    recordedOnPhone: '07:29:12 AM (offline)',
    receivedBySystem: '07:43:28 AM (+14 min)',
    detail:
      'Phone lost signal in basement stockroom. Check-in was saved on device and uploaded automatically upon reconnecting.',
    actionLabel: 'Approve Event',
  },
  {
    id: 'SHF-8842',
    site: 'Central Logistics Hub',
    zone: 'Gate 4 · Receiving',
    worker: 'Devon Brooks',
    window: '07:00 – 15:00',
    status: 'offline_pending',
    recordedOnPhone: '07:01:44 AM (saved offline)',
    receivedBySystem: 'Waiting for connection',
    detail:
      'Verified 24m inside the Work Site boundary. Queued securely on phone and ready to upload automatically.',
    actionLabel: 'Approve Event',
  },
  {
    id: 'SHF-8843',
    site: 'Airport Cargo Annex',
    zone: 'Bay 9 · Night Handover',
    worker: 'Unassigned',
    window: '08:00 – 16:00',
    status: 'backfill_active',
    recordedOnPhone: 'No arrival yet',
    receivedBySystem: 'Replacement search active',
    detail:
      'Assigned Worker reported an emergency. Nearby eligible Workers are being notified to claim this Shift.',
    actionLabel: 'Find Replacement',
  },
  {
    id: 'SHF-8844',
    site: 'Harbor Cold Storage',
    zone: 'Dock B · Morning Crew',
    worker: 'Elena Rostova',
    window: '06:00 – 14:00',
    status: 'checked_in',
    recordedOnPhone: '05:58:09 AM (on site)',
    receivedBySystem: '05:58:10 AM (verified)',
    detail:
      'Verified 18m inside Work Site boundary. Timesheet will calculate payable hours automatically at check-out.',
    actionLabel: 'Approve Event',
  },
];

type SyncDemoState = 'offline' | 'synced';

export function OperationsPreview() {
  const [horizon, setHorizon] = useState<Horizon>('8h');
  const [selectedShiftId, setSelectedShiftId] = useState<string>(
    PREVIEW_SHIFTS[0].id,
  );
  const [resolvedIds, setResolvedIds] = useState<Record<string, boolean>>({});
  const [syncState, setSyncState] = useState<SyncDemoState>('offline');

  const snapshot = HORIZON_SNAPSHOTS[horizon];
  const selectedShift =
    PREVIEW_SHIFTS.find((shift) => shift.id === selectedShiftId) ??
    PREVIEW_SHIFTS[0];
  const isResolved = Boolean(resolvedIds[selectedShift.id]);

  return (
    <div className="space-y-20">
      {/* Live Shift Timeline Interactive Preview */}
      <section
        id="live-operations"
        aria-labelledby="live-operations-heading"
        className="scroll-mt-24"
      >
        <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div className="max-w-2xl">
            <h2
              id="live-operations-heading"
              className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl"
            >
              Calm live timeline for multi-site dispatch
            </h2>
            <p className="mt-2 text-base leading-relaxed text-muted-foreground">
              Normal verified Shifts stay quiet so late arrivals, offline
              check-ins, and open Shifts stand out immediately across every
              Client Tenant.
            </p>
          </div>
          <div
            className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface p-1 self-start"
            role="group"
            aria-label="Timeline window"
          >
            {(['8h', '24h', '7d'] as Horizon[]).map((windowOption) => (
              <button
                key={windowOption}
                type="button"
                aria-pressed={horizon === windowOption}
                onClick={() => setHorizon(windowOption)}
                className={cn(
                  'rounded-md px-3 py-1.5 text-xs font-semibold tabular-data transition-colors',
                  horizon === windowOption
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                )}
              >
                {windowOption}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-hidden rounded-xl border border-border bg-surface">
          {/* Board Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-card px-5 py-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <CalendarBlank
                className="h-4 w-4 text-primary-text"
                weight="fill"
                aria-hidden="true"
              />
              <span>Live Shifts Timeline</span>
              <span className="text-xs font-normal text-muted-foreground">
                · {snapshot.label}
              </span>
            </div>
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-primary-text tabular-data">
              <span
                className="h-2 w-2 rounded-full bg-primary-text"
                aria-hidden="true"
              />
              Live
            </span>
          </div>

          {/* Hairline-Divided KPI Strip */}
          <div className="grid grid-cols-2 divide-y divide-border border-b border-border sm:grid-cols-4 sm:divide-x sm:divide-y-0">
            <div className="px-5 py-3.5">
              <div className="text-xs text-muted-foreground">Checked In</div>
              <div className="mt-1 text-2xl font-semibold text-foreground tabular-data">
                {snapshot.checkedIn}
              </div>
            </div>
            <div className="px-5 py-3.5">
              <div className="text-xs font-medium text-status-late-fg">
                Late
              </div>
              <div className="mt-1 text-2xl font-semibold text-status-late-fg tabular-data">
                {snapshot.late}
              </div>
            </div>
            <div className="px-5 py-3.5">
              <div className="text-xs text-muted-foreground">Saved Offline</div>
              <div className="mt-1 text-2xl font-semibold text-status-offline-fg tabular-data">
                {snapshot.offline}
              </div>
            </div>
            <div className="px-5 py-3.5">
              <div className="text-xs text-muted-foreground">Open Shifts</div>
              <div className="mt-1 text-2xl font-semibold text-primary-text tabular-data">
                {snapshot.open}
              </div>
            </div>
          </div>

          {/* Interactive Shift Rows */}
          <div className="divide-y divide-border">
            {PREVIEW_SHIFTS.map((shift) => {
              const active = shift.id === selectedShift.id;
              const shiftResolved = Boolean(resolvedIds[shift.id]);
              return (
                <button
                  key={shift.id}
                  type="button"
                  onClick={() => setSelectedShiftId(shift.id)}
                  aria-pressed={active}
                  className={cn(
                    'flex w-full flex-col justify-between gap-2 px-5 py-3.5 text-left transition-colors sm:flex-row sm:items-center',
                    active ? 'bg-accent/60' : 'bg-surface hover:bg-muted/60',
                  )}
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-foreground">
                        {shift.site}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {shift.zone}
                      </span>
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
                      <span>{shift.worker}</span>
                      <span className="tabular-data">{shift.window}</span>
                    </div>
                  </div>
                  <div className="shrink-0">
                    <ShiftStatusBadge
                      status={shiftResolved ? 'checked_in' : shift.status}
                    />
                  </div>
                </button>
              );
            })}
          </div>

          {/* Docked Exception Triage Bar */}
          <div className="border-t border-border bg-card px-5 py-4">
            <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
                  <WarningDiamond
                    className="h-4 w-4 text-status-conflict-fg"
                    weight="fill"
                    aria-hidden="true"
                  />
                  <span>
                    Exception Review · {selectedShift.site} ({selectedShift.worker})
                  </span>
                </div>
                <p className="max-w-2xl text-xs leading-relaxed text-muted-foreground">
                  {selectedShift.detail}
                </p>
                <div className="flex flex-wrap gap-x-6 gap-y-1 pt-1 text-xs">
                  <div>
                    <span className="text-muted-foreground">
                      Recorded on phone:{' '}
                    </span>
                    <span className="font-medium text-foreground tabular-data">
                      {selectedShift.recordedOnPhone}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">
                      Received by system:{' '}
                    </span>
                    <span className="font-medium text-foreground tabular-data">
                      {selectedShift.receivedBySystem}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                {isResolved ? (
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-status-checked-in-border bg-status-checked-in-bg px-3.5 py-2 text-xs font-semibold text-status-checked-in-fg">
                    <CheckCircle className="h-4 w-4" weight="fill" />
                    Resolved · Timesheet updated
                  </span>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() =>
                      setResolvedIds((prev) => ({
                        ...prev,
                        [selectedShift.id]: true,
                      }))
                    }
                  >
                    {selectedShift.actionLabel}
                  </Button>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Offline Check-In Verification Preview */}
      <section
        id="field-mobile"
        aria-labelledby="field-mobile-heading"
        className="scroll-mt-24"
      >
        <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
          <div className="space-y-4 lg:col-span-6">
            <h2
              id="field-mobile-heading"
              className="text-2xl font-semibold tracking-tight text-foreground sm:text-3xl"
            >
              Field check-ins that work in dead zones
            </h2>
            <p className="text-base leading-relaxed text-muted-foreground">
              Basement stockrooms, warehouses, and remote Work Sites should
              never block a Worker from starting their Shift. The mobile app
              caches upcoming Shifts and Work Site boundaries locally on iOS and
              Android.
            </p>
            <ul className="space-y-3 pt-1 text-sm text-foreground">
              <li className="flex items-start gap-2.5">
                <MapPin
                  className="mt-0.5 h-4 w-4 shrink-0 text-primary-text"
                  weight="fill"
                  aria-hidden="true"
                />
                <span>
                  <strong>On-site boundary check:</strong> Workers see exact
                  distance to their Work Site before sliding to check in.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <CloudArrowUp
                  className="mt-0.5 h-4 w-4 shrink-0 text-primary-text"
                  weight="fill"
                  aria-hidden="true"
                />
                <span>
                  <strong>Saved offline, uploaded automatically:</strong> Every
                  check-in is saved locally first and synced without duplicates
                  when signal returns.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <WarningDiamond
                  className="mt-0.5 h-4 w-4 shrink-0 text-primary-text"
                  weight="fill"
                  aria-hidden="true"
                />
                <span>
                  <strong>No silent overwrites:</strong> Late or out-of-range
                  check-ins route to Exception Review with both phone and system
                  timestamps preserved.
                </span>
              </li>
            </ul>
          </div>

          <div className="lg:col-span-6">
            <div className="overflow-hidden rounded-xl border border-border bg-[#0B0E0F] p-6 text-[#EAEDEF]">
              <div className="flex items-center justify-between border-b border-[#232A30] pb-4">
                <div>
                  <div className="text-sm font-semibold">
                    Field Worker App · iOS &amp; Android
                  </div>
                  <div className="mt-0.5 text-xs text-[#9BA6AD]">
                    Central Logistics Hub · Gate 4
                  </div>
                </div>
                <span
                  className={cn(
                    'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold',
                    syncState === 'offline'
                      ? 'border-[#7A5B14] bg-[#312406] text-[#F1CF7B]'
                      : 'border-[#1E6B41] bg-[#0C2A18] text-[#89DFA8]',
                  )}
                >
                  {syncState === 'offline' ? 'Saved Offline (1)' : 'All Synced'}
                </span>
              </div>

              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <div className="rounded-lg border border-[#232A30] bg-[#121518] p-4">
                  <div className="text-xs text-[#9BA6AD]">
                    Work Site Distance
                  </div>
                  <div className="mt-1 text-xl font-semibold text-[#58D3DB] tabular-data">
                    28m from site
                  </div>
                  <div className="mt-1 text-xs text-[#89DFA8]">
                    Inside 150m Geofence · Verified check-in
                  </div>
                </div>
                <div className="rounded-lg border border-[#232A30] bg-[#121518] p-4">
                  <div className="text-xs text-[#9BA6AD]">Check-In Status</div>
                  <div className="mt-1 text-sm font-semibold text-[#EAEDEF] tabular-data">
                    Recorded 07:01:44 AM
                  </div>
                  <div className="mt-1 text-xs text-[#9BA6AD]">
                    {syncState === 'offline'
                      ? 'Waiting for mobile signal to upload'
                      : 'Received by system · Shift active'}
                  </div>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#232A30] pt-4">
                <div className="text-xs text-[#9BA6AD]">
                  {syncState === 'offline'
                    ? 'Tap to preview automatic background upload on reconnect.'
                    : 'Upload complete. Zero duplicate punches created.'}
                </div>
                {syncState === 'offline' ? (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => setSyncState('synced')}
                  >
                    <CloudArrowUp className="h-4 w-4" weight="bold" />
                    Simulate Reconnect
                  </Button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setSyncState('offline')}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[#364148] bg-[#1A1F22] px-3 py-1.5 text-xs font-medium text-[#EAEDEF] hover:bg-[#232A30]"
                  >
                    <ArrowCounterClockwise className="h-3.5 w-3.5" />
                    Reset Preview
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
