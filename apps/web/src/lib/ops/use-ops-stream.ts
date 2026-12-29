'use client';

import { useEffect, useRef, useState } from 'react';
import { useQueryClient, type QueryClient } from '@tanstack/react-query';

import { opsQueryKeys } from '@/lib/ops/api-client';
import type { OpsStreamEvent, Shift } from '@/lib/ops/types';

export type StreamConnectionState = 'connecting' | 'live' | 'reconnecting';

const STREAM_EVENT_TYPES = [
  'shift.created',
  'shift.updated',
  'shift.published',
  'shift.assigned',
  'shift.claimed',
  'shift.approved',
  'attendance.synced',
  'exception.flagged',
  'exception.resolved',
] as const;

export function applyOpsStreamEvent(
  queryClient: QueryClient,
  event: OpsStreamEvent,
): void {
  const targetShiftId =
    event.shift_id ??
    (event.resource_type === 'shift' ? event.resource_id : undefined);

  const nextStatus = event.shift_status ?? event.status;

  // Optimistically patch cached Shift lists immediately for zero-lag timeline updates
  if (targetShiftId && (nextStatus || event.version !== undefined)) {
    queryClient.setQueriesData<Shift[]>(
      { queryKey: opsQueryKeys.shifts() },
      (existing) => {
        if (!existing) return existing;
        return existing.map((shift) => {
          if (shift.id !== targetShiftId) return shift;
          return {
            ...shift,
            status: nextStatus ?? shift.status,
            version: event.version ?? shift.version,
            assigned_worker_id:
              event.assigned_worker_id !== undefined
                ? event.assigned_worker_id
                : shift.assigned_worker_id,
            updated_at: event.occurred_at || shift.updated_at,
          };
        });
      },
    );
  }

  // Invalidate affected query groups so full DTOs reconcile cleanly
  void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });

  if (
    event.event_type === 'attendance.synced' ||
    event.event_type === 'exception.flagged' ||
    event.event_type === 'exception.resolved'
  ) {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.attendance() });
  }

  if (
    event.event_type === 'shift.approved' ||
    event.event_type === 'exception.resolved' ||
    event.event_type === 'attendance.synced'
  ) {
    void queryClient.invalidateQueries({ queryKey: opsQueryKeys.timesheets() });
  }
}

export function useOpsStream(enabled: boolean = true) {
  const queryClient = useQueryClient();
  const [connectionState, setConnectionState] =
    useState<StreamConnectionState>(enabled ? 'connecting' : 'reconnecting');
  const [lastEventId, setLastEventId] = useState<string | null>(null);
  const lastEventIdRef = useRef<string | null>(null);
  const reconnectAttemptRef = useRef(0);

  useEffect(() => {
    if (!enabled || typeof EventSource === 'undefined') {
      return;
    }

    let disposed = false;
    let source: EventSource | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (disposed) return;

      const cursor = lastEventIdRef.current;
      const url = cursor
        ? `/api/ops/stream?last_event_id=${encodeURIComponent(cursor)}`
        : '/api/ops/stream';

      source = new EventSource(url);

      source.onopen = () => {
        if (disposed) return;
        const wasReconnect = reconnectAttemptRef.current > 0;
        reconnectAttemptRef.current = 0;
        setConnectionState('live');
        if (wasReconnect) {
          // Snapshot reconciliation after reconnecting
          void queryClient.invalidateQueries({ queryKey: opsQueryKeys.all });
        }
      };

      const handleEvent = (raw: MessageEvent) => {
        if (disposed) return;
        try {
          const parsed = JSON.parse(String(raw.data)) as OpsStreamEvent;
          const evId = raw.lastEventId || parsed.event_id;
          if (evId) {
            lastEventIdRef.current = evId;
            setLastEventId(evId);
          }
          applyOpsStreamEvent(queryClient, parsed);
        } catch {
          // Ignore malformed keepalive frames
        }
      };

      for (const eventType of STREAM_EVENT_TYPES) {
        source.addEventListener(eventType, handleEvent as EventListener);
      }

      source.onerror = () => {
        if (disposed) return;
        source?.close();
        source = null;
        setConnectionState('reconnecting');

        const attempt = reconnectAttemptRef.current;
        reconnectAttemptRef.current = Math.min(attempt + 1, 6);
        const delayMs = Math.min(1000 * 2 ** attempt, 30_000);
        reconnectTimer = setTimeout(connect, delayMs);
      };
    };

    connect();

    // Periodic snapshot reconciliation (every 60s)
    const reconcileTimer = setInterval(() => {
      if (!disposed) {
        void queryClient.invalidateQueries({ queryKey: opsQueryKeys.shifts() });
        void queryClient.invalidateQueries({
          queryKey: opsQueryKeys.attendance(),
        });
      }
    }, 60_000);

    return () => {
      disposed = true;
      source?.close();
      if (reconnectTimer) clearTimeout(reconnectTimer);
      clearInterval(reconcileTimer);
    };
  }, [enabled, queryClient]);

  return { connectionState, lastEventId };
}
