import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = process.cwd();

function listFilesRecursive(dir) {
  const results = [];
  if (!existsSync(dir)) return results;
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      results.push(...listFilesRecursive(full));
    } else {
      results.push(full);
    }
  }
  return results;
}

test('OpenAPI contracts and generated TS, Kotlin (kotlinx.serialization), and Swift (Codable) DTO models exist without mobile HTTP clients', () => {
  const openapiPath = resolve(root, 'contracts/openapi.json');
  assert.equal(existsSync(openapiPath), true, 'Missing contracts/openapi.json');
  const openapi = JSON.parse(readFileSync(openapiPath, 'utf8'));
  assert.ok(openapi.paths['/api/v1/auth/me'], 'Expected /api/v1/auth/me in OpenAPI schema');
  assert.ok(openapi.paths['/api/v1/audit-logs'], 'Expected /api/v1/audit-logs in OpenAPI schema');

  const tsPath = resolve(root, 'contracts/generated/typescript/api.d.ts');
  assert.equal(existsSync(tsPath), true, 'Missing generated TypeScript types');
  const ts = readFileSync(tsPath, 'utf8');
  assert.match(ts, /CurrentPrincipalResponse/);
  assert.match(ts, /"org_admin"\s*\|\s*"ops_dispatcher"/);

  const kotlinFiles = listFilesRecursive(resolve(root, 'contracts/generated/kotlin'));
  const ktModels = kotlinFiles.filter((f) => f.endsWith('.kt'));
  assert.ok(ktModels.length >= 3, `Expected Kotlin DTO models, found ${ktModels.length}`);
  assert.equal(
    ktModels.some((f) => /[\\/]apis[\\/]/.test(f)),
    false,
    'Kotlin generator must emit DTO models only, not HTTP API clients',
  );
  const kotlinAll = ktModels.map((f) => readFileSync(f, 'utf8')).join('\n');
  assert.match(kotlinAll, /@Serializable/, 'Kotlin DTOs must use kotlinx.serialization');
  assert.match(kotlinAll, /CurrentPrincipalResponse/);

  const swiftFiles = listFilesRecursive(resolve(root, 'contracts/generated/swift'));
  const swModels = swiftFiles.filter((f) => f.endsWith('.swift'));
  assert.ok(swModels.length >= 3, `Expected Swift DTO models, found ${swModels.length}`);
  assert.equal(
    swModels.some((f) => /[\\/]APIs[\\/]/.test(f)),
    false,
    'Swift generator must emit DTO models only, not HTTP API clients',
  );
  const swiftAll = swModels.map((f) => readFileSync(f, 'utf8')).join('\n');
  assert.match(swiftAll, /Codable/, 'Swift DTOs must conform to Codable');
  assert.match(swiftAll, /CurrentPrincipalResponse/);
});

test('CI workflow enforces import-linter, real-Postgres RLS tests, and Linux contracts-drift job', () => {
  const ci = readFileSync(resolve(root, '.github/workflows/ci.yml'), 'utf8');
  assert.match(ci, /lint-imports/);
  assert.match(ci, /pgvector\/pgvector:pg18@sha256:/);
  assert.match(ci, /TEST_POSTGRES_ADMIN_URL:/);
  assert.match(ci, /contracts-drift:/);
  assert.match(ci, /node scripts\/generate-contracts\.mjs/);
  assert.match(ci, /git diff --exit-code -- contracts\//);
});
