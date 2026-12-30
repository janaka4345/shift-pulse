import { execFileSync } from 'node:child_process';
import path from 'node:path';

export interface SeededOrgFixtures {
  orgId: string;
  adminUserId: string;
  adminEmail: string;
  adminToken: string;
  workerUserId: string;
  workerEmail: string;
  workerToken: string;
}

const REPO_ROOT = path.resolve(__dirname, '..', '..', '..');

const SEED_SCRIPT = `
import json, os, psycopg
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import Role
from shiftpulse_api.slices.identity.jwks import mint_test_token

admin_dsn = os.environ["DATABASE_ADMIN_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
org_id = generate_uuid7()
admin_id = generate_uuid7()
worker_id = generate_uuid7()
suffix = str(org_id).split("-")[0]
admin_email = f"ops.admin.{suffix}@northgatestaffing.test"
worker_email = f"field.worker.{suffix}@northgatestaffing.test"

with psycopg.connect(admin_dsn) as conn, conn.cursor() as cur:
    cur.execute(
        "INSERT INTO organizations (id, workos_org_id, name, slug) VALUES (%s, %s, %s, %s)",
        (org_id, f"org_e2e_{suffix}", f"Northgate Staffing {suffix}", f"northgate-{suffix}"),
    )
    cur.execute(
        "INSERT INTO users (id, org_id, workos_user_id, email, full_name, role) VALUES (%s, %s, %s, %s, %s, %s)",
        (admin_id, org_id, f"user_admin_{suffix}", admin_email, "Maya Lin", "org_admin"),
    )
    cur.execute(
        "INSERT INTO users (id, org_id, workos_user_id, email, full_name, role) VALUES (%s, %s, %s, %s, %s, %s)",
        (worker_id, org_id, f"user_worker_{suffix}", worker_email, "Devon Brooks", "worker"),
    )
    conn.commit()

admin_token = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN, email=admin_email)
worker_token = mint_test_token(user_id=worker_id, org_id=org_id, role=Role.WORKER, email=worker_email)

print(json.dumps({
    "orgId": str(org_id),
    "adminUserId": str(admin_id),
    "adminEmail": admin_email,
    "adminToken": admin_token,
    "workerUserId": str(worker_id),
    "workerEmail": worker_email,
    "workerToken": worker_token,
}))
`;

/**
 * Seeds a fresh Organization, Organization Admin, and Worker into the running
 * Docker Compose PostgreSQL 18 instance and mints deterministic RS256 test_jwks
 * tokens using the API container's shared ephemeral signing key.
 */
export function seedE2EOrganization(): SeededOrgFixtures {
  const composeFiles = process.env.E2E_COMPOSE_FILES
    ? process.env.E2E_COMPOSE_FILES.split(',')
        .map((f) => f.trim())
        .filter(Boolean)
    : ['compose.yaml'];

  const args = [
    'compose',
    ...composeFiles.flatMap((file) => ['-f', file]),
    'exec',
    '-T',
    'api',
    'python',
    '-',
  ];

  const stdout = execFileSync('docker', args, {
    cwd: REPO_ROOT,
    input: SEED_SCRIPT,
    encoding: 'utf8',
    stdio: ['pipe', 'pipe', 'pipe'],
  });

  const lastLine = stdout
    .trim()
    .split(/\r?\n/)
    .filter(Boolean)
    .pop();
  if (!lastLine) {
    throw new Error(
      'Failed to parse seeded E2E fixture output from api container.',
    );
  }
  return JSON.parse(lastLine) as SeededOrgFixtures;
}
