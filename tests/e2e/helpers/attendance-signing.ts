import crypto from 'node:crypto';

/** Generate a valid RFC 9562 UUIDv7 string for idempotent Attendance Event IDs. */
export function generateUuidV7(): string {
  const nowMs = BigInt(Date.now());
  const rand = crypto.randomBytes(10);
  const bytes = Buffer.alloc(16);

  bytes[0] = Number((nowMs >> 40n) & 0xffn);
  bytes[1] = Number((nowMs >> 32n) & 0xffn);
  bytes[2] = Number((nowMs >> 24n) & 0xffn);
  bytes[3] = Number((nowMs >> 16n) & 0xffn);
  bytes[4] = Number((nowMs >> 8n) & 0xffn);
  bytes[5] = Number(nowMs & 0xffn);

  bytes[6] = 0x70 | (rand[0] & 0x0f);
  bytes[7] = rand[1];
  bytes[8] = 0x80 | (rand[2] & 0x3f);
  rand.copy(bytes, 9, 3, 10);

  const hex = bytes.toString('hex');
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20, 32),
  ].join('-');
}

export interface SoftwareDeviceKeyPair {
  publicKeyPem: string;
  privateKeyPem: string;
}

/** Generate an EC P-256 (SECP256R1) software test keypair for E2E Worker signing. */
export function generateEcP256KeyPair(): SoftwareDeviceKeyPair {
  const { publicKey, privateKey } = crypto.generateKeyPairSync('ec', {
    namedCurve: 'prime256v1',
    publicKeyEncoding: { type: 'spki', format: 'pem' },
    privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  });
  return { publicKeyPem: publicKey, privateKeyPem: privateKey };
}

export interface AttendanceSignInput {
  event_id: string;
  shift_id: string;
  event_type: 'CHECK_IN' | 'CHECK_OUT';
  client_recorded_at: string;
  monotonic_uptime_ms: number;
  lat: number | null;
  lng: number | null;
  accuracy_meters: number | null;
  biometric_verified: boolean;
  device_id: string;
  exception_note: string | null;
}

export interface SignedAttendanceSubmission extends AttendanceSignInput {
  signature: string;
  is_online: boolean;
}

/**
 * Format a UTC Date without fractional seconds so Node and Python `isoformat()`
 * produce identical canonical timestamps.
 */
export function toCanonicalUtcIso(date: Date): string {
  return date.toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function formatPythonJsonFloat(value: number | null): string {
  if (value === null) return 'null';
  const raw = String(value);
  return raw.includes('.') || raw.includes('e') || raw.includes('E')
    ? raw
    : `${raw}.0`;
}

/**
 * Build the exact canonical UTF-8 JSON bytes signed by mobile devices and verified
 * by `shiftpulse_api.slices.attendance.domain.canonical_attendance_payload`.
 */
export function signAttendancePayload(
  privateKeyPem: string,
  input: AttendanceSignInput,
): string {
  const parts = [
    `"accuracy_meters":${formatPythonJsonFloat(input.accuracy_meters)}`,
    `"biometric_verified":${input.biometric_verified ? 'true' : 'false'}`,
    `"client_recorded_at":${JSON.stringify(input.client_recorded_at)}`,
    `"device_id":${JSON.stringify(input.device_id)}`,
    `"event_id":${JSON.stringify(input.event_id)}`,
    `"event_type":${JSON.stringify(input.event_type)}`,
    `"exception_note":${JSON.stringify(input.exception_note)}`,
    `"lat":${formatPythonJsonFloat(input.lat)}`,
    `"lng":${formatPythonJsonFloat(input.lng)}`,
    `"monotonic_uptime_ms":${input.monotonic_uptime_ms}`,
    `"shift_id":${JSON.stringify(input.shift_id)}`,
  ];
  const canonicalBytes = Buffer.from(`{${parts.join(',')}}`, 'utf8');
  const signer = crypto.createSign('SHA256');
  signer.update(canonicalBytes);
  signer.end();
  return signer.sign(privateKeyPem).toString('base64');
}

/** Build a signed offline Attendance Event ready for `POST /api/v1/sync/attendance`. */
export function buildSignedOfflineEvent(
  privateKeyPem: string,
  input: AttendanceSignInput,
): SignedAttendanceSubmission {
  return {
    ...input,
    signature: signAttendancePayload(privateKeyPem, input),
    is_online: false,
  };
}

/** Format a Date for `<input type="datetime-local">` in local browser timezone. */
export function toDateTimeLocalValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
