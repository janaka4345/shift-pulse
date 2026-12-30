#!/usr/bin/env bash
# Idempotent AWS dev host deployment script invoked via SSM Run Command.
# Fetches /shiftpulse/dev/* from AWS SSM Parameter Store into a root-owned 0600
# runtime env file, pulls exact @sha256 ECR digests, updates Postgres app role
# password if needed, starts Docker Compose (--no-build), and runs migrations.
set -euo pipefail

APP_DIR="/opt/shiftpulse"
ENV_FILE="${APP_DIR}/.env.runtime"
AWS_REGION="${AWS_REGION:-ap-south-1}"
SSM_PREFIX="/shiftpulse/dev/"

if [[ -z "${BACKEND_IMAGE:-}" || -z "${FRONTEND_IMAGE:-}" ]]; then
  echo "ERROR: BACKEND_IMAGE and FRONTEND_IMAGE must be set to @sha256 digests." >&2
  exit 1
fi

if [[ "${BACKEND_IMAGE}" != *"@sha256:"* || "${FRONTEND_IMAGE}" != *"@sha256:"* ]]; then
  echo "ERROR: Refusing to deploy mutable tags. Exact @sha256 digests are required." >&2
  exit 1
fi

cd "${APP_DIR}"

# 1. Fetch all runtime configuration & secrets from SSM Parameter Store -> root-owned 0600 file
TMP_ENV="$(mktemp "${APP_DIR}/.env.runtime.XXXXXX")"
trap 'rm -f "${TMP_ENV}"' EXIT
chmod 0600 "${TMP_ENV}"
chown root:root "${TMP_ENV}"

aws ssm get-parameters-by-path \
  --region "${AWS_REGION}" \
  --path "${SSM_PREFIX}" \
  --recursive \
  --with-decryption \
  --output json \
| jq -r --arg prefix "${SSM_PREFIX}" '
    .Parameters[]
    | "\(.Name | sub($prefix; ""))=\(.Value | @sh)"
  ' > "${TMP_ENV}"

if [[ ! -s "${TMP_ENV}" ]]; then
  echo "ERROR: No SSM parameters returned under ${SSM_PREFIX}." >&2
  exit 1
fi

# Strip single-quote wrapping from @sh for Docker Compose --env-file format while preserving values safely
python3 - "${TMP_ENV}" "${ENV_FILE}" <<'PY'
import shlex
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
out_lines = []
for line in src:
    if not line.strip() or "=" not in line:
        continue
    key, raw_val = line.split("=", 1)
    parsed = shlex.split(raw_val)
    val = parsed[0] if parsed else ""
    val = val.replace("\r", "").replace("\n", "")
    out_lines.append(f"{key}={val}")

dest = Path(sys.argv[2])
dest.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
PY

chown root:root "${ENV_FILE}"
chmod 0600 "${ENV_FILE}"

# 2. Authenticate Docker to Amazon ECR using EC2 instance profile
ECR_REGISTRY="${BACKEND_IMAGE%%/*}"
aws ecr get-login-password --region "${AWS_REGION}" | docker login --username AWS --password-stdin "${ECR_REGISTRY}"

COMPOSE_ARGS=(
  --project-name shiftpulse
  --env-file "${ENV_FILE}"
  -f compose.yaml
  -f compose.published.yaml
  -f compose.aws-dev.yaml
)

# 3. Ensure persistent Caddy volumes are writable by non-root Caddy user (65534:65534)
for vol in shiftpulse_caddy_data shiftpulse_caddy_config; do
  docker volume create "${vol}" >/dev/null
  mountpoint="$(docker volume inspect --format '{{.Mountpoint}}' "${vol}")"
  chown -R 65534:65534 "${mountpoint}"
done

# 4. Pull exact @sha256 digests and bring up PostgreSQL + Redis first
docker compose "${COMPOSE_ARGS[@]}" pull
docker compose "${COMPOSE_ARGS[@]}" up -d --no-build --wait --wait-timeout 180 postgres redis

# 5. Ensure shiftpulse_app DB role password matches SSM APP_DB_PASSWORD
APP_DB_PASSWORD="$(grep -E '^APP_DB_PASSWORD=' "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
POSTGRES_USER="$(grep -E '^POSTGRES_USER=' "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
POSTGRES_DB="$(grep -E '^POSTGRES_DB=' "${ENV_FILE}" | head -n1 | cut -d'=' -f2-)"
if [[ -n "${APP_DB_PASSWORD}" ]]; then
  ESCAPED_PW="${APP_DB_PASSWORD//\'/\'\'}"
  docker compose "${COMPOSE_ARGS[@]}" exec -T postgres \
    psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-shiftpulse}" -d "${POSTGRES_DB:-shiftpulse}" \
    -c "ALTER ROLE shiftpulse_app WITH PASSWORD '${ESCAPED_PW}';" >/dev/null
fi

# 6. Start all application & edge services (--no-build) and wait for healthchecks
docker compose "${COMPOSE_ARGS[@]}" up -d --no-build --wait --wait-timeout 180

# 7. Run Alembic database migrations inside the deployed api digest
docker compose "${COMPOSE_ARGS[@]}" exec -T api alembic upgrade head

echo "ShiftPulse AWS dev deploy complete: backend=${BACKEND_IMAGE} frontend=${FRONTEND_IMAGE}"
