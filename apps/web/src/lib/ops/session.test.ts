import { describe, expect, it } from 'vitest';
import { NextRequest } from 'next/server';

import {
  OPS_SESSION_COOKIE,
  buildWorkOsAuthorizeUrl,
  isTestJwksAuthAllowed,
  sealSession,
  unsealSession,
} from '@/lib/ops/session';
import { config as middlewareConfig, middleware } from '@/middleware';

const TEST_SECRET = '0123456789abcdef0123456789abcdef';

describe('Ops BFF session & middleware isolation', () => {
  it('seals and unseals an encrypted session payload and rejects tampering or expiry', () => {
    const sealed = sealSession(
      {
        accessToken: 'eyJhbGciOiJSUzI1NiJ9.payload.sig',
        email: 'ops.lead@northgatestaffing.com',
        expiresAt: Date.now() + 60_000,
      },
      TEST_SECRET,
    );

    expect(sealed).not.toContain('eyJhbGciOiJSUzI1NiJ9');

    const decoded = unsealSession(sealed, TEST_SECRET);
    expect(decoded).not.toBeNull();
    expect(decoded?.accessToken).toBe('eyJhbGciOiJSUzI1NiJ9.payload.sig');
    expect(decoded?.email).toBe('ops.lead@northgatestaffing.com');

    // Tampered token fails GCM auth tag verification
    const tampered = `${sealed.slice(0, -2)}aa`;
    expect(unsealSession(tampered, TEST_SECRET)).toBeNull();

    // Wrong secret fails
    expect(
      unsealSession(sealed, 'fedcba9876543210fedcba9876543210'),
    ).toBeNull();

    // Expired session returns null
    const expired = sealSession(
      {
        accessToken: 'expired-token',
        expiresAt: Date.now() - 1_000,
      },
      TEST_SECRET,
    );
    expect(unsealSession(expired, TEST_SECRET)).toBeNull();
  });

  it('refuses test_jwks session minting in dev and prod environments', () => {
    expect(
      isTestJwksAuthAllowed({ AUTH_MODE: 'test_jwks', APP_ENV: 'local' }),
    ).toBe(true);
    expect(
      isTestJwksAuthAllowed({ AUTH_MODE: 'test_jwks', APP_ENV: 'test' }),
    ).toBe(true);
    expect(
      isTestJwksAuthAllowed({ AUTH_MODE: 'test_jwks', APP_ENV: 'dev' }),
    ).toBe(false);
    expect(
      isTestJwksAuthAllowed({ AUTH_MODE: 'test_jwks', APP_ENV: 'prod' }),
    ).toBe(false);
    expect(
      isTestJwksAuthAllowed({ AUTH_MODE: 'workos', APP_ENV: 'local' }),
    ).toBe(false);
  });

  it('builds a WorkOS AuthKit identifier-first authorize URL with login_hint and state', () => {
    const url = new URL(
      buildWorkOsAuthorizeUrl({
        clientId: 'client_123',
        redirectUri: 'http://localhost:8080/api/auth/callback',
        email: 'ops.lead@northgatestaffing.com',
        state: 'csrf-state-xyz',
        method: 'sso',
      }),
    );

    expect(url.origin).toBe('https://api.workos.com');
    expect(url.pathname).toBe('/user_management/authorize');
    expect(url.searchParams.get('client_id')).toBe('client_123');
    expect(url.searchParams.get('redirect_uri')).toBe(
      'http://localhost:8080/api/auth/callback',
    );
    expect(url.searchParams.get('login_hint')).toBe(
      'ops.lead@northgatestaffing.com',
    );
    expect(url.searchParams.get('state')).toBe('csrf-state-xyz');
    expect(url.searchParams.get('provider')).toBe('authkit');
    expect(url.searchParams.get('response_type')).toBe('code');
  });

  it('scopes Next.js middleware strictly to /ops and /api/ops without touching /', async () => {
    expect(middlewareConfig.matcher).toEqual(['/ops/:path*', '/api/ops/:path*']);
    expect(middlewareConfig.matcher).not.toContain('/');

    // Unauthenticated /ops redirects to /ops/sign-in with next param
    const unauthOps = middleware(new NextRequest('http://localhost:3000/ops/roster'));
    expect(unauthOps.status).toBe(307);
    expect(unauthOps.headers.get('location')).toBe(
      'http://localhost:3000/ops/sign-in?next=%2Fops%2Froster',
    );

    // Unauthenticated /api/ops/* returns 401 RFC 9457 Problem Detail
    const unauthApi = middleware(
      new NextRequest('http://localhost:3000/api/ops/shifts'),
    );
    expect(unauthApi.status).toBe(401);
    expect(unauthApi.headers.get('content-type')).toContain(
      'application/problem+json',
    );

    // Public auth entrypoints inside /ops and /api/ops/auth pass through
    const signInPage = middleware(
      new NextRequest('http://localhost:3000/ops/sign-in'),
    );
    expect(signInPage.status).toBe(200);

    const authStart = middleware(
      new NextRequest('http://localhost:3000/api/ops/auth/authorize'),
    );
    expect(authStart.status).toBe(200);

    // Authenticated request with session cookie passes through
    const authedReq = new NextRequest('http://localhost:3000/ops', {
      headers: {
        cookie: `${OPS_SESSION_COOKIE}=sealed-cookie-value`,
      },
    });
    const authedRes = middleware(authedReq);
    expect(authedRes.status).toBe(200);
  });
});
