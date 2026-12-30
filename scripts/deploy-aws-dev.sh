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

# 1. Fetch all runtime configuration & secrets from SSM Parameter Store -> atomic root-owned 0600 file
umask 077
TMP_JSON="$(mktemp "${APP_DIR}/.ssm.XXXXXX")"
TMP_ENV="$(mktemp "${APP_DIR}/.env.runtime.XXXXXX")"
trap 'rm -f "${TMP_JSON}" "${TMP_ENV}"' EXIT

aws ssm get-parameters-by-path \
  --region "${AWS_REGION}" \
  --path "${SSM_PREFIX}" \
  --recursive \
  --with-decryption \
  --output json > "${TMP_JSON}"

python3 - "${TMP_JSON}" "${TMP_ENV}" "${SSM_PREFIX}" <<'PY'
import json
import os
import sys
from pathlib import Path

raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
params = raw.get("Parameters", [])
if not params:
    sys.stderr.write(f"ERROR: No SSM parameters returned under {sys.argv[3]}.\n")
    sys.exit(1)

prefix = sys.argv[3]
lines = []
for p in sorted(params, key=lambda item: item["Name"]):
    key = p["Name"].removeprefix(prefix)
    val = str(p.get("Value", "")).replace("\r", "").replace("\n", "")
    # Escape $ as $$ so Docker Compose --env-file does not interpolate secret values
    val_escaped = val.replace("$", "$$")
    lines.append(f"{key}={val_escaped}")

fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
PY

chown root:root "${TMP_ENV}"
chmod 0600 "${TMP_ENV}"
mv -f "${TMP_ENV}" "${ENV_FILE}"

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

# 3. Ensure persistent Caddy volumes exist with Compose ownership labels and are writable by UID 65534
for vol_key in caddy_data caddy_config; do
  vol="shiftpulse_${vol_key}"
  if ! docker volume inspect "${vol}" >/dev/null 2>&1; then
    docker volume create \
      --label com.docker.compose.project=shiftpulse \
      --label "com.docker.compose.volume=${vol_key}" \
      "${vol}" >/dev/null
  fi
  mountpoint="$(docker volume inspect --format '{{.Mountpoint}}' "${vol}")"
  chown -R 65534:65534 "${mountpoint}"
done

# 4. Pull exact @sha256 digests and bring up PostgreSQL + Redis first
docker compose "${COMPOSE_ARGS[@]}" pull
docker compose "${COMPOSE_ARGS[@]}" up -d --no-build --wait --wait-timeout 180 postgres redis

# 5. Ensure shiftpulse_app DB role password matches SSM APP_DB_PASSWORD
APP_DB_PASSWORD="$(python3 -c 'import json,sys; p={x["Name"]:x["Value"] for x in json.load(open(sys.argv[1])).get("Parameters",[])}; print(p.get("/shiftpulse/dev/APP_DB_PASSWORD",""))' "${TMP_JSON}")"
POSTGRES_USER="$(python3 -c 'import json,sys; p={x["Name"]:x["Value"] for x in json.load(open(sys.argv[1])).get("Parameters",[])}; print(p.get("/shiftpulse/dev/POSTGRES_USER","shiftpulse"))' "${TMP_JSON}")"
POSTGRES_DB="$(python3 -c 'import json,sys; p={x["Name"]:x["Value"] for x in json.load(open(sys.argv[1])).get("Parameters",[])}; print(p.get("/shiftpulse/dev/POSTGRES_DB","shiftpulse"))' "${TMP_JSON}")"

if [[ -n "${APP_DB_PASSWORD}" ]]; then
  ESCAPED_PW="${APP_DB_PASSWORD//\'/\'\'}"
  docker compose "${COMPOSE_ARGS[@]}" exec -T postgres \
    psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    -c "ALTER ROLE shiftpulse_app WITH PASSWORD '${ESCAPED_PW}';" >/dev/null
fi

# 6. Start all application & edge services (--no-build) and wait for healthchecks
docker compose "${COMPOSE_ARGS[@]}" up -d --no-build --wait --wait-timeout 180

# 7. Run Alembic database migrations inside the deployed api digest
docker compose "${COMPOSE_ARGS[@]}" exec -T api alembic upgrade head

echo "ShiftPulse AWS dev deploy complete: backend=${BACKEND_IMAGE} frontend=${FRONTEND_IMAGE}"
