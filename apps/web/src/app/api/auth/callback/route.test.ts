import { afterEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

import { GET } from '@/app/api/auth/callback/route';
import { resolvePublicOrigin } from '@/lib/ops/origin';
import { OPS_AUTH_STATE_COOKIE, OPS_SESSION_COOKIE } from '@/lib/ops/session';

describe('Auth callback public-origin redirects behind reverse proxy', () => {
  const originalEnv = { ...process.env };

  afterEach(() => {
    process.env = { ...originalEnv };
    vi.restoreAllMocks();
  });

  it('prefers SITE_URL over container 0.0.0.0:3000 bind address and forwarded headers', () => {
    const req = new NextRequest('https://0.0.0.0:3000/api/auth/callback', {
      headers: {
        'x-forwarded-proto': 'https',
        'x-forwarded-host': 'evil.example.com',
      },
    });

    expect(
      resolvePublicOrigin(req, {
        SITE_URL: 'https://shift-pulse-dev.orynlabs.site',
      }),
    ).toBe('https://shift-pulse-dev.orynlabs.site');
  });

  it('falls back to x-forwarded-proto + x-forwarded-host when SITE_URL is unset', () => {
    const req = new NextRequest('https://0.0.0.0:3000/api/auth/callback', {
      headers: {
        'x-forwarded-proto': 'https',
        'x-forwarded-host': 'shift-pulse-dev.orynlabs.site',
      },
    });

    expect(resolvePublicOrigin(req, {})).toBe(
      'https://shift-pulse-dev.orynlabs.site',
    );
  });

  it('redirects to SITE_URL/ops after WorkOS callback instead of 0.0.0.0:3000', async () => {
    process.env.SITE_URL = 'https://shift-pulse-dev.orynlabs.site';
    process.env.WORKOS_API_KEY = 'sk_test_123';
    process.env.WORKOS_CLIENT_ID = 'client_test_123';
    process.env.WORKOS_COOKIE_PASSWORD = '0123456789abcdef0123456789abcdef';
    process.env.APP_ENV = 'dev';

    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: 'eyJhbGciOiJSUzI1NiJ9.payload.sig',
          refresh_token: 'refresh_123',
          user: { email: 'ops@orynlabs.site' },
        }),
        { status: 200, headers: { 'content-type': 'application/json' } },
      ),
    );

    const state = Buffer.from(
      JSON.stringify({ nonce: 'abc', next: '/ops' }),
      'utf8',
    ).toString('base64url');

    const req = new NextRequest(
      `https://0.0.0.0:3000/api/auth/callback?code=workos_code_123&state=${state}`,
      {
        headers: {
          cookie: `${OPS_AUTH_STATE_COOKIE}=${state}`,
        },
      },
    );

    const res = await GET(req);
    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe(
      'https://shift-pulse-dev.orynlabs.site/ops',
    );
    expect(res.cookies.get(OPS_SESSION_COOKIE)?.value).toBeTruthy();
  });

  it('redirects callback errors to SITE_URL/ops/sign-in instead of 0.0.0.0:3000', async () => {
    process.env.SITE_URL = 'https://shift-pulse-dev.orynlabs.site';

    const req = new NextRequest('https://0.0.0.0:3000/api/auth/callback');
    const res = await GET(req);
    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe(
      'https://shift-pulse-dev.orynlabs.site/ops/sign-in?error=session_expired',
    );
  });
});
