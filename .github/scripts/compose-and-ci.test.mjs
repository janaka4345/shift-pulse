import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const root = process.cwd();

test('three-file Docker Compose split pins digests in base, uses plain tags in override, and uses SERVICE_IMAGE in published', () => {
  const basePath = resolve(root, 'compose.yaml');
  const overridePath = resolve(root, 'compose.override.yaml');
  const publishedPath = resolve(root, 'compose.published.yaml');

  assert.equal(existsSync(basePath), true, 'Missing compose.yaml');
  assert.equal(existsSync(overridePath), true, 'Missing compose.override.yaml');
  assert.equal(existsSync(publishedPath), true, 'Missing compose.published.yaml');

  const base = readFileSync(basePath, 'utf8');
  const override = readFileSync(overridePath, 'utf8');
  const published = readFileSync(publishedPath, 'utf8');

  // Every third-party image in compose.yaml must be pinned to a 64-hex @sha256 digest
  const imageLines = base.match(/^\s+image:\s+.+$/gm) ?? [];
  assert.ok(imageLines.length >= 8, `Expected >= 8 third-party images in compose.yaml, found ${imageLines.length}`);
  for (const line of imageLines) {
    assert.match(line, /@sha256:[0-9a-f]{64}/, `Unpinned image in compose.yaml: ${line}`);
  }

  // Zero local ClickHouse or self-hosted Langfuse containers
  for (const file of [base, override, published]) {
    assert.doesNotMatch(file, /\bclickhouse\b/i, 'Local ClickHouse container is prohibited');
    assert.doesNotMatch(file, /\blangfuse-web\b|\blangfuse-worker\b|langfuse\/langfuse/i, 'Self-hosted Langfuse container is prohibited');
  }

  // Override file uses plain tags (no @sha256) so Docker Desktop reuses pre-downloaded images
  const overrideImageLines = override.match(/^\s+image:\s+.+$/gm) ?? [];
  assert.ok(overrideImageLines.length >= 8, `Expected >= 8 image overrides in compose.override.yaml`);
  for (const line of overrideImageLines) {
    assert.doesNotMatch(line, /@sha256:/, `compose.override.yaml should use plain local tags: ${line}`);
  }

  // Published override uses required ${..._IMAGE:?...} syntax for --no-build digest deploys
  assert.match(published, /\$\{BACKEND_IMAGE:\?/);
  assert.match(published, /\$\{FRONTEND_IMAGE:\?/);

  // Required profiles and core services
  for (const service of ['edge:', 'web:', 'api:', 'celery-worker:', 'celery-beat:', 'postgres:', 'redis:']) {
    assert.ok(base.includes(service), `Missing core service ${service} in compose.yaml`);
  }
  assert.match(base, /noeviction/, 'Redis must use --maxmemory-policy noeviction');
  for (const profile of ['workflows', 'storage', 'devtools']) {
    assert.ok(base.includes(`- ${profile}`), `Missing Compose profile ${profile}`);
  }

  // Hardening invariants present on all ShiftPulse services in compose.yaml
  assert.match(base, /read_only:\s*true/);
  assert.match(base, /cap_drop:\s*\[\s*ALL\s*\]|-\s*ALL/);
  assert.match(base, /no-new-privileges:true/);
  for (const svc of ['edge', 'web', 'api', 'celery-worker', 'celery-beat']) {
    assert.match(base, new RegExp(`^  ${svc}:\\n\\s+<<:\\s*\\*hardened`, 'm'), `Service ${svc} must apply *hardened`);
  }
});

test('Caddyfile routes /api/* to api, /* to web, and keeps /healthz and /readyz internal', () => {
  const caddyPath = resolve(root, 'infrastructure/caddy/Caddyfile');
  assert.equal(existsSync(caddyPath), true, 'Missing infrastructure/caddy/Caddyfile');
  const caddy = readFileSync(caddyPath, 'utf8');

  assert.match(caddy, /handle\s+\/healthz\s*\{[\s\S]*?respond\s+"Not Found"\s+404/);
  assert.match(caddy, /handle\s+\/readyz\s*\{[\s\S]*?respond\s+"Not Found"\s+404/);
  assert.match(caddy, /handle\s+\/api\/\*\s*\{[\s\S]*?reverse_proxy\s+api:8000/);
  assert.match(caddy, /reverse_proxy\s+web:3000/);
});

test('GitHub Actions workflows are SHA-pinned, hardened, avoid run interpolation, and include mobile-gate', () => {
  const workflowsDir = resolve(root, '.github/workflows');
  const files = readdirSync(workflowsDir).filter((f) => f.endsWith('.yml') || f.endsWith('.yaml'));
  assert.ok(files.includes('ci.yml'), 'Missing .github/workflows/ci.yml');

  for (const file of files) {
    const content = readFileSync(resolve(workflowsDir, file), 'utf8').replace(/\r\n/g, '\n');

    // Every uses: line must be pinned to a 40-char commit SHA
    const usesLines = content.match(/^\s*-?\s*uses:\s+.+$/gm) ?? [];
    for (const line of usesLines) {
      assert.match(line, /@[0-9a-f]{40}\b/, `Action not SHA-pinned in ${file}: ${line}`);
    }

    // Checkout must disable persist-credentials
    if (content.includes('actions/checkout@')) {
      assert.match(content, /persist-credentials:\s*false/, `${file} must set persist-credentials: false`);
    }

    // Never use -latest runners
    assert.doesNotMatch(content, /runs-on:\s*(ubuntu|macos)-latest/, `${file} must pin runner OS version`);

    // No ${{ ... }} inside run: scalar blocks
    const lines = content.split('\n');
    let inRunBlock = false;
    let runIndent = 0;
    for (const line of lines) {
      const runInline = line.match(/^(\s*)run:\s*(.+)$/);
      if (runInline) {
        const val = runInline[2].trim();
        if (val === '|' || val === '|-' || val === '>' || val === '>-') {
          inRunBlock = true;
          runIndent = runInline[1].length;
        } else {
          inRunBlock = false;
          assert.doesNotMatch(val, /\$\{\{/, `Unsafe expression interpolation in run: in ${file}: ${line}`);
        }
        continue;
      }
      if (inRunBlock) {
        if (line.trim() === '') continue;
        const indent = line.match(/^\s*/)[0].length;
        if (indent <= runIndent) {
          inRunBlock = false;
        } else {
          assert.doesNotMatch(line, /\$\{\{/, `Unsafe expression interpolation inside run block in ${file}: ${line}`);
        }
      }
    }
  }

  const ci = readFileSync(resolve(workflowsDir, 'ci.yml'), 'utf8');
  assert.match(ci, /ubuntu-24\.04/);
  assert.match(ci, /macos-15/);
  assert.match(ci, /mobile-gate:/);
  assert.match(ci, /needs:\s*\[changes,\s*android,\s*ios\]/);
  assert.match(ci, /timeout-minutes:/);

  // Zero static AWS credentials in workflows (GitHub OIDC only)
  for (const file of files) {
    const content = readFileSync(resolve(workflowsDir, file), 'utf8');
    assert.doesNotMatch(content, /AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY/, `Static AWS keys forbidden in ${file}`);
  }
});

test('CI main pipeline builds ECR images once, verifies digests in parallel (E2E + SLSA/SBOM/Grype), and deploys via OIDC + SSM', () => {
  const ci = readFileSync(resolve(root, '.github/workflows/ci.yml'), 'utf8').replace(/\r\n/g, '\n');

  // 1. Build-once publish job on push to main -> Amazon ECR ap-south-1 with sha-<40-char-SHA> and @sha256 digest outputs
  assert.match(ci, /^\s{2}publish:\n/m, 'Missing publish job');
  assert.match(ci, /shiftpulse\/backend/, 'Missing shiftpulse/backend ECR repository');
  assert.match(ci, /shiftpulse\/frontend/, 'Missing shiftpulse/frontend ECR repository');
  assert.match(ci, /ap-south-1/, 'Publish/deploy must target ap-south-1');
  assert.match(ci, /sha-\$\{\{\s*github\.sha\s*\}\}|sha-\$\{?GITHUB_SHA\}?/, 'Images must be tagged with sha-<40-char-SHA>');
  assert.match(ci, /backend_image:/, 'publish must export backend_image output');
  assert.match(ci, /frontend_image:/, 'publish must export frontend_image output');
  assert.match(ci, /backend_digest:/, 'publish must export backend_digest output');
  assert.match(ci, /frontend_digest:/, 'publish must export frontend_digest output');

  // 2. Post-publish e2e runs --no-build against compose.published.yaml with Playwright E2E + Lighthouse CI
  assert.match(ci, /compose\.published\.yaml[\s\S]*--no-build/, 'e2e must verify exact ECR digests with --no-build');
  assert.match(ci, /AUTH_MODE:\s*["']?test_jwks["']?/, 'e2e must run with AUTH_MODE=test_jwks');
  assert.match(ci, /LANGFUSE_ENABLED:\s*["']?false["']?/, 'e2e must disable Langfuse');
  assert.match(ci, /playwright/, 'e2e must run Playwright E2E suite');
  assert.match(ci, /lhci/, 'e2e must run Lighthouse CI against the edge stack');

  // 3. Matrix attest-and-scan runs in parallel with e2e (needs: [publish])
  assert.match(ci, /^\s{2}attest-and-scan:\n[\s\S]*?needs:\s*\[publish\]/m, 'attest-and-scan must depend only on publish to run in parallel with e2e');
  assert.match(ci, /anchore\/sbom-action@[0-9a-f]{40}/, 'Missing SPDX SBOM generation step');
  assert.match(ci, /spdx-json/, 'SBOM must be generated in SPDX JSON format');
  assert.match(ci, /actions\/attest-build-provenance@[0-9a-f]{40}/, 'Missing keyless OIDC SLSA provenance attestation');
  assert.match(ci, /actions\/attest-sbom@[0-9a-f]{40}/, 'Missing keyless OIDC SBOM attestation');
  assert.match(ci, /anchore\/scan-action@[0-9a-f]{40}/, 'Missing Grype vulnerability scan');
  assert.match(ci, /severity-cutoff:\s*critical/, 'Grype must enforce severity-cutoff: critical');
  assert.match(ci, /only-fixed:\s*["']?true["']?/, 'Grype must enforce only-fixed: true');
  assert.match(ci, /github\/codeql-action\/upload-sarif@[0-9a-f]{40}/, 'Grype SARIF must be uploaded to GitHub Code Scanning');

  // 4. deploy-dev depends on publish, e2e, and attest-and-scan, verifies provenance, and invokes SSM with exact digests
  assert.match(
    ci,
    /^\s{2}deploy-dev:\n[\s\S]*?needs:\s*\[publish,\s*e2e,\s*attest-and-scan\]/m,
    'deploy-dev must depend on publish, e2e, and attest-and-scan',
  );
  assert.match(ci, /aws-actions\/configure-aws-credentials@[0-9a-f]{40}/, 'Must authenticate via GitHub OIDC');
  assert.match(ci, /gh attestation verify/, 'deploy-dev must verify SLSA provenance before invoking SSM');
  assert.match(ci, /aws ssm send-command/, 'deploy-dev must invoke AWS SSM Run Command');

  // 5. compose.yaml exposes ALLOW_SOFTWARE_DEVICE_KEYS defaulting to false
  const base = readFileSync(resolve(root, 'compose.yaml'), 'utf8');
  assert.match(base, /ALLOW_SOFTWARE_DEVICE_KEYS:\s*\$\{ALLOW_SOFTWARE_DEVICE_KEYS:-false\}/);
});

test('AWS dev overlay, Caddyfile.aws-dev, SSM deploy script, SSM sync helper, and post-deploy smoke test are wired cleanly', () => {
  const base = readFileSync(resolve(root, 'compose.yaml'), 'utf8');
  for (const key of [
    'WORKOS_CLIENT_ID',
    'WORKOS_JWKS_URL',
    'WORKOS_ISSUER',
    'WORKOS_AUDIENCE',
    'LANGFUSE_PROJECT_NAME',
  ]) {
    assert.match(base, new RegExp(`${key}:`), `compose.yaml x-backend-env must pass ${key}`);
  }

  const awsDevComposePath = resolve(root, 'compose.aws-dev.yaml');
  assert.equal(existsSync(awsDevComposePath), true, 'Missing compose.aws-dev.yaml');
  const awsDevCompose = readFileSync(awsDevComposePath, 'utf8');
  assert.match(awsDevCompose, /80:8080/);
  assert.match(awsDevCompose, /443:8443/);
  assert.match(awsDevCompose, /Caddyfile\.aws-dev:\/etc\/caddy\/Caddyfile:ro/);
  assert.match(awsDevCompose, /caddy_data:/);
  assert.match(awsDevCompose, /caddy_config:/);

  const caddyDevPath = resolve(root, 'infrastructure/caddy/Caddyfile.aws-dev');
  assert.equal(existsSync(caddyDevPath), true, 'Missing infrastructure/caddy/Caddyfile.aws-dev');
  const caddyDev = readFileSync(caddyDevPath, 'utf8');
  assert.doesNotMatch(caddyDev, /auto_https\s+off/, 'Caddyfile.aws-dev must enable automatic HTTPS');
  assert.match(caddyDev, /handle\s+\/healthz\s*\{[\s\S]*?respond\s+"Not Found"\s+404/);
  assert.match(caddyDev, /handle\s+\/readyz\s*\{[\s\S]*?respond\s+"Not Found"\s+404/);
  assert.match(caddyDev, /handle\s+\/api\/ops\/\*\s*\{[\s\S]*?reverse_proxy\s+web:3000/);
  assert.match(caddyDev, /handle\s+\/api\/auth\/\*\s*\{[\s\S]*?reverse_proxy\s+web:3000/);
  assert.match(caddyDev, /handle\s+\/api\/\*\s*\{[\s\S]*?reverse_proxy\s+api:8000/);
  assert.match(caddyDev, /reverse_proxy\s+web:3000/);

  const deployScriptPath = resolve(root, 'scripts/deploy-aws-dev.sh');
  assert.equal(existsSync(deployScriptPath), true, 'Missing scripts/deploy-aws-dev.sh');
  const deployScript = readFileSync(deployScriptPath, 'utf8');
  assert.match(deployScript, /ssm get-parameters-by-path/);
  assert.match(deployScript, /\/shiftpulse\/dev\//);
  assert.match(deployScript, /chmod\s+0?600/);
  assert.match(deployScript, /compose\.aws-dev\.yaml/);
  assert.match(deployScript, /--no-build/);
  assert.match(deployScript, /alembic upgrade head/);

  assert.equal(existsSync(resolve(root, 'scripts/sync-ssm-dev.ps1')), true, 'Missing scripts/sync-ssm-dev.ps1');
  assert.equal(
    existsSync(resolve(root, 'infrastructure/aws-dev/.env.example')),
    true,
    'Missing infrastructure/aws-dev/.env.example',
  );

  const ci = readFileSync(resolve(root, '.github/workflows/ci.yml'), 'utf8');
  assert.match(ci, /deploy-aws-dev\.sh/, 'deploy-dev must invoke scripts/deploy-aws-dev.sh');
  assert.match(
    ci,
    /https:\/\/shift-pulse-dev\.orynlabs\.site/,
    'deploy-dev must run post-deploy smoke test against https://shift-pulse-dev.orynlabs.site',
  );
  assert.match(ci, /landing-seo\.spec\.ts/, 'deploy-dev must run Playwright landing-seo smoke test');

  const docPath = resolve(root, 'docs/infra/aws-dev-bootstrap.md');
  assert.equal(existsSync(docPath), true, 'Missing docs/infra/aws-dev-bootstrap.md');
  const doc = readFileSync(docPath, 'utf8');
  const docLower = doc.toLowerCase();
  for (const token of [
    '090218608239',
    'ap-south-1',
    'shiftpulse/backend',
    'shiftpulse/frontend',
    'shift-pulse-dev.orynlabs.site',
    '/shiftpulse/dev/',
    'AWS-StartPortForwardingSession',
    'n8n',
    'flower',
    'pgadmin',
  ]) {
    assert.ok(docLower.includes(token.toLowerCase()), `docs/infra/aws-dev-bootstrap.md must document ${token}`);
  }
});
