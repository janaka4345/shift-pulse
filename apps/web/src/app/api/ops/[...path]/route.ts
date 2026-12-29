import type { NextRequest } from 'next/server';

import {
  buildUpstreamApiUrl,
  isAllowedOpsProxyPath,
  problemResponse,
  readOpsSessionFromCookies,
} from '@/lib/ops/bff';
import { getApiInternalUrl } from '@/lib/ops/session';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

async function proxyOpsRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const session = await readOpsSessionFromCookies();
  if (!session) {
    return problemResponse(
      401,
      'Sign-in required',
      'Your session has expired. Please sign in again.',
    );
  }

  const { path } = await context.params;
  if (!isAllowedOpsProxyPath(path)) {
    return problemResponse(
      404,
      'Endpoint not found',
      'The requested operational resource does not exist.',
    );
  }

  const upstreamUrl = buildUpstreamApiUrl(
    getApiInternalUrl(),
    path,
    request.nextUrl.search,
  );

  const headers = new Headers({
    authorization: `Bearer ${session.accessToken}`,
    accept: 'application/json',
  });

  let body: string | undefined;
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    const contentType = request.headers.get('content-type');
    if (contentType) {
      headers.set('content-type', contentType);
    }
    body = await request.text();
  }

  const upstreamRes = await fetch(upstreamUrl, {
    method: request.method,
    headers,
    body: body && body.length > 0 ? body : undefined,
    cache: 'no-store',
  });

  const responseHeaders = new Headers();
  const contentType = upstreamRes.headers.get('content-type');
  if (contentType) {
    responseHeaders.set('content-type', contentType);
  }
  responseHeaders.set('cache-control', 'no-store');

  if (upstreamRes.status === 204) {
    return new Response(null, { status: 204, headers: responseHeaders });
  }

  const responseText = await upstreamRes.text();
  return new Response(responseText, {
    status: upstreamRes.status,
    headers: responseHeaders,
  });
}

export const GET = proxyOpsRequest;
export const POST = proxyOpsRequest;
export const PATCH = proxyOpsRequest;
export const DELETE = proxyOpsRequest;
