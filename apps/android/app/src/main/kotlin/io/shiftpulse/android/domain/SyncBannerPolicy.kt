package io.shiftpulse.android.domain

import io.shiftpulse.android.data.local.OutboxState
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity

enum class SyncBannerLevel {
  NEEDS_ATTENTION,
  UPLOADING,
  ALL_SYNCED,
}

data class SyncBannerSummary(
  val level: SyncBannerLevel,
  val label: String,
  val detail: String,
  val pendingCount: Int,
  val conflictCount: Int,
  val authRequiredCount: Int,
)

object SyncBannerPolicy {

  fun compute(
    events: List<PendingAttendanceEventEntity>,
    isSyncingNow: Boolean = false,
  ): SyncBannerSummary {
    val pendingCount = events.count { it.outboxState == OutboxState.PENDING }
    val syncingCount = events.count { it.outboxState == OutboxState.SYNCING }
    val conflictCount = events.count { it.outboxState == OutboxState.CONFLICT_FLAGGED }
    val authRequiredCount = events.count { it.outboxState == OutboxState.AUTH_REQUIRED }

    return when {
      isSyncingNow || syncingCount > 0 -> SyncBannerSummary(
        level = SyncBannerLevel.UPLOADING,
        label = "Uploading",
        detail = "Sending saved check-ins to ShiftPulse...",
        pendingCount = pendingCount + syncingCount,
        conflictCount = conflictCount,
        authRequiredCount = authRequiredCount,
      )

      authRequiredCount > 0 -> SyncBannerSummary(
        level = SyncBannerLevel.NEEDS_ATTENTION,
        label = "Needs Attention",
        detail = "Sign in again to upload $authRequiredCount saved record${if (authRequiredCount == 1) "" else "s"}.",
        pendingCount = pendingCount,
        conflictCount = conflictCount,
        authRequiredCount = authRequiredCount,
      )

      conflictCount > 0 -> SyncBannerSummary(
        level = SyncBannerLevel.NEEDS_ATTENTION,
        label = "Needs Attention",
        detail = "$conflictCount check-in${if (conflictCount == 1) "" else "s"} flagged for Site Manager review.",
        pendingCount = pendingCount,
        conflictCount = conflictCount,
        authRequiredCount = 0,
      )

      pendingCount > 0 -> SyncBannerSummary(
        level = SyncBannerLevel.NEEDS_ATTENTION,
        label = "Needs Attention",
        detail = "$pendingCount check-in${if (pendingCount == 1) "" else "s"} waiting on phone to upload.",
        pendingCount = pendingCount,
        conflictCount = 0,
        authRequiredCount = 0,
      )

      else -> SyncBannerSummary(
        level = SyncBannerLevel.ALL_SYNCED,
        label = "All Synced",
        detail = "All check-ins are up to date.",
        pendingCount = 0,
        conflictCount = 0,
        authRequiredCount = 0,
      )
    }
  }

  /**
   * Plain-language operational labels matching `docs/design/README.md` (zero technical jargon).
   */
  fun plainLanguageReason(reasonCode: String): String = when (reasonCode.trim().lowercase()) {
    "geofence_out_of_range" -> "Recorded outside the site boundary"
    "gps_unavailable" -> "Location signal was unavailable"
    "gps_poor_accuracy" -> "Location accuracy was too low"
    "clock_skew_out_of_window" -> "Time recorded outside the scheduled shift window"
    "clock_skew_online_drift" -> "Time mismatch between phone and system"
    "shift_reassigned" -> "Shift was reassigned to another worker"
    "shift_already_completed" -> "Shift was already marked completed"
    "shift_already_approved" -> "Shift was already approved for payroll"
    "shift_invalid_state" -> "Shift status changed before check-in arrived"
    "biometric_not_verified" -> "Identity verification was not completed"
    else -> "Flagged for Site Manager review"
  }
}
