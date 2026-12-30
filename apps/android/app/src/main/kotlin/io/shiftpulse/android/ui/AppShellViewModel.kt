package io.shiftpulse.android.ui

import android.os.Build
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import io.shiftpulse.android.auth.AuthTokens
import io.shiftpulse.android.auth.PkceChallenge
import io.shiftpulse.android.auth.PkceGenerator
import io.shiftpulse.android.auth.TokenStore
import io.shiftpulse.android.auth.WorkOsAuthClient
import io.shiftpulse.android.auth.WorkOsPkceConfig
import io.shiftpulse.android.data.ShiftClaimResult
import io.shiftpulse.android.data.WorkerRepository
import io.shiftpulse.android.data.local.CachedShiftDao
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.CachedTimesheetDao
import io.shiftpulse.android.data.local.CachedTimesheetEntity
import io.shiftpulse.android.data.local.DeviceKeyDao
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.data.local.PendingAttendanceEventDao
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.data.sync.AttendanceOutboxManager
import io.shiftpulse.android.data.sync.OutboxFlushResult
import io.shiftpulse.android.domain.SyncBannerPolicy
import io.shiftpulse.android.domain.SyncBannerSummary
import io.shiftpulse.android.location.DeviceLocationSnapshot
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.android.security.BiometricGateState
import io.shiftpulse.android.security.BiometricUnlockPolicy
import io.shiftpulse.android.security.DeviceEnrollmentManager
import io.shiftpulse.android.security.DeviceKeySigner
import io.shiftpulse.contracts.models.AttendanceEventType
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.Instant
import javax.inject.Inject

enum class WorkerTab(val label: String) {
  SHIFTS("My Shifts"),
  CHECK_IN("Check-In"),
  OFFLINE("Saved Offline"),
  PROFILE("Profile"),
}

enum class ShiftsSubTab(val label: String) {
  ASSIGNED("Assigned"),
  OPEN("Open Shifts"),
  TIMESHEETS("Timesheets"),
}

data class PendingBiometricCheckIn(
  val shiftId: String,
  val eventType: AttendanceEventType,
  val exceptionNote: String?,
  val requestId: Long = System.nanoTime(),
)

data class AppShellUiState(
  val isDarkOps: Boolean = false,
  val isAuthenticated: Boolean = false,
  val isBusy: Boolean = false,
  val isSyncingOutbox: Boolean = false,
  val workerEmail: String? = null,
  val biometricGateState: BiometricGateState = BiometricGateState.Locked(),
  val activeDeviceKey: DeviceKeyRecordEntity? = null,
  val cachedShifts: List<CachedShiftEntity> = emptyList(),
  val cachedTimesheets: List<CachedTimesheetEntity> = emptyList(),
  val pendingEvents: List<PendingAttendanceEventEntity> = emptyList(),
  val activeTab: WorkerTab = WorkerTab.SHIFTS,
  val shiftsSubTab: ShiftsSubTab = ShiftsSubTab.ASSIGNED,
  val selectedShiftId: String? = null,
  val selectedEventForSheet: PendingAttendanceEventEntity? = null,
  val currentLocation: DeviceLocationSnapshot? = null,
  val hasLocationPermission: Boolean = false,
  val pendingBiometricCheckIn: PendingBiometricCheckIn? = null,
  val statusMessage: String? = null,
) {
  val assignedShifts: List<CachedShiftEntity>
    get() = cachedShifts.filter { it.status != "PUBLISHED" }

  val openShifts: List<CachedShiftEntity>
    get() = cachedShifts.filter { it.status == "PUBLISHED" }

  val activeCheckInShift: CachedShiftEntity?
    get() = cachedShifts.firstOrNull { it.shiftId == selectedShiftId }
      ?: assignedShifts.firstOrNull { it.status == "IN_PROGRESS" }
      ?: assignedShifts.firstOrNull { it.status == "ASSIGNED" }
      ?: assignedShifts.firstOrNull()

  val syncBanner: SyncBannerSummary
    get() = SyncBannerPolicy.compute(pendingEvents, isSyncingNow = isSyncingOutbox)
}

