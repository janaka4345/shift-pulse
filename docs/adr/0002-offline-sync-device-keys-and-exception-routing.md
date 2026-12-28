# Offline-First Attendance Sync with Hardware Device Keys & Non-Blocking Exception Routing

Mobile clients (Android Keystore and iOS Secure Enclave) enroll a non-exportable EC P-256 public key on online sign-in (`POST /v1/devices`), sign every offline **Attendance Event** after local biometric confirmation, and submit batches to `POST /v1/sync/attendance` using UUIDv7 `event_id` idempotency (`UNIQUE (org_id, event_id)`). FastAPI never hard-blocks a punch for geofence, clock-skew, or shift-reassignment conflicts; instead it persists the immutable event, routes the discrepancy to **Exception Review**, and returns HTTP `200 OK` with per-event status (`accepted`, `duplicate`, or `conflict_flagged`).

Field **Workers** frequently clock in at basement or low-connectivity **Work Sites** after their 5–10 minute WorkOS access token has expired. Hardware-backed device signatures prove local identity and biometric verification offline without storing long-lived bearer secrets in plaintext, while non-blocking persistence and `200 OK` per-event acknowledgements preserve wage-and-hour audit evidence and prevent mobile outboxes from infinite-retrying `409` conflicts.

## Considered Options

- **Online-only check-ins or hard-blocking out-of-geofence punches:** Rejected because dead cellular zones and GPS drift at indoor sites would block legitimate **Workers** from clocking in and corrupt payroll evidence.
- **Returning HTTP `409 Conflict` for stale offline check-ins:** Rejected because mixed batches containing one conflicted punch and several valid punches would fail atomically or trigger endless client retry loops.
- **PostGIS polygon geofences:** Rejected for Phase 1 because the local `pgvector/pgvector:pg18` image does not include PostGIS; circular geofences (`latitude`, `longitude`, `radius_meters`) work natively in FastAPI and offline on Android/iOS without a custom Postgres image.

## Consequences

- `attendance_events` is an immutable, append-only ledger storing both `client_recorded_at` and `server_received_at`; `timesheets` is a derived, versioned projection keyed by `UNIQUE (org_id, shift_id, worker_id)`.
- An offline punch arriving after a **Shift** was already reassigned, completed, or approved never overwrites the live **Shift**; it is stored with `sync_status = CONFLICT` and opens an **Exception Review**.
- Automated CI and emulator tests use an explicit non-production software-key signing mode; production environments require hardware-backed device keys registered via `POST /v1/devices`.
- If a WorkOS refresh token expires or is revoked while offline (`invalid_grant`), mobile clients must retain the local encrypted outbox and prompt re-authentication rather than deleting pending punches.
