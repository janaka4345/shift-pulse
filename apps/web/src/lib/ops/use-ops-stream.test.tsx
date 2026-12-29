import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { opsQueryKeys } from '@/lib/ops/api-client';
import type { Shift } from '@/lib/ops/types';
import {
  applyOpsStreamEvent,
  useOpsStream,
} from '@/lib/ops/use-ops-stream';

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  readonly url: string;
  onopen: ((ev: Event) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  listeners = new Map<string, Set<(ev: MessageEvent) => void>>();
  closed = false;

  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: (ev: MessageEvent) => void) {
    if (!this.listeners.has(type)) {
      this.listeners.set(type, new Set());
    }
    this.listeners.get(type)!.add(listener);
  }

  removeEventListener(type: string, listener: (ev: MessageEvent) => void) {
    this.listeners.get(type)?.delete(listener);
  }

  emit(type: string, payload: Record<string, unknown>, lastEventId?: string) {
    const ev = new MessageEvent(type, {
      data: JSON.stringify(payload),
      lastEventId: lastEventId ?? String(payload.event_id ?? ''),
    });
    for (const listener of this.listeners.get(type) ?? []) {
      listener(ev);
    }
  }

  close() {
    this.closed = true;
  }
}

const SAMPLE_SHIFT: Shift = {
  id: 'shift-1',
  org_id: 'org-1',
  client_tenant_id: 'tenant-1',
  work_site_id: 'site-1',
  assigned_worker_id: 'worker-1',
  role_required: 'Floor Lead',
  starts_at: '2026-12-29T08:00:00Z',
  ends_at: '2026-12-29T16:00:00Z',
  pay_rate_cents: 2600,
  currency: 'USD',
  status: 'ASSIGNED',
  version: 1,
  notes: null,
  created_at: '2026-12-28T10:00:00Z',
  updated_at: '2026-12-28T10:00:00Z',
};

describe('Ops SSE live stream & TanStack Query cache updates', () => {
  beforeEach(() => {
    FakeEventSource.instances = [];
    vi.stubGlobal('EventSource', FakeEventSource);
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('patches cached Shift status and invalidates affected queries on exception.flagged and shift.approved', async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(opsQueryKeys.shifts(), [SAMPLE_SHIFT]);
    const invalidateSpy = vi.spyOn(queryClient, 'invalidateQueries');

    applyOpsStreamEvent(queryClient, {
      event_id: '01950000-0000-7000-8000-000000000001',
      org_id: 'org-1',
      event_type: 'exception.flagged',
      resource_type: 'attendance_event',
      resource_id: 'att-1',
      shift_id: 'shift-1',
      shift_status: 'EXCEPTION_REVIEW',
      occurred_at: '2026-12-29T08:15:00Z',
    });

    const patched = queryClient.getQueryData<Shift[]>(opsQueryKeys.shifts());
    expect(patched?.[0].status).toBe('EXCEPTION_REVIEW');
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: opsQueryKeys.shifts(),
    });
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: opsQueryKeys.attendance(),
    });

    applyOpsStreamEvent(queryClient, {
      event_id: '01950000-0000-7000-8000-000000000002',
      org_id: 'org-1',
      event_type: 'exception.resolved',
      resource_type: 'shift',
      resource_id: 'shift-1',
      shift_id: 'shift-1',
      shift_status: 'APPROVED',
      version: 2,
      occurred_at: '2026-12-29T08:25:00Z',
    });

    const resolved = queryClient.getQueryData<Shift[]>(opsQueryKeys.shifts());
    expect(resolved?.[0].status).toBe('APPROVED');
    expect(resolved?.[0].version).toBe(2);
    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: opsQueryKeys.timesheets(),
    });
  });

  it('connects to /api/ops/stream, tracks Last-Event-ID, and reconnects with last_event_id after errors', () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(opsQueryKeys.shifts(), [SAMPLE_SHIFT]);
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );

    const { result, unmount } = renderHook(() => useOpsStream(true), {
      wrapper,
    });

    expect(FakeEventSource.instances).toHaveLength(1);
    const first = FakeEventSource.instances[0];
    expect(first.url).toBe('/api/ops/stream');

    act(() => {
      first.onopen?.(new Event('open'));
    });
    expect(result.current.connectionState).toBe('live');

    act(() => {
      first.emit('shift.published', {
        event_id: 'ev-uuid7-001',
        org_id: 'org-1',
        event_type: 'shift.published',
        resource_type: 'shift',
        resource_id: 'shift-1',
        shift_id: 'shift-1',
        status: 'PUBLISHED',
        version: 2,
        occurred_at: '2026-12-29T08:01:00Z',
      });
    });

    expect(result.current.lastEventId).toBe('ev-uuid7-001');

    // Simulate drop -> schedules reconnect with last_event_id
    act(() => {
      first.onerror?.(new Event('error'));
    });
    expect(first.closed).toBe(true);
    expect(result.current.connectionState).toBe('reconnecting');

    act(() => {
      vi.advanceTimersByTime(1500);
    });

    expect(FakeEventSource.instances).toHaveLength(2);
    expect(FakeEventSource.instances[1].url).toBe(
      '/api/ops/stream?last_event_id=ev-uuid7-001',
    );

    unmount();
    expect(FakeEventSource.instances[1].closed).toBe(true);
  });
});
