import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = process.cwd();

test('monorepo workspaces exist for all ShiftPulse surfaces and .env.example documents required runtime vars', () => {
  const requiredDirs = [
    'apps/api',
    'apps/web',
    'apps/android',
    'apps/ios',
    'contracts',
    'workflows',
    'infrastructure',
    'tests/e2e',
  ];

  for (const dir of requiredDirs) {
    assert.equal(existsSync(resolve(root, dir)), true, `Missing workspace directory: ${dir}`);
  }

  const envExamplePath = resolve(root, '.env.example');
  assert.equal(existsSync(envExamplePath), true, 'Missing .env.example at repo root');

  const envExample = readFileSync(envExamplePath, 'utf8');
  const requiredVars = [
    'APP_ENV=',
    'AUTH_MODE=',
    'POSTGRES_USER=',
    'POSTGRES_PASSWORD=',
    'POSTGRES_DB=',
    'DATABASE_URL=',
    'DATABASE_SYNC_URL=',
    'REDIS_URL=',
    'LANGFUSE_ENABLED=',
    'LANGFUSE_BASE_URL=',
    'LANGFUSE_PUBLIC_KEY=',
    'LANGFUSE_SECRET_KEY=',
    'WORKOS_API_KEY=',
    'WORKOS_CLIENT_ID=',
    'S3_ENDPOINT_URL=',
    'S3_BUCKET=',
    'N8N_ENCRYPTION_KEY=',
  ];

  for (const key of requiredVars) {
    assert.ok(envExample.includes(key), `Expected ${key} in .env.example`);
  }

  // Ensure no real secrets look committed in .env.example
  assert.doesNotMatch(envExample, /sk_live_|sk_test_[A-Za-z0-9]{16,}|pk_live_|sk-lf-[A-Za-z0-9]{16,}|pk-lf-[A-Za-z0-9]{16,}/);
});
