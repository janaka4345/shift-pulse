package io.shiftpulse.android.data.sync

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject

@HiltWorker
class AttendanceSyncWorker @AssistedInject constructor(
  @Assisted appContext: Context,
  @Assisted params: WorkerParameters,
  private val outboxManager: AttendanceOutboxManager,
) : CoroutineWorker(appContext, params) {

  override suspend fun doWork(): Result {
    return when (outboxManager.flushOutbox(isOnlineSubmission = false)) {
      is OutboxFlushResult.NothingPending,
      is OutboxFlushResult.Completed,
      -> Result.success()

      // Stop retry loop on invalid_grant / 401; local outbox is preserved as AUTH_REQUIRED
      is OutboxFlushResult.AuthRequired -> Result.failure()

      is OutboxFlushResult.RetryableFailure -> {
        if (runAttemptCount < MAX_RETRY_ATTEMPTS) Result.retry() else Result.failure()
      }
    }
  }

  companion object {
    const val MAX_RETRY_ATTEMPTS = 5
  }
}
