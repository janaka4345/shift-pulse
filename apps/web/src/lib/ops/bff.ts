import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';

import {
  OPS_SESSION_COOKIE,
  type OpsSessionPayload,
  unsealSession,
} from '@/lib/ops/session';

const ALLOWED_ROOT_SEGMENTS = new Set([
  'auth',
  'client-tenants',
  'work-sites',
  'shifts',
  'attendance',
  'exceptions',
  'timesheets',
  'scope-grants',
  'audit-logs',
]);

const SAFE_SEGMENT_RE = /^[a-zA-Z0-9_-]+$/;

export function isAllowedOpsProxyPath(segments: string[]): boolean {
  if (segments.length === 0 || segments.length > 4) {
    return false;
  }
  if (!ALLOWED_ROOT_SEGMENTS.has(segments[0])) {
    return false;
  }
  return segments.every((segment) => SAFE_SEGMENT_RE.test(segment));
}

export function buildUpstreamApiUrl(
  baseUrl: string,
  segments: string[],
  search: string = '',
): string {
  const normalizedBase = baseUrl.replace(/\/+$/, '');
  const joinedPath = segments.map((s) => encodeURIComponent(s)).join('/');
  return `${normalizedBase}/api/v1/${joinedPath}${search}`;
}

export function problemResponse(
  status: number,
  title: string,
  detail: string,
  type: string = 'https://shiftpulse.io/problems/error',
): NextResponse {
  return NextResponse.json(
    { type, title, status, detail },
    {
      status,
      headers: { 'content-type': 'application/problem+json' },
    },
  );
}

export async function readOpsSessionFromCookies(): Promise<OpsSessionPayload | null> {
  const cookieStore = await cookies();
  const raw = cookieStore.get(OPS_SESSION_COOKIE)?.value;
  return unsealSession(raw);
}
