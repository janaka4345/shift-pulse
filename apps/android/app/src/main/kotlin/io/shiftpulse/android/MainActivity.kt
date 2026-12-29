package io.shiftpulse.android

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import dagger.hilt.android.AndroidEntryPoint
import io.shiftpulse.android.security.AndroidBiometricLauncher
import io.shiftpulse.android.security.BiometricGateState
import io.shiftpulse.android.ui.AppShellViewModel
import io.shiftpulse.android.ui.screens.BiometricUnlockScreen
import io.shiftpulse.android.ui.screens.SignInScreen
import io.shiftpulse.android.ui.screens.WorkerShellScreen
import io.shiftpulse.android.ui.theme.ShiftPulseTheme

@AndroidEntryPoint
class MainActivity : FragmentActivity() {

  private val viewModel: AppShellViewModel by viewModels()

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()
    handleAuthRedirectIntent(intent)

    setContent {
      val uiState by viewModel.uiState.collectAsStateWithLifecycle()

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
