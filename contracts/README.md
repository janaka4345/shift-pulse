# OpenAPI Contracts

FastAPI (`apps/api`) is the single source of truth for ShiftPulse API schemas.

## Regenerate All Contracts

From the repository root:

```bash
pnpm --dir contracts install --frozen-lockfile
node scripts/generate-contracts.mjs
```

This single command:
1. Exports `contracts/openapi.json` from FastAPI (`shiftpulse_api.export_openapi`).
2. Regenerates TypeScript types (`contracts/generated/typescript/api.d.ts`) via `openapi-typescript`.
3. Regenerates Kotlin (`kotlinx.serialization`) DTO models only (`contracts/generated/kotlin/`) via `openapi-generator-cli`.
4. Regenerates Swift (`Codable`) DTO models only (`contracts/generated/swift/`) via `openapi-generator-cli`.

Mobile HTTP clients and offline outboxes remain hand-written (see ADR-0005).
A Linux CI `contracts-drift` job runs this command on every PR and fails if `contracts/` has any uncommitted drift.
