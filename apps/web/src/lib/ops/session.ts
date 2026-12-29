import crypto from 'node:crypto';

export const OPS_SESSION_COOKIE = 'sp_ops_session';
export const OPS_AUTH_STATE_COOKIE = 'sp_ops_auth_state';
export const SESSION_TTL_MS = 8 * 60 * 60 * 1000;

export interface OpsSessionPayload {
  accessToken: string;
  refreshToken?: string | null;
  email?: string | null;
  expiresAt: number;
}

const LOCAL_FALLBACK_SECRET = 'shiftpulse-local-dev-cookie-secret-32b';

function deriveKey(secret: string): Buffer {
  return crypto.createHash('sha256').update(secret, 'utf8').digest();
}

export function getCookieSecret(
  env: Record<string, string | undefined> = process.env,
): string {
  const configured = env.WORKOS_COOKIE_PASSWORD?.trim();
  if (configured && configured.length >= 32) {
    return configured;
  }
  const appEnv = (env.APP_ENV ?? 'local').trim().toLowerCase();
  if (appEnv === 'dev' || appEnv === 'prod') {
    throw new Error(
      'WORKOS_COOKIE_PASSWORD must be configured (>= 32 chars) in dev and prod.',
    );
  }
  return LOCAL_FALLBACK_SECRET;
}

export function isTestJwksAuthAllowed(
  env: Record<string, string | undefined> = process.env,
): boolean {
  const authMode = (env.AUTH_MODE ?? 'test_jwks').trim().toLowerCase();
  const appEnv = (env.APP_ENV ?? 'local').trim().toLowerCase();
  if (appEnv === 'dev' || appEnv === 'prod') {
    return false;
  }
  return authMode === 'test_jwks';
}

export function getApiInternalUrl(
  env: Record<string, string | undefined> = process.env,
): string {
  return (env.API_INTERNAL_URL ?? 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

export function sealSession(
  payload: OpsSessionPayload,
  secret: string = getCookieSecret(),
): string {
  const key = deriveKey(secret);
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv('aes-256-gcm', key, iv);
  const plaintext = Buffer.from(JSON.stringify(payload), 'utf8');
  const encrypted = Buffer.concat([cipher.update(plaintext), cipher.final()]);
  const authTag = cipher.getAuthTag();
  return [
    iv.toString('base64url'),
    authTag.toString('base64url'),
    encrypted.toString('base64url'),
  ].join('.');
}

export function unsealSession(
  token: string | undefined | null,
  secret: string = getCookieSecret(),
): OpsSessionPayload | null {
  if (!token) return null;
  const parts = token.split('.');
  if (parts.length !== 3) return null;

  try {
    const [ivB64, tagB64, dataB64] = parts;
    const iv = Buffer.from(ivB64, 'base64url');
    const authTag = Buffer.from(tagB64, 'base64url');
    const encrypted = Buffer.from(dataB64, 'base64url');

    if (iv.length !== 12 || authTag.length !== 16) {
      return null;
    }

    const key = deriveKey(secret);
    const decipher = crypto.createDecipheriv('aes-256-gcm', key, iv);
    decipher.setAuthTag(authTag);
    const decrypted = Buffer.concat([
      decipher.update(encrypted),
      decipher.final(),
    ]).toString('utf8');

    const parsed = JSON.parse(decrypted) as Partial<OpsSessionPayload>;
    if (
      typeof parsed.accessToken !== 'string' ||
      !parsed.accessToken ||
      typeof parsed.expiresAt !== 'number' ||
      parsed.expiresAt <= Date.now()
    ) {
      return null;
    }

    return {
      accessToken: parsed.accessToken,
      refreshToken: parsed.refreshToken ?? null,
      email: parsed.email ?? null,
      expiresAt: parsed.expiresAt,
    };
  } catch {
    return null;
  }
}

export function buildWorkOsAuthorizeUrl(params: {
  clientId: string;
  redirectUri: string;
  email?: string;
  state: string;
  method?: 'sso' | 'magic';
}): string {
  const url = new URL('https://api.workos.com/user_management/authorize');
  url.searchParams.set('client_id', params.clientId);
  url.searchParams.set('redirect_uri', params.redirectUri);
  url.searchParams.set('response_type', 'code');
  url.searchParams.set('provider', params.method === 'magic' ? 'MagicAuth' : 'authkit');
  url.searchParams.set('state', params.state);
  url.searchParams.set('screen_hint', 'sign-in');
  if (params.email?.trim()) {
    url.searchParams.set('login_hint', params.email.trim());
  }
  return url.toString();
}

export function sessionCookieOptions(
  env: Record<string, string | undefined> = process.env,
) {
  const appEnv = (env.APP_ENV ?? 'local').trim().toLowerCase();
  const isSecure = appEnv === 'dev' || appEnv === 'prod';
  return {
    httpOnly: true,
    sameSite: 'lax' as const,
    secure: isSecure,
    path: '/',
    maxAge: Math.floor(SESSION_TTL_MS / 1000),
  };
}
