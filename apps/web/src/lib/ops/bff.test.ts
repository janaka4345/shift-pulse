import { describe, expect, it } from 'vitest';

import {
  buildUpstreamApiUrl,
  isAllowedOpsProxyPath,
  problemResponse,
} from '@/lib/ops/bff';

describe('Ops BFF proxy path allowlist & helpers', () => {
  it('allows canonical v1 operational endpoints and rejects traversal or unknown routes', () => {
    expect(isAllowedOpsProxyPath(['auth', 'me'])).toBe(true);
    expect(isAllowedOpsProxyPath(['client-tenants'])).toBe(true);
    expect(isAllowedOpsProxyPath(['client-tenants', '123', 'deactivate'])).toBe(true);
    expect(isAllowedOpsProxyPath(['work-sites'])).toBe(true);
    expect(isAllowedOpsProxyPath(['work-sites', 'ws-1'])).toBe(true);
    expect(isAllowedOpsProxyPath(['shifts'])).toBe(true);
    expect(isAllowedOpsProxyPath(['shifts', 's-1', 'publish'])).toBe(true);
    expect(isAllowedOpsProxyPath(['shifts', 's-1', 'assign'])).toBe(true);
    expect(isAllowedOpsProxyPath(['shifts', 's-1', 'approve'])).toBe(true);
    expect(isAllowedOpsProxyPath(['attendance', 'events'])).toBe(true);
    expect(isAllowedOpsProxyPath(['exceptions', 's-1', 'resolve'])).toBe(true);
    expect(isAllowedOpsProxyPath(['timesheets'])).toBe(true);
    expect(isAllowedOpsProxyPath(['scope-grants'])).toBe(true);
    expect(isAllowedOpsProxyPath(['audit-logs'])).toBe(true);

    // Reject path traversal & non-allowlisted paths
    expect(isAllowedOpsProxyPath([])).toBe(false);
    expect(isAllowedOpsProxyPath(['..', 'healthz'])).toBe(false);
    expect(isAllowedOpsProxyPath(['shifts', '..', 'admin'])).toBe(false);
    expect(isAllowedOpsProxyPath(['internal', 'secrets'])).toBe(false);
    expect(isAllowedOpsProxyPath(['devices'])).toBe(false);
  });

  it('builds upstream FastAPI URLs preserving query parameters', () => {
    const url = buildUpstreamApiUrl(
      'http://api:8000',
      ['shifts'],
      '?status_filter=EXCEPTION_REVIEW&work_site_id=abc',
    );
    expect(url).toBe(
      'http://api:8000/api/v1/shifts?status_filter=EXCEPTION_REVIEW&work_site_id=abc',
    );
  });

  it('produces RFC 9457 application/problem+json error responses', async () => {
    const res = problemResponse(403, 'Access restricted', 'You do not have access to this Work Site.');
    expect(res.status).toBe(403);
    expect(res.headers.get('content-type')).toContain('application/problem+json');
    const body = await res.json();
    expect(body).toMatchObject({
      status: 403,
      title: 'Access restricted',
      detail: 'You do not have access to this Work Site.',
    });
  });
});
