'use client';

import { useState } from 'react';
import {
  ArrowCounterClockwise,
  CloudArrowUp,
  MapPin,
  WarningDiamond,
} from '@phosphor-icons/react';

type SyncQueueState = 'needs_attention' | 'uploading' | 'all_synced';

const SYNC_QUEUE_META: Record<
  SyncQueueState,
  {
    label: string;
    statusDetail: string;
    helperText: string;
    badgeClasses: string;
    nextActionLabel: string;
    nextState: SyncQueueState;
  }
> = {
  needs_attention: {
    label: 'Needs Attention',
    statusDetail: 'Saved offline on phone · Waiting for mobile signal',
    helperText:
      'Step through the offline upload queue when signal returns.',
    badgeClasses:
      'border-status-offline-border bg-status-offline-bg text-status-offline-fg',
    nextActionLabel: 'Simulate Reconnect',
    nextState: 'uploading',
  },
  uploading: {
    label: 'Uploading',
    statusDetail: 'Sending verified check-in to your Organization…',
    helperText:
      'Confirming delivery without creating duplicate check-ins.',
    badgeClasses:
      'border-status-backfill-border bg-status-backfill-bg text-status-backfill-fg',
    nextActionLabel: 'Finish Upload',
    nextState: 'all_synced',
  },
  all_synced: {
    label: 'All Synced',
    statusDetail: 'Received by system · Shift active',
    helperText: 'Upload complete. Zero duplicate check-ins created.',
    badgeClasses:
      'border-status-checked-in-border bg-status-checked-in-bg text-status-checked-in-fg',
    nextActionLabel: 'Reset Preview',
    nextState: 'needs_attention',
  },
};

function SyncStateGlyph({ state }: { state: SyncQueueState }) {
  if (state === 'needs_attention') {
    return (
      <svg viewBox="0 0 12 12" className="h-3 w-3 shrink-0" fill="none" aria-hidden="true">
        <circle cx="6" cy="6" r="4.5" stroke="currentColor" strokeWidth="1.4" />
        <path
          d="M6 3.2V6L8.2 7.2"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (state === 'uploading') {
    return (
      <svg
        viewBox="0 0 12 12"
        className="h-3 w-3 shrink-0 animate-transient"
        fill="none"
        aria-hidden="true"
      >
        <circle cx="6" cy="6" r="4.5" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="6" cy="6" r="2" fill="currentColor" />
      </svg>
    );
  }

  return (
    <svg viewBox="0 0 12 12" className="h-3 w-3 shrink-0" fill="none" aria-hidden="true">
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

export function OfflineCheckInPreview() {
  const [syncState, setSyncState] = useState<SyncQueueState>('needs_attention');
  const meta = SYNC_QUEUE_META[syncState];

  return (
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
            Basement stockrooms, warehouses, and remote Work Sites should never
            block a Worker from starting their Shift. The mobile app caches
            upcoming Shifts and Work Site boundaries locally on iOS and Android.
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

        {/* Dark Ops themed preview panel using audited .dark OKLCH tokens */}
        <div className="dark lg:col-span-6">
          <div className="overflow-hidden rounded-xl border border-border bg-background p-6 text-foreground">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
              <div>
                <div className="text-sm font-semibold text-foreground">
                  Field Worker App · iOS &amp; Android
                </div>
                <div className="mt-0.5 text-xs text-muted-foreground">
                  Central Logistics Hub · Gate 4
                </div>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${meta.badgeClasses}`}
              >
                <SyncStateGlyph state={syncState} />
                <span>{meta.label}</span>
              </span>
            </div>

            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-border bg-surface p-4">
                <div className="text-xs text-muted-foreground">
                  Work Site Distance
                </div>
                <div className="mt-1 text-xl font-semibold text-primary tabular-data">
                  28m from site
                </div>
                <div className="mt-1 text-xs text-status-checked-in-fg">
                  Inside <span className="tabular-data">150m</span> Geofence ·
                  Verified check-in
                </div>
              </div>
              <div className="rounded-lg border border-border bg-surface p-4">
                <div className="text-xs text-muted-foreground">
                  Check-In Status
                </div>
                <div className="mt-1 text-sm font-semibold text-foreground tabular-data">
                  Recorded 07:01:44 AM
                </div>
                <div className="mt-1 text-xs text-muted-foreground">
                  {meta.statusDetail}
                </div>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <div className="text-xs text-muted-foreground">
                {meta.helperText}
              </div>
              {syncState === 'all_synced' ? (
                <button
                  type="button"
                  className="inline-flex h-9 items-center justify-center gap-2 whitespace-nowrap rounded-md border border-border-strong bg-surface px-3.5 text-[13px] font-medium text-foreground transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                  onClick={() => setSyncState(meta.nextState)}
                >
                  <ArrowCounterClockwise
                    className="h-3.5 w-3.5"
                    aria-hidden="true"
                  />
                  {meta.nextActionLabel}
                </button>
              ) : (
                <button
                  type="button"
                  className="inline-flex h-9 items-center justify-center gap-2 whitespace-nowrap rounded-md bg-primary px-3.5 text-[13px] font-semibold text-primary-foreground transition-colors hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                  onClick={() => setSyncState(meta.nextState)}
                >
                  <CloudArrowUp
                    className="h-4 w-4"
                    weight="bold"
                    aria-hidden="true"
                  />
                  {meta.nextActionLabel}
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
