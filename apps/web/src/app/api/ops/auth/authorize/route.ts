import crypto from 'node:crypto';
import { NextResponse, type NextRequest } from 'next/server';

import { problemResponse } from '@/lib/ops/bff';
import {
  OPS_AUTH_STATE_COOKIE,
  buildWorkOsAuthorizeUrl,
  isTestJwksAuthAllowed,
  sessionCookieOptions,
} from '@/lib/ops/session';

export async function POST(request: NextRequest) {
  let body: { email?: string; method?: 'sso' | 'magic'; next?: string };
  try {
    body = (await request.json()) as {
      email?: string;
      method?: 'sso' | 'magic';
      next?: string;
    };
  } catch {
    return problemResponse(
      400,
      'Invalid request',
      'Enter a valid work email address to continue.',
    );
  }

  const email = body.email?.trim() ?? '';
  if (!email || !email.includes('@')) {
    return problemResponse(
      422,
      'Valid work email required',
      'Enter your work email address so we can route you to your company sign-in.',
    );
  }

  const clientId = process.env.WORKOS_CLIENT_ID?.trim();
  const redirectUri =
    process.env.WORKOS_REDIRECT_URI?.trim() ||
    `${request.nextUrl.origin}/api/auth/callback`;

  if (!clientId || clientId.startsWith('replace-with-')) {
    if (isTestJwksAuthAllowed()) {
      return NextResponse.json({
        mode: 'local_session',
        message:
          'Company sign-in is not configured in this local environment. Use a local access token below to start a session.',
      });
    }
    return problemResponse(
      503,
      'Company sign-in unavailable',
      'Company sign-in is not configured for this Organization yet. Contact your Organization Admin.',
    );
  }

  const statePayload = JSON.stringify({
    nonce: crypto.randomBytes(16).toString('base64url'),
    next:
      body.next && body.next.startsWith('/ops') ? body.next : '/ops',
  });
  const encodedState = Buffer.from(statePayload, 'utf8').toString('base64url');

  const authorizeUrl = buildWorkOsAuthorizeUrl({
    clientId,
    redirectUri,
    email,
    state: encodedState,
    method: body.method === 'magic' ? 'magic' : 'sso',
  });

  const response = NextResponse.json({
    mode: 'redirect',
    authorize_url: authorizeUrl,
  });
  response.cookies.set(OPS_AUTH_STATE_COOKIE, encodedState, {
    ...sessionCookieOptions(),
    maxAge: 600,
  });
  return response;
}
