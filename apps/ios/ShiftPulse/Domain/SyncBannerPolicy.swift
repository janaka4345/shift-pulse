import Foundation

public enum SyncBannerLevel: Equatable, Sendable {
    case needsAttention
    case uploading
    case allSynced
}

public struct SyncBannerSummary: Equatable, Sendable {
    public let level: SyncBannerLevel
    public let label: String
    public let detail: String
    public let pendingCount: Int
    public let conflictCount: Int
    public let authRequiredCount: Int

    public init(
        level: SyncBannerLevel,
        label: String,
        detail: String,
        pendingCount: Int,
        conflictCount: Int,
        authRequiredCount: Int
    ) {
        self.level = level
        self.label = label
        self.detail = detail
        self.pendingCount = pendingCount
        self.conflictCount = conflictCount
        self.authRequiredCount = authRequiredCount
    }
}

public enum SyncBannerPolicy {
    public static func compute(
        events: [PendingAttendanceEvent],
        isSyncingNow: Bool = false
    ) -> SyncBannerSummary {
        let pendingCount = events.filter { $0.outboxState == .pending }.count
        let syncingCount = events.filter { $0.outboxState == .syncing }.count
        let conflictCount = events.filter { $0.outboxState == .conflictFlagged }.count
        let authRequiredCount = events.filter { $0.outboxState == .authRequired }.count

        if isSyncingNow || syncingCount > 0 {
            return SyncBannerSummary(
                level: .uploading,
                label: "Uploading",
                detail: "Sending saved check-ins to ShiftPulse...",
                pendingCount: pendingCount + syncingCount,
                conflictCount: conflictCount,
                authRequiredCount: authRequiredCount
            )
        }

        if authRequiredCount > 0 {
            let suffix = authRequiredCount == 1 ? "" : "s"
            return SyncBannerSummary(
                level: .needsAttention,
                label: "Needs Attention",
                detail: "Sign in again to upload \(authRequiredCount) saved record\(suffix).",
                pendingCount: pendingCount,
                conflictCount: conflictCount,
                authRequiredCount: authRequiredCount
            )
        }

        if conflictCount > 0 {
            let suffix = conflictCount == 1 ? "" : "s"
            return SyncBannerSummary(
                level: .needsAttention,
                label: "Needs Attention",
                detail: "\(conflictCount) check-in\(suffix) flagged for Site Manager review.",
                pendingCount: pendingCount,
                conflictCount: conflictCount,
                authRequiredCount: 0
            )
        }

        if pendingCount > 0 {
            let suffix = pendingCount == 1 ? "" : "s"
            return SyncBannerSummary(
                level: .needsAttention,
                label: "Needs Attention",
                detail: "\(pendingCount) check-in\(suffix) waiting on phone to upload.",
                pendingCount: pendingCount,
                conflictCount: 0,
                authRequiredCount: 0
            )
        }

        return SyncBannerSummary(
            level: .allSynced,
            label: "All Synced",
            detail: "All check-ins are up to date.",
            pendingCount: 0,
            conflictCount: 0,
            authRequiredCount: 0
        )
    }

    /// Plain-language operational labels matching `docs/design/README.md` (zero technical jargon).
    public static func plainLanguageReason(_ reasonCode: String) -> String {
        switch reasonCode.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() {
        case "geofence_out_of_range":
            return "Recorded outside the site boundary"
        case "gps_unavailable":
            return "Location signal was unavailable"
        case "gps_poor_accuracy":
            return "Location accuracy was too low"
        case "clock_skew_out_of_window":
            return "Time recorded outside the scheduled shift window"
        case "clock_skew_online_drift":
            return "Time mismatch between phone and system"
        case "shift_reassigned":
            return "Shift was reassigned to another worker"
        case "shift_already_completed":
            return "Shift was already marked completed"
        case "shift_already_approved":
            return "Shift was already approved for payroll"
        case "shift_invalid_state":
            return "Shift status changed before check-in arrived"
        case "biometric_not_verified":
            return "Identity verification was not completed"
        default:
            return "Flagged for Site Manager review"
        }
    }
}
