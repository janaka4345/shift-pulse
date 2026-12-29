#!/usr/bin/env node
/**
 * Single root contract-generation command for ShiftPulse.
 *
 * 1. Exports canonical OpenAPI schema from FastAPI -> contracts/openapi.json
 * 2. Regenerates TypeScript types (openapi-typescript) -> contracts/generated/typescript/api.d.ts
 * 3. Regenerates Kotlin kotlinx.serialization DTO models only -> contracts/generated/kotlin/
 * 4. Regenerates Swift Codable DTO models only -> contracts/generated/swift/
 * 5. Normalizes line endings to LF for deterministic Windows/Linux CI drift checks.
 */

import { execFileSync } from 'node:child_process';
import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const ROOT = resolve(__filename, '..', '..');
const CONTRACTS_DIR = resolve(ROOT, 'contracts');
const GENERATED_DIR = resolve(CONTRACTS_DIR, 'generated');
const OPENAPI_PATH = resolve(CONTRACTS_DIR, 'openapi.json');

const OPENAPI_GENERATOR_IMAGE =
  'openapitools/openapi-generator-cli:v7.12.0@sha256:338dc617d26fb4a515891dee8a5c345ad302e191c6010c6a1f77ed6f6ff7476a';

function dockerUserArgs() {
  if (typeof process.getuid === 'function' && typeof process.getgid === 'function') {
    return ['--user', `${process.getuid()}:${process.getgid()}`];
  }
  return [];
}

function run(cmd, args, options = {}) {
  execFileSync(cmd, args, {
    cwd: ROOT,
    stdio: 'inherit',
    ...options,
  });
}

function normalizeLfRecursive(dir) {
  if (!existsSync(dir)) return;
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const stat = statSync(full);
    if (stat.isDirectory()) {
      normalizeLfRecursive(full);
    } else if (/\.(json|ts|kt|swift)$/i.test(entry)) {
      const content = readFileSync(full, 'utf8').replace(/\r\n/g, '\n');
      writeFileSync(full, content, 'utf8');
    }
  }
}

function removeGeneratorMetadata(dir) {
  for (const meta of ['.openapi-generator', '.openapi-generator-ignore']) {
    const target = join(dir, meta);
    if (existsSync(target)) {
      rmSync(target, { recursive: true, force: true });
    }
  }
}

// 1. Export OpenAPI schema from FastAPI
console.log('==> Exporting OpenAPI schema from FastAPI...');
run('uv', [
  '--directory',
  'apps/api',
  'run',
  'python',
  '-m',
  'shiftpulse_api.export_openapi',
  OPENAPI_PATH,
], {
  env: {
    ...process.env,
    APP_ENV: 'local',
    AUTH_MODE: 'test_jwks',
    LANGFUSE_ENABLED: 'false',
  },
});

// Clean generated output directory before regenerating
rmSync(GENERATED_DIR, { recursive: true, force: true });
mkdirSync(resolve(GENERATED_DIR, 'typescript'), { recursive: true });
mkdirSync(resolve(GENERATED_DIR, 'kotlin'), { recursive: true });
mkdirSync(resolve(GENERATED_DIR, 'swift'), { recursive: true });

// 2. Generate TypeScript types via openapi-typescript
console.log('==> Generating TypeScript types (openapi-typescript)...');
const openapiTsCli = resolve(
  CONTRACTS_DIR,
  'node_modules',
  'openapi-typescript',
  'bin',
  'cli.js',
);
run(process.execPath, [
  openapiTsCli,
  OPENAPI_PATH,
  '-o',
  resolve(GENERATED_DIR, 'typescript', 'api.d.ts'),
]);

// 3. Generate Kotlin (kotlinx.serialization) DTO models ONLY via openapi-generator-cli
console.log('==> Generating Kotlin kotlinx.serialization DTO models...');
run('docker', [
  'run',
  '--rm',
  ...dockerUserArgs(),
  '-v',
  `${CONTRACTS_DIR}:/local`,
  OPENAPI_GENERATOR_IMAGE,
  'generate',
  '-i',
  '/local/openapi.json',
  '-g',
  'kotlin',
  '-o',
  '/local/generated/kotlin',
  '--global-property',
  'models,modelDocs=false,modelTests=false',
  '--additional-properties',
  'serializationLibrary=kotlinx_serialization,packageName=io.shiftpulse.contracts,dateLibrary=string,enumPropertyNaming=UPPERCASE',
]);
removeGeneratorMetadata(resolve(GENERATED_DIR, 'kotlin'));

// 4. Generate Swift (Codable) DTO models ONLY via openapi-generator-cli
console.log('==> Generating Swift Codable DTO models...');
run('docker', [
  'run',
  '--rm',
  ...dockerUserArgs(),
  '-v',
  `${CONTRACTS_DIR}:/local`,
  OPENAPI_GENERATOR_IMAGE,
  'generate',
  '-i',
  '/local/openapi.json',
  '-g',
  'swift5',
  '-o',
  '/local/generated/swift',
  '--global-property',
  'models,modelDocs=false,modelTests=false',
  '--additional-properties',
  'projectName=ShiftPulseContracts,responseAs=AsyncAwait,useBacktickEscaping=true',
]);
removeGeneratorMetadata(resolve(GENERATED_DIR, 'swift'));

// 5. Normalize line endings for cross-platform determinism (Windows 11 <-> Linux CI)
normalizeLfRecursive(CONTRACTS_DIR);

console.log('==> OpenAPI contracts regenerated successfully.');
