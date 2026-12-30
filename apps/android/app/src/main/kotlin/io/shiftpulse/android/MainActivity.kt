package io.shiftpulse.android

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dagger.hilt.android.AndroidEntryPoint
import io.shiftpulse.android.location.DeviceLocationProvider
import io.shiftpulse.android.security.AndroidBiometricLauncher
import io.shiftpulse.android.security.BiometricGateState
import io.shiftpulse.android.ui.AppShellViewModel
import io.shiftpulse.android.ui.screens.BiometricUnlockScreen
import io.shiftpulse.android.ui.screens.SignInScreen
import io.shiftpulse.android.ui.screens.WorkerShellScreen
import io.shiftpulse.android.ui.theme.ShiftPulseTheme
import io.shiftpulse.contracts.models.AttendanceEventType

@AndroidEntryPoint
class MainActivity : FragmentActivity() {

  private val viewModel: AppShellViewModel by viewModels()

  private val locationPermissionLauncher = registerForActivityResult(
    ActivityResultContracts.RequestMultiplePermissions(),
  ) { grants ->
    val granted = grants[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
      grants[Manifest.permission.ACCESS_COARSE_LOCATION] == true
    viewModel.updateLocationPermission(granted)
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()
    handleAuthRedirectIntent(intent)
    viewModel.updateLocationPermission(DeviceLocationProvider.hasLocationPermission(this))

    setContent {
      val uiState by viewModel.uiState.collectAsStateWithLifecycle()

      // Observe device location whenever the Worker has granted permission and unlocked the app
      LaunchedEffect(uiState.hasLocationPermission, uiState.biometricGateState) {
        if (uiState.hasLocationPermission && uiState.biometricGateState is BiometricGateState.Unlocked) {
          DeviceLocationProvider.observeLocation(this@MainActivity).collect { snapshot ->
            viewModel.updateLocation(snapshot)
          }
        }
      }

      // Prompt biometric confirmation whenever the Worker slides to check in or check out
      val pendingBiometric = uiState.pendingBiometricCheckIn
      LaunchedEffect(pendingBiometric) {
        if (pendingBiometric != null) {
          promptAttendanceBiometricConfirmation(pendingBiometric.eventType)
        }
      }

      ShiftPulseTheme(darkTheme = uiState.isDarkOps) {
        val screenModifier = Modifier
          .fillMaxSize()
          .safeDrawingPadding()

        when {
          !uiState.isAuthenticated -> SignInScreen(
            isBusy = uiState.isBusy,
            statusMessage = uiState.statusMessage,
            showOfflinePreviewButton = BuildConfig.DEBUG,
            onCompanySignIn = { email ->
              val authUrl = viewModel.beginCompanySignIn(email)
              launchCustomTab(authUrl)
            },
            onInitializeOfflinePreview = { email ->
              viewModel.initializeOfflineReadyDemoSession(email)
            },
            modifier = screenModifier,
          )

          uiState.biometricGateState !is BiometricGateState.Unlocked -> BiometricUnlockScreen(
            workerEmail = uiState.workerEmail,
            nextShift = uiState.cachedShifts.firstOrNull(),
            gateState = uiState.biometricGateState,
            onUnlockBiometric = { promptBiometricUnlock() },
            onUseDevicePin = { promptDevicePinFallback() },
            onUseCompanySignIn = {
              val authUrl = viewModel.beginCompanySignIn(uiState.workerEmail)
              launchCustomTab(authUrl)
            },
            modifier = screenModifier,
          )

          else -> WorkerShellScreen(
            uiState = uiState,
            onSelectTab = viewModel::selectTab,
            onSelectShiftsSubTab = viewModel::selectShiftsSubTab,
            onRefreshWorkerData = viewModel::refreshWorkerData,
            onOpenCheckInForShift = viewModel::openCheckInForShift,
            onClaimOpenShift = viewModel::claimOpenShift,
            onRequestLocationPermission = { requestLocationPermissions() },
            onSlideCheckInConfirmed = viewModel::requestBiometricConfirmationForCheckIn,
            onRetryOutboxSync = viewModel::retryOutboxSync,
            onSignInToResumeSync = {
              val authUrl = viewModel.beginCompanySignIn(uiState.workerEmail)
              launchCustomTab(authUrl)
            },
            onSelectOutboxEvent = viewModel::selectEventForSheet,
            onDismissOutboxEventSheet = viewModel::dismissEventSheet,
            onToggleDarkOps = viewModel::toggleDarkOps,
            onLockApp = viewModel::lockApp,
            onSignOut = viewModel::signOut,
            modifier = screenModifier,
          )
        }
      }
    }
  }

  override fun onNewIntent(intent: Intent) {
    super.onNewIntent(intent)
    handleAuthRedirectIntent(intent)
  }

  private fun handleAuthRedirectIntent(intent: Intent?) {
    val data: Uri = intent?.data ?: return
    if (data.scheme == "shiftpulse" && data.host == "auth") {
      val params = data.queryParameterNames.associateWith { name -> data.getQueryParameter(name) }
      viewModel.handleAuthCallback(params)
    }
  }

  private fun launchCustomTab(url: String) {
    val customTabsIntent = CustomTabsIntent.Builder().build()
    customTabsIntent.launchUrl(this, Uri.parse(url))
  }

  private fun requestLocationPermissions() {
    locationPermissionLauncher.launch(
      arrayOf(
        Manifest.permission.ACCESS_FINE_LOCATION,
        Manifest.permission.ACCESS_COARSE_LOCATION,
      ),
    )
  }

  private fun promptAttendanceBiometricConfirmation(eventType: AttendanceEventType) {
    val title = if (eventType == AttendanceEventType.CHECK_IN) "Confirm Check-In" else "Confirm Check-Out"
    val subtitle = "Verify your identity to sign and save this record"

    val launchPinOrCancel: (String) -> Unit = { fallbackReason ->
      if (AndroidBiometricLauncher.canUseDevicePin(this)) {
        AndroidBiometricLauncher.authenticateDevicePin(
          activity = this,
          title = title,
          subtitle = "Enter your phone PIN or pattern to confirm",
          onSuccess = { viewModel.completeBiometricConfirmedAttendance() },
          onError = { pinErr -> viewModel.cancelPendingBiometricCheckIn(pinErr) },
        )
      } else {
        viewModel.cancelPendingBiometricCheckIn(fallbackReason)
      }
    }

    when {
      AndroidBiometricLauncher.canUseBiometrics(this) -> {
        var failedAttempts = 0
        AndroidBiometricLauncher.authenticateBiometric(
          activity = this,
          title = title,
          subtitle = subtitle,
          onSuccess = { viewModel.completeBiometricConfirmedAttendance() },
          onFailedAttempt = {
            failedAttempts += 1
            if (failedAttempts >= 2) {
              launchPinOrCancel("Biometric check did not match. Confirm with your device PIN.")
            }
          },
          onFallbackRequested = { reason -> launchPinOrCancel(reason) },
        )
      }

      AndroidBiometricLauncher.canUseDevicePin(this) -> {
        AndroidBiometricLauncher.authenticateDevicePin(
          activity = this,
          title = title,
          subtitle = "Enter your phone PIN or pattern to confirm",
          onSuccess = { viewModel.completeBiometricConfirmedAttendance() },
          onError = { err -> viewModel.cancelPendingBiometricCheckIn(err) },
        )
      }

      BuildConfig.DEBUG -> {
        // Allows local verification on unlocked test devices without a configured screen lock
        viewModel.completeBiometricConfirmedAttendance()
      }

      else -> {
        viewModel.cancelPendingBiometricCheckIn(
          "Set up biometric unlock or a phone PIN in Settings to record verified check-ins.",
        )
      }
    }
  }

  private fun promptBiometricUnlock() {
    if (!AndroidBiometricLauncher.canUseBiometrics(this)) {
      viewModel.onBiometricUnavailable(
        "Biometric unlock is not set up on this phone. Use your device PIN or Company Sign-In.",
      )
      return
    }
    AndroidBiometricLauncher.authenticateBiometric(
      activity = this,
      title = "Unlock ShiftPulse",
      subtitle = "Confirm your identity to access shifts and check in",
      onSuccess = { viewModel.onBiometricSucceeded() },
      onFailedAttempt = { viewModel.onBiometricFailed() },
      onFallbackRequested = { reason -> viewModel.onBiometricUnavailable(reason) },
    )
  }

  private fun promptDevicePinFallback() {
    if (!AndroidBiometricLauncher.canUseDevicePin(this)) {
      viewModel.onBiometricUnavailable(
        "No phone PIN is set up on this device. Use Company Sign-In to unlock.",
      )
      return
    }
    AndroidBiometricLauncher.authenticateDevicePin(
      activity = this,
      title = "Unlock with Device PIN",
      subtitle = "Enter your phone PIN or pattern to continue",
      onSuccess = { viewModel.onPinFallbackSucceeded() },
      onError = { reason -> viewModel.onBiometricUnavailable(reason) },
    )
  }
}
