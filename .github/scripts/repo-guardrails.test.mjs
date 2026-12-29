import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

function isGitIgnored(relPath) {
  const result = spawnSync('git', ['check-ignore', '--no-index', relPath], {
    encoding: 'utf8',
  });
  return result.status === 0;
}

test('.gitignore ignores local scratch, reference docs, and .env files while allowing .env.example', () => {
  const mustIgnore = [
    '.scratch/phase-1-foundation/spec.md',
    'refernce-only-docs/notes.md',
    '.agents/skills/example/SKILL.md',
    '.env',
    '.env.local',
    'apps/api/.env',
    'apps/web/.env.production',
  ];

  for (const path of mustIgnore) {
    assert.equal(isGitIgnored(path), true, `Expected ${path} to be git-ignored`);
  }

  const mustAllow = [
    '.env.example',
    'apps/api/.env.example',
    'apps/web/.env.example',
  ];

  for (const path of mustAllow) {
    assert.equal(isGitIgnored(path), false, `Expected ${path} NOT to be git-ignored`);
  }
});

test('.github/dependabot.yml configures weekly updates for all required ecosystems and constraints', () => {
  const dependabotPath = resolve(process.cwd(), '.github/dependabot.yml');
  const raw = readFileSync(dependabotPath, 'utf8').replace(/\r\n/g, '\n');

  assert.match(raw, /^version:\s*2\s*$/m);

  const blocks = raw
    .split(/\n(?=[ ]*-[ ]*package-ecosystem:)/)
    .slice(1);

  assert.ok(blocks.length >= 7, `Expected at least 7 update entries, found ${blocks.length}`);

  const byEcosystem = new Map();
  for (const block of blocks) {
    const ecoMatch = block.match(/package-ecosystem:\s*["']?([a-z-]+)["']?/);
    assert.ok(ecoMatch, `Could not parse package-ecosystem in block:\n${block}`);
    const eco = ecoMatch[1];
    assert.match(block, /interval:\s*["']?weekly["']?/, `Expected weekly schedule for ${eco}`);
    byEcosystem.set(eco, [...(byEcosystem.get(eco) ?? []), block]);
  }

  // GitHub Actions (grouped)
  const gha = byEcosystem.get('github-actions')?.join('\n') ?? '';
  assert.ok(gha, 'Missing github-actions ecosystem');
  assert.match(gha, /groups:/, 'Expected github-actions updates to be grouped');

  // Docker (ungrouped, ignoring Python/Node major upgrades)
  const docker = byEcosystem.get('docker')?.join('\n') ?? '';
  assert.ok(docker, 'Missing docker ecosystem');
  assert.doesNotMatch(docker, /groups:/, 'Expected docker updates to be ungrouped');
  assert.match(docker, /dependency-name:\s*["']?python\*?["']?/);
  assert.match(docker, /dependency-name:\s*["']?node\*?["']?/);
  assert.match(docker, /version-update:semver-major/);

  // Docker Compose (ignoring PostgreSQL major upgrades)
  const compose = byEcosystem.get('docker-compose')?.join('\n') ?? '';
  assert.ok(compose, 'Missing docker-compose ecosystem');
  assert.match(compose, /dependency-name:\s*["']?(?:postgres|pgvector\/pgvector)["']?/);
  assert.match(compose, /version-update:semver-major/);

  // uv
  const uv = byEcosystem.get('uv')?.join('\n') ?? '';
  assert.ok(uv, 'Missing uv ecosystem');
  assert.match(uv, /directory:\s*["']?\/apps\/api["']?/);

  // npm (7-day cooldown)
  const npm = byEcosystem.get('npm')?.join('\n') ?? '';
  assert.ok(npm, 'Missing npm ecosystem');
  assert.match(npm, /directory:\s*["']?\/apps\/web["']?/);
  assert.match(npm, /cooldown:/);
  assert.match(npm, /default-days:\s*7\b/);

  // Gradle
  const gradle = byEcosystem.get('gradle')?.join('\n') ?? '';
  assert.ok(gradle, 'Missing gradle ecosystem');
  assert.match(gradle, /directory:\s*["']?\/apps\/android["']?/);

  // Swift
  const swift = byEcosystem.get('swift')?.join('\n') ?? '';
  assert.ok(swift, 'Missing swift ecosystem');
  assert.match(swift, /directory:\s*["']?\/apps\/ios["']?/);
});
