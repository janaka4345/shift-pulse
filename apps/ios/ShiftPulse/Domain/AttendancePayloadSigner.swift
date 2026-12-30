import Foundation

/// Builds the exact canonical sorted compact ASCII UTF-8 JSON payload expected by the backend
/// `canonical_attendance_payload()` (`json.dumps(..., sort_keys=True, separators=(",", ":"))`)
/// and signs it with the enrolled EC P-256 device key.
public enum AttendancePayloadSigner {
    /// Truncates timestamps to whole seconds in UTC (`YYYY-MM-DDTHH:MM:SSZ`) so Swift and Python
    /// `datetime.astimezone(UTC).isoformat().replace("+00:00", "Z")` serialize identically.
    public static func normalizeRecordedAt(_ date: Date) -> Date {
        Date(timeIntervalSince1970: floor(date.timeIntervalSince1970))
    }

    public static func formatUtcIsoSeconds(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.timeZone = TimeZone(secondsFromGMT: 0)
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.string(from: normalizeRecordedAt(date))
    }

    public static func canonicalAttendancePayload(
        eventId: UUID,
        shiftId: UUID,
        eventType: String,
        clientRecordedAt: Date,
        monotonicUptimeMs: Int64,
        lat: Double?,
        lng: Double?,
        accuracyMeters: Double?,
        biometricVerified: Bool,
        deviceId: UUID,
        exceptionNote: String?
    ) -> Data {
        let normalizedIso = formatUtcIsoSeconds(clientRecordedAt)

        // Keys MUST stay strictly sorted alphabetically to match Python
        // `json.dumps(..., sort_keys=True, separators=(",", ":"))`.
        var json = "{"
        json += "\"accuracy_meters\":\(formatOptionalDouble(accuracyMeters)),"
        json += "\"biometric_verified\":\(biometricVerified ? "true" : "false"),"
        json += "\"client_recorded_at\":\(encodeJsonAsciiString(normalizedIso)),"
        json += "\"device_id\":\(encodeJsonAsciiString(deviceId.uuidString.lowercased())),"
        json += "\"event_id\":\(encodeJsonAsciiString(eventId.uuidString.lowercased())),"
        json += "\"event_type\":\(encodeJsonAsciiString(eventType)),"
        json += "\"exception_note\":"
        if let exceptionNote {
            json += encodeJsonAsciiString(exceptionNote)
        } else {
            json += "null"
        }
        json += ","
        json += "\"lat\":\(formatOptionalDouble(lat)),"
        json += "\"lng\":\(formatOptionalDouble(lng)),"
        json += "\"monotonic_uptime_ms\":\(monotonicUptimeMs),"
        json += "\"shift_id\":\(encodeJsonAsciiString(shiftId.uuidString.lowercased()))"
        json += "}"

        return Data(json.utf8)
    }

    public static func signAttendanceEvent(
        signer: DeviceKeySigner,
        keyTag: String,
        eventId: UUID,
        shiftId: UUID,
        eventType: String,
        clientRecordedAt: Date,
        monotonicUptimeMs: Int64,
        lat: Double?,
        lng: Double?,
        accuracyMeters: Double?,
        biometricVerified: Bool,
        deviceId: UUID,
        exceptionNote: String?
    ) throws -> String {
        let payload = canonicalAttendancePayload(
            eventId: eventId,
            shiftId: shiftId,
            eventType: eventType,
            clientRecordedAt: clientRecordedAt,
            monotonicUptimeMs: monotonicUptimeMs,
            lat: lat,
            lng: lng,
            accuracyMeters: accuracyMeters,
            biometricVerified: biometricVerified,
            deviceId: deviceId,
            exceptionNote: exceptionNote
        )
        return try signer.sign(tag: keyTag, payload: payload)
    }

    private static func formatOptionalDouble(_ value: Double?) -> String {
        guard let value, value.isFinite else { return "null" }
        return String(value)
    }

    private static func encodeJsonAsciiString(_ value: String) -> String {
        var result = "\""
        for codeUnit in value.utf16 {
            switch codeUnit {
            case 0x22: // "
                result += "\\\""
            case 0x5C: // \
                result += "\\\\"
            case 0x08:
                result += "\\b"
            case 0x0C:
                result += "\\f"
            case 0x0A:
                result += "\\n"
            case 0x0D:
                result += "\\r"
            case 0x09:
                result += "\\t"
            case 0x20 ... 0x7E:
                if let scalar = UnicodeScalar(codeUnit) {
                    result.append(Character(scalar))
                }
            default:
                result += String(format: "\\u%04x", codeUnit)
            }
        }
        result += "\""
        return result
    }
}
