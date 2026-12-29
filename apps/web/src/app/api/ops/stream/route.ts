import type { NextRequest } from 'next/server';

import { problemResponse, readOpsSessionFromCookies } from '@/lib/ops/bff';
import { getApiInternalUrl } from '@/lib/ops/session';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

export async function GET(request: NextRequest) {
  const session = await readOpsSessionFromCookies();
  if (!session) {
    return problemResponse(
      401,
      'Sign-in required',
      'Your session has expired. Please sign in again.',
    );
  }

  const lastEventId =
    request.headers.get('last-event-id') ??
    request.nextUrl.searchParams.get('last_event_id');

  const upstreamUrl = new URL(`${getApiInternalUrl()}/api/v1/ops/stream`);
  if (lastEventId) {
    upstreamUrl.searchParams.set('last_event_id', lastEventId);
  }

  const upstreamHeaders = new Headers({
    authorization: `Bearer ${session.accessToken}`,
    accept: 'text/event-stream',
  });
  if (lastEventId) {
    upstreamHeaders.set('Last-Event-ID', lastEventId);
  }

  const upstreamRes = await fetch(upstreamUrl.toString(), {
    method: 'GET',
    headers: upstreamHeaders,
    cache: 'no-store',
    signal: request.signal,
  });

  if (!upstreamRes.ok || !upstreamRes.body) {
    return problemResponse(
      upstreamRes.status || 502,
      'Live updates unavailable',
      'Unable to connect to live updates right now. Retrying automatically.',
    );
  }

  return new Response(upstreamRes.body, {
    status: 200,
    headers: {
      'content-type': 'text/event-stream; charset=utf-8',
      'cache-control': 'no-cache, no-transform',
      connection: 'keep-alive',
      'x-accel-buffering': 'no',
    },
  });
}
