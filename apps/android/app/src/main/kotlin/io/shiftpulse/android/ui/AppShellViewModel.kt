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
import io.shiftpulse.android.data.local.CachedShiftDao
import io.shiftpulse.android.data.local.CachedShiftEntity
import io.shiftpulse.android.data.local.DeviceKeyDao
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.data.local.PendingAttendanceEventDao
import io.shiftpulse.android.data.local.PendingAttendanceEventEntity
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.android.security.BiometricGateState
import io.shiftpulse.android.security.BiometricUnlockPolicy
import io.shiftpulse.android.security.DeviceEnrollmentManager
import io.shiftpulse.android.security.DeviceKeySigner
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

data class AppShellUiState(
  val isDarkOps: Boolean = false,
  val isAuthenticated: Boolean = false,
  val isBusy: Boolean = false,
  val workerEmail: String? = null,
  val biometricGateState: BiometricGateState = BiometricGateState.Locked(),
  val activeDeviceKey: DeviceKeyRecordEntity? = null,
  val cachedShifts: List<CachedShiftEntity> = emptyList(),
  val pendingEvents: List<PendingAttendanceEventEntity> = emptyList(),
  val activeTab: WorkerTab = WorkerTab.SHIFTS,
  val statusMessage: String? = null,
)

@HiltViewModel
class AppShellViewModel @Inject constructor(
  private val pkceConfig: WorkOsPkceConfig,
  private val tokenStore: TokenStore,
  private val authClient: WorkOsAuthClient,
  private val api: ShiftPulseApi,
  private val deviceKeySigner: DeviceKeySigner,
  private val deviceEnrollmentManager: DeviceEnrollmentManager,
  private val cachedShiftDao: CachedShiftDao,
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
        deviceKeyDao.observeActive(),
        pendingAttendanceEventDao.observeAll(),
      ) { shifts, deviceKey, events ->
        Triple(shifts, deviceKey, events)
      }.collect { (shifts, deviceKey, events) ->
        _uiState.update {
          it.copy(
            cachedShifts = shifts,
            activeDeviceKey = deviceKey,
            pendingEvents = events,
          )
        }
      }
    }
  }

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
        val tokens = authClient.exchangeAuthorizationCode(code, expected.codeVerifier)
        tokenStore.saveTokens(tokens)
        val principal = api.getCurrentPrincipal()
        val deviceIdentifier = "${Build.MANUFACTURER}-${Build.MODEL}".lowercase().replace(" ", "-")
        deviceEnrollmentManager.ensureDeviceEnrolled(
          userId = principal.userId,
          orgId = principal.orgId,
          deviceIdentifier = deviceIdentifier,
        )
        principal.email ?: tokens.userEmail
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
              deviceIdentifier = "${Build.MANUFACTURER}-${Build.MODEL}".lowercase().replace(" ", "-"),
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
                startsAtIso = "08:00",
                endsAtIso = "16:00",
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
                assignedWorkerId = "01960000-0000-7000-8000-000000000010",
                roleRequired = "Inventory Specialist",
                startsAtIso = "08:00",
                endsAtIso = "16:00",
                payRateCents = 2600,
                currency = "USD",
                status = "PUBLISHED",
                version = 1,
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
            statusMessage = "Device key enrolled and offline shift cache ready.",
          )
        }
      }.onFailure { err ->
        _uiState.update {
          it.copy(
            isBusy = false,
            statusMessage = err.message ?: "Unable to initialize local security storage.",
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

  fun onCompanySignInFallback() {
    val next = biometricPolicy.onCompanySignInFallbackSucceeded()
    _uiState.update { it.copy(biometricGateState = next, statusMessage = null) }
  }

  fun lockApp() {
    val next = biometricPolicy.lock()
    _uiState.update { it.copy(biometricGateState = next) }
  }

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
    _uiState.update { it.copy(activeTab = tab) }
  }

  fun toggleDarkOps() {
    _uiState.update { it.copy(isDarkOps = !it.isDarkOps) }
  }
}
