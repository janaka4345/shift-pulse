import { NextResponse, type NextRequest } from 'next/server';

import { resolvePublicOrigin } from '@/lib/ops/origin';
import {
  OPS_AUTH_STATE_COOKIE,
  OPS_SESSION_COOKIE,
  SESSION_TTL_MS,
  sealSession,
  sessionCookieOptions,
} from '@/lib/ops/session';

export async function GET(request: NextRequest) {
  const publicOrigin = resolvePublicOrigin(request);
  const code = request.nextUrl.searchParams.get('code');
  const state = request.nextUrl.searchParams.get('state');
  const expectedState = request.cookies.get(OPS_AUTH_STATE_COOKIE)?.value;

  const signInErrorUrl = (reason: string) => {
    const url = new URL('/ops/sign-in', publicOrigin);
    url.searchParams.set('error', reason);
    return NextResponse.redirect(url, 307);
  };

  if (!code || !state || !expectedState || state !== expectedState) {
    return signInErrorUrl('session_expired');
  }

  const apiKey = process.env.WORKOS_API_KEY?.trim();
  const clientId = process.env.WORKOS_CLIENT_ID?.trim();
  if (!apiKey || !clientId) {
    return signInErrorUrl('not_configured');
  }

  let nextPath = '/ops';
  try {
    const decoded = JSON.parse(
      Buffer.from(state, 'base64url').toString('utf8'),
    ) as { next?: string };
    if (decoded.next && decoded.next.startsWith('/ops')) {
      nextPath = decoded.next;
    }
  } catch {
    nextPath = '/ops';
  }

  const authRes = await fetch(
    'https://api.workos.com/user_management/authenticate',
    {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        client_id: clientId,
        client_secret: apiKey,
        grant_type: 'authorization_code',
        code,
      }),
      cache: 'no-store',
    },
  );

  if (!authRes.ok) {
    return signInErrorUrl('sign_in_failed');
  }

  const authData = (await authRes.json()) as {
    access_token?: string;
    refresh_token?: string;
    user?: { email?: string };
  };

  if (!authData.access_token) {
    return signInErrorUrl('sign_in_failed');
  }

  const sealed = sealSession({
    accessToken: authData.access_token,
    refreshToken: authData.refresh_token ?? null,
    email: authData.user?.email ?? null,
    expiresAt: Date.now() + SESSION_TTL_MS,
  });

  const response = NextResponse.redirect(new URL(nextPath, publicOrigin), 307);
  response.cookies.set(OPS_SESSION_COOKIE, sealed, sessionCookieOptions());
  response.cookies.delete(OPS_AUTH_STATE_COOKIE);
  return response;
}
