import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { validatePrBody } from './check-pr-template.mjs';

test('accepts a PR body with non-empty Summary, Evidence, and Merge Danger sections', () => {
  const body = `## Summary

Adds repository guardrails for PR compliance and weekly dependency updates.

## Evidence

- **Before:** PRs could merge without required sections.
- **After:** \`node --test\` passes all compliance checks.

## Merge Danger

**Door:** two-way

**Blast Radius:** isolated
`;

  const result = validatePrBody(body);
  assert.equal(result.valid, true);
  assert.deepEqual(result.errors, []);
});

test('accepts required sections whose content begins with sub-headings', () => {
  const body = `## Summary

### Context
Adds repo guardrails.

## Evidence

### Before
No compliance workflow existed.

### After
All unit tests pass.

## Merge Danger

### Assessment
**Door:** two-way
**Blast Radius:** isolated
`;

  const result = validatePrBody(body);
  assert.equal(result.valid, true);
  assert.deepEqual(result.errors, []);
});

test('rejects a PR body missing required sections', () => {
  const body = `## Summary

Only summary provided.
`;

  const result = validatePrBody(body);
  assert.equal(result.valid, false);
  assert.match(result.errors.join('\n'), /Evidence/);
  assert.match(result.errors.join('\n'), /Merge Danger/);
});

test('rejects the unmodified PR template with only HTML comments and empty boilerplate labels', () => {
  const templatePath = resolve(process.cwd(), '.github/pull_request_template.md');
  const template = readFileSync(templatePath, 'utf8');

  const result = validatePrBody(template);
  assert.equal(result.valid, false);
  assert.match(result.errors.join('\n'), /Summary/);
  assert.match(result.errors.join('\n'), /Evidence/);
  assert.match(result.errors.join('\n'), /Merge Danger/);
});

test('CLI exits 0 for valid PR_BODY and 1 with errors on stderr for invalid PR_BODY', () => {
  const scriptPath = resolve(process.cwd(), '.github/scripts/check-pr-template.mjs');

  const ok = spawnSync(process.execPath, [scriptPath], {
    env: {
      ...process.env,
      PR_BODY:
        '## Summary\nDone.\n\n## Evidence\nTests pass.\n\n## Merge Danger\n**Door:** two-way\n',
    },
    encoding: 'utf8',
  });
  assert.equal(ok.status, 0);
  assert.match(ok.stdout, /PR template check passed/i);

  const fail = spawnSync(process.execPath, [scriptPath], {
    env: {
      ...process.env,
      PR_BODY: '## Summary\nOnly summary.\n',
    },
    encoding: 'utf8',
  });
  assert.equal(fail.status, 1);
  assert.match(fail.stderr, /Evidence/);
  assert.match(fail.stderr, /Merge Danger/);
});
