# End-to-End Tests

Playwright E2E tests and Lighthouse CI configuration running against the full-stack Caddy edge origin (`http://127.0.0.1:8080`) with `AUTH_MODE=test_jwks` and `LANGFUSE_ENABLED=false`.

## Running Locally

```bash
# 1. Start the full stack (with software test device keys enabled for E2E)
ALLOW_SOFTWARE_DEVICE_KEYS=true AUTH_MODE=test_jwks LANGFUSE_ENABLED=false \
  docker compose -f compose.yaml -f compose.override.yaml up -d --build --wait

# 2. Apply migrations
docker compose -f compose.yaml exec -T api alembic upgrade head

# 3. Install dependencies and run Playwright E2E + Lighthouse CI
pnpm --dir tests/e2e install --frozen-lockfile
pnpm --dir tests/e2e exec playwright install chromium
pnpm --dir tests/e2e run test:playwright
pnpm --dir tests/e2e run test:lhci
```
