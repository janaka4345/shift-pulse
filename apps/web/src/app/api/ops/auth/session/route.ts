import { NextResponse, type NextRequest } from 'next/server';

import { problemResponse } from '@/lib/ops/bff';
import {
  OPS_SESSION_COOKIE,
  SESSION_TTL_MS,
  getApiInternalUrl,
  isTestJwksAuthAllowed,
  sealSession,
  sessionCookieOptions,
} from '@/lib/ops/session';

export async function POST(request: NextRequest) {
  if (!isTestJwksAuthAllowed()) {
    return problemResponse(
      403,
      'Local session sign-in disabled',
      'Direct token sign-in is only available in local and automated test environments.',
    );
  }

  let body: { bearer_token?: string };
  try {
    body = (await request.json()) as { bearer_token?: string };
  } catch {
    return problemResponse(
      400,
      'Invalid request',
      'Provide a valid access token to start a local session.',
    );
  }

  const token = body.bearer_token?.trim();
  if (!token) {
    return problemResponse(
      422,
      'Access token required',
      'Provide a valid access token to start a local session.',
    );
  }

  const meRes = await fetch(`${getApiInternalUrl()}/api/v1/auth/me`, {
    method: 'GET',
    headers: {
      authorization: `Bearer ${token}`,
      accept: 'application/json',
    },
    cache: 'no-store',
  });

  if (!meRes.ok) {
    return problemResponse(
      401,
      'Sign-in failed',
      'The provided access token was rejected. Check your credentials and try again.',
    );
  }

  const principal = (await meRes.json()) as {
    user_id: string;
    org_id: string;
    role: string;
    email?: string | null;
    permissions: string[];
  };

  if (principal.role === 'worker') {
    return problemResponse(
      403,
      'Command Center access restricted',
      'Workers use the ShiftPulse mobile app for shifts and check-ins.',
    );
  }

  const sealed = sealSession({
    accessToken: token,
    email: principal.email ?? null,
    expiresAt: Date.now() + SESSION_TTL_MS,
  });

  const response = NextResponse.json({ principal });
  response.cookies.set(OPS_SESSION_COOKIE, sealed, sessionCookieOptions());
  return response;
}