@HiltViewModel
class AppShellViewModel @Inject constructor(
  private val pkceConfig: WorkOsPkceConfig,
  private val tokenStore: TokenStore,
  private val authClient: WorkOsAuthClient,
  private val api: ShiftPulseApi,
  private val deviceKeySigner: DeviceKeySigner,
  private val deviceEnrollmentManager: DeviceEnrollmentManager,
  private val workerRepository: WorkerRepository,
  private val outboxManager: AttendanceOutboxManager,
  private val cachedShiftDao: CachedShiftDao,
  private val cachedTimesheetDao: CachedTimesheetDao,
  private val deviceKeyDao: DeviceKeyDao,
  private val pendingAttendanceEventDao: PendingAttendanceEventDao,
) : ViewModel() {

  private val biometricPolicy = BiometricUnlockPolicy()
  private var pendingPkce: PkceChallenge? = null

  private val _uiState = MutableStateFlow(
    run {
      val existingTokens = tokenStore.readTokens()
      AppShellUiState(
        isAuthenticated = existingTokens != null,
        workerEmail = existingTokens?.userEmail,
        biometricGateState = biometricPolicy.state,
      )
    },
  )
  val uiState: StateFlow<AppShellUiState> = _uiState.asStateFlow()

  init {
    viewModelScope.launch {
      combine(
        cachedShiftDao.observeAll(),
        cachedTimesheetDao.observeAll(),
        deviceKeyDao.observeActive(),
        pendingAttendanceEventDao.observeAll(),
      ) { shifts, timesheets, deviceKey, events ->
        LocalDataSnapshot(shifts, timesheets, deviceKey, events)
      }.collect { snapshot ->
        _uiState.update { state ->
          state.copy(
            cachedShifts = snapshot.shifts,
            cachedTimesheets = snapshot.timesheets,
            activeDeviceKey = snapshot.deviceKey,
            pendingEvents = snapshot.events,
          )
        }
      }
    }
  }

  private data class LocalDataSnapshot(
    val shifts: List<CachedShiftEntity>,
    val timesheets: List<CachedTimesheetEntity>,
    val deviceKey: DeviceKeyRecordEntity?,
    val events: List<PendingAttendanceEventEntity>,
  )

  fun beginCompanySignIn(emailHint: String?): String {
    val pkce = PkceGenerator.generate()
    pendingPkce = pkce
    _uiState.update { it.copy(statusMessage = null) }
    return PkceGenerator.buildAuthorizationUrl(pkceConfig, pkce, emailHint)
  }

  fun handleAuthCallback(queryParams: Map<String, String?>) {
    val expected = pendingPkce
    if (expected == null) {
      _uiState.update { it.copy(statusMessage = "Please start sign-in from the app screen.") }
      return
    }
    val codeResult = PkceGenerator.parseCallbackQuery(queryParams, expected.state)
    val code = codeResult.getOrElse { err ->
      _uiState.update { it.copy(statusMessage = err.message ?: "Sign-in could not be completed.") }
      return
    }

    viewModelScope.launch {
      _uiState.update { it.copy(isBusy = true, statusMessage = null) }
      runCatching {
        withContext(Dispatchers.IO) {
          val tokens = authClient.exchangeAuthorizationCode(code, expected.codeVerifier)
          tokenStore.saveTokens(tokens)
          val principal = api.getCurrentPrincipal()
          deviceEnrollmentManager.ensureDeviceEnrolled(
            userId = principal.userId,
            orgId = principal.orgId,
            deviceIdentifier = currentDeviceIdentifier(),
          )
          outboxManager.resumeAfterReauth()
          workerRepository.refreshShiftsAndWorkSites()
          workerRepository.refreshTimesheets()
          principal.email ?: tokens.userEmail
        }
      }.onSuccess { email ->
        pendingPkce = null
        biometricPolicy.onCompanySignInFallbackSucceeded()
        _uiState.update {
          it.copy(
            isBusy = false,
            isAuthenticated = true,
            workerEmail = email,
            biometricGateState = biometricPolicy.state,
            statusMessage = "Signed in and device verified.",
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isBusy = false,
            statusMessage = err.message ?: "Unable to complete sign-in right now.",
          )
        }
      }
    }
  }

  fun refreshWorkerData() {
    viewModelScope.launch {
      _uiState.update { it.copy(isBusy = true, statusMessage = null) }
      val shiftResult = withContext(Dispatchers.IO) { workerRepository.refreshShiftsAndWorkSites() }
      val tsResult = withContext(Dispatchers.IO) { workerRepository.refreshTimesheets() }
      val message = when {
        shiftResult.isSuccess && tsResult.isSuccess -> "Shifts and timesheets updated."
        shiftResult.isFailure -> "Showing shifts saved on this phone."
        else -> "Shifts updated."
      }
      _uiState.update { it.copy(isBusy = false, statusMessage = message) }
    }
  }

  fun claimOpenShift(shiftId: String) {
    viewModelScope.launch {
      _uiState.update { it.copy(isBusy = true, statusMessage = null) }
      val result = withContext(Dispatchers.IO) { workerRepository.claimOpenShift(shiftId) }
      when (result) {
        is ShiftClaimResult.Claimed -> {
          _uiState.update {
            it.copy(
              isBusy = false,
              selectedShiftId = result.shift.shiftId,
              shiftsSubTab = ShiftsSubTab.ASSIGNED,
              statusMessage = "Shift claimed and added to your assigned shifts.",
            )
          }
        }
        is ShiftClaimResult.AlreadyClaimedConflict -> {
          withContext(Dispatchers.IO) { workerRepository.refreshShiftsAndWorkSites() }
          _uiState.update { it.copy(isBusy = false, statusMessage = result.message) }
        }
        is ShiftClaimResult.AuthExpired -> {
          _uiState.update { it.copy(isBusy = false, statusMessage = result.message) }
        }
        is ShiftClaimResult.NetworkError -> {
          _uiState.update { it.copy(isBusy = false, statusMessage = result.message) }
        }
      }
    }
  }

  fun openCheckInForShift(shiftId: String) {
    _uiState.update {
      it.copy(
        selectedShiftId = shiftId,
        activeTab = WorkerTab.CHECK_IN,
        statusMessage = null,
      )
    }
  }

  fun updateLocationPermission(granted: Boolean) {
    _uiState.update { it.copy(hasLocationPermission = granted) }
  }

  fun updateLocation(snapshot: DeviceLocationSnapshot?) {
    _uiState.update { it.copy(currentLocation = snapshot) }
  }

  fun requestBiometricConfirmationForCheckIn(
    shiftId: String,
    eventType: AttendanceEventType,
    exceptionNote: String?,
  ) {
    _uiState.update {
      it.copy(
        pendingBiometricCheckIn = PendingBiometricCheckIn(
          shiftId = shiftId,
          eventType = eventType,
          exceptionNote = exceptionNote,
        ),
        statusMessage = null,
      )
    }
  }

  fun cancelPendingBiometricCheckIn(reason: String? = null) {
    _uiState.update {
      it.copy(
        pendingBiometricCheckIn = null,
        statusMessage = reason,
      )
    }
  }

  fun completeBiometricConfirmedAttendance() {
    val pending = _uiState.value.pendingBiometricCheckIn ?: return
    val loc = _uiState.value.currentLocation
    _uiState.update { it.copy(pendingBiometricCheckIn = null, isBusy = true) }

    viewModelScope.launch {
      runCatching {
        withContext(Dispatchers.IO) {
          outboxManager.recordAttendanceEvent(
            shiftId = pending.shiftId,
            eventType = pending.eventType,
            biometricVerified = true,
            lat = loc?.lat,
            lng = loc?.lng,
            accuracyMeters = loc?.accuracyMeters,
            exceptionNote = pending.exceptionNote,
          )
        }
      }.onSuccess {
        val actionWord = if (pending.eventType == AttendanceEventType.CHECK_IN) "Check-in" else "Check-out"
        _uiState.update {
          it.copy(
            isBusy = false,
            activeTab = WorkerTab.OFFLINE,
            statusMessage = "$actionWord saved on phone and queued for upload.",
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isBusy = false,
            statusMessage = err.message ?: "Unable to save check-in right now.",
          )
        }
      }
    }
  }

  fun retryOutboxSync() {
    viewModelScope.launch {
      _uiState.update { it.copy(isSyncingOutbox = true, statusMessage = null) }
      val outcome = withContext(Dispatchers.IO) { outboxManager.flushOutbox(isOnlineSubmission = false) }
      val message = when (outcome) {
        OutboxFlushResult.NothingPending -> "All check-ins are already synced."
        is OutboxFlushResult.Completed -> {
          when {
            outcome.conflictCount > 0 ->
              "Uploaded. ${outcome.conflictCount} record${if (outcome.conflictCount == 1) "" else "s"} flagged for Site Manager review."
            else -> "All saved check-ins uploaded."
          }
        }
        is OutboxFlushResult.AuthRequired ->
          "Sign in again to upload ${outcome.preservedCount} saved record${if (outcome.preservedCount == 1) "" else "s"}."
        is OutboxFlushResult.RetryableFailure ->
          "Still offline. Your check-ins stay safely saved on this phone."
      }
      _uiState.update { it.copy(isSyncingOutbox = false, statusMessage = message) }
    }
  }

  fun selectEventForSheet(event: PendingAttendanceEventEntity) {
    _uiState.update { it.copy(selectedEventForSheet = event) }
  }

  fun dismissEventSheet() {
    _uiState.update { it.copy(selectedEventForSheet = null) }
  }

  /**
   * Exercises real Android Keystore EC P-256 key generation, encrypted token storage,
   * Room local caching, and BiometricPrompt unlock on-device without requiring a live backend.
   */
  fun initializeOfflineReadyDemoSession(emailInput: String) {
    val email = emailInput.trim().ifEmpty { "mateo.silva@northgate.example" }
    viewModelScope.launch {
      _uiState.update { it.copy(isBusy = true, statusMessage = null) }
      runCatching {
        withContext(Dispatchers.IO) {
          val publicKeyPem = deviceKeySigner.getOrCreatePublicKeyPem(
            DeviceEnrollmentManager.DEFAULT_KEY_ALIAS,
          )
          tokenStore.saveTokens(
            AuthTokens(
              accessToken = "local-verification-session",
              refreshToken = "local-verification-refresh",
              expiresAtEpochSeconds = (System.currentTimeMillis() / 1000L) + 3600L,
              userEmail = email,
            ),
          )
          deviceKeyDao.upsert(
            DeviceKeyRecordEntity(
              deviceId = "01960000-0000-7000-8000-000000000099",
              orgId = "01960000-0000-7000-8000-000000000001",
              userId = "01960000-0000-7000-8000-000000000010",
              deviceIdentifier = currentDeviceIdentifier(),
              keyAlias = DeviceEnrollmentManager.DEFAULT_KEY_ALIAS,
              publicKeyPem = publicKeyPem,
              storageMode = deviceKeySigner.storageMode.value,
              isActive = true,
              enrolledAtIso = Instant.now().toString(),
            ),
          )
          cachedShiftDao.upsertAll(
            listOf(
              CachedShiftEntity(
                shiftId = "01960000-0000-7000-8000-000000000101",
                orgId = "01960000-0000-7000-8000-000000000001",
                clientTenantId = "01960000-0000-7000-8000-000000000020",
                workSiteId = "01960000-0000-7000-8000-000000000030",
                workSiteName = "Northgate Dock A",
                geofenceLat = 37.7749,
                geofenceLng = -122.4194,
                geofenceRadiusMeters = 100.0,
                assignedWorkerId = "01960000-0000-7000-8000-000000000010",
                roleRequired = "Warehouse Associate",
                startsAtIso = "2026-12-30T08:00:00Z",
                endsAtIso = "2026-12-30T16:00:00Z",
                payRateCents = 2450,
                currency = "USD",
                status = "ASSIGNED",
                version = 1,
                cachedAtEpochMs = System.currentTimeMillis(),
              ),
              CachedShiftEntity(
                shiftId = "01960000-0000-7000-8000-000000000102",
                orgId = "01960000-0000-7000-8000-000000000001",
                clientTenantId = "01960000-0000-7000-8000-000000000020",
                workSiteId = "01960000-0000-7000-8000-000000000031",
                workSiteName = "Metro Depot B2",
                geofenceLat = 37.7810,
                geofenceLng = -122.4110,
                geofenceRadiusMeters = 120.0,
                assignedWorkerId = null,
                roleRequired = "Inventory Specialist",
                startsAtIso = "2026-12-31T08:00:00Z",
                endsAtIso = "2026-12-31T16:00:00Z",
                payRateCents = 2600,
                currency = "USD",
                status = "PUBLISHED",
                version = 1,
                cachedAtEpochMs = System.currentTimeMillis(),
              ),
            ),
          )
          cachedTimesheetDao.upsertAll(
            listOf(
              CachedTimesheetEntity(
                timesheetId = "01960000-0000-7000-8000-000000000301",
                shiftId = "01960000-0000-7000-8000-000000000099",
                workSiteId = "01960000-0000-7000-8000-000000000030",
                workSiteName = "Northgate Dock A",
                status = "APPROVED",
                checkInAtIso = "2026-12-28T08:00:00Z",
                checkOutAtIso = "2026-12-28T16:00:00Z",
                scheduledMinutes = 480,
                workedMinutes = 480,
                payableMinutes = 450,
                payableHours = "7.50",
                payRateCents = 2450,
                grossPayCents = 18375,
                currency = "USD",
                resolutionNote = "Verified on site",
                approvedAtIso = "2026-12-28T17:15:00Z",
                cachedAtEpochMs = System.currentTimeMillis(),
              ),
              CachedTimesheetEntity(
                timesheetId = "01960000-0000-7000-8000-000000000302",
                shiftId = "01960000-0000-7000-8000-000000000100",
                workSiteId = "01960000-0000-7000-8000-000000000031",
                workSiteName = "Metro Depot B2",
                status = "PENDING_APPROVAL",
                checkInAtIso = "2026-12-29T08:02:00Z",
                checkOutAtIso = "2026-12-29T16:05:00Z",
                scheduledMinutes = 480,
                workedMinutes = 483,
                payableMinutes = 483,
                payableHours = "8.05",
                payRateCents = 2600,
                grossPayCents = 20930,
                currency = "USD",
                resolutionNote = null,
                approvedAtIso = null,
                cachedAtEpochMs = System.currentTimeMillis(),
              ),
            ),
          )
        }
      }.onSuccess {
        biometricPolicy.lock()
        _uiState.update {
          it.copy(
            isBusy = false,
            isAuthenticated = true,
            workerEmail = email,
            biometricGateState = biometricPolicy.state,
            statusMessage = "Phone ready for offline shifts and verified check-ins.",
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isBusy = false,
            statusMessage = err.message ?: "Unable to prepare offline storage right now.",
          )
        }
      }
    }
  }

  fun onBiometricSucceeded() {
    val next = biometricPolicy.onBiometricSucceeded()
    _uiState.update { it.copy(biometricGateState = next, statusMessage = null) }
  }

  fun onBiometricFailed() {
    val next = biometricPolicy.onBiometricFailed()
    _uiState.update { it.copy(biometricGateState = next) }
  }

  fun onBiometricUnavailable(reason: String) {
    val next = biometricPolicy.onBiometricUnavailable(reason)
    _uiState.update { it.copy(biometricGateState = next) }
  }

  fun onPinFallbackSucceeded() {
    val next = biometricPolicy.onPinFallbackSucceeded()
    _uiState.update { it.copy(biometricGateState = next, statusMessage = null) }
  }

  fun lockApp() {
    val next = biometricPolicy.lock()
    _uiState.update { it.copy(biometricGateState = next) }
  }

  private fun currentDeviceIdentifier(): String =
    "${Build.MANUFACTURER}-${Build.MODEL}".lowercase().replace(" ", "-")

  fun signOut() {
    tokenStore.clearTokens()
    biometricPolicy.lock()
    _uiState.update {
      it.copy(
        isAuthenticated = false,
        workerEmail = null,
        biometricGateState = biometricPolicy.state,
        statusMessage = "Signed out. Offline records remain safely saved on this phone.",
      )
    }
  }

  fun selectTab(tab: WorkerTab) {
    _uiState.update { it.copy(activeTab = tab, statusMessage = null) }
  }

  fun selectShiftsSubTab(subTab: ShiftsSubTab) {
    _uiState.update { it.copy(shiftsSubTab = subTab, statusMessage = null) }
  }

  fun toggleDarkOps() {
    _uiState.update { it.copy(isDarkOps = !it.isDarkOps) }
  }
}
