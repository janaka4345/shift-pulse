package io.shiftpulse.android.security

import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity

/**
 * Pure state machine governing biometric unlock and automatic fallback after two failed reads.
 */
sealed interface BiometricGateState {
  data class Locked(
    val failedAttempts: Int = 0,
    val statusMessage: String? = null,
  ) : BiometricGateState

  data class FallbackRequired(
    val failedAttempts: Int,
    val reason: String,
  ) : BiometricGateState

  data class Unlocked(
    val method: UnlockMethod,
  ) : BiometricGateState
}

enum class UnlockMethod {
  BIOMETRIC,
  DEVICE_PIN,
  COMPANY_SIGN_IN,
}

class BiometricUnlockPolicy(
  private val maxFailedAttempts: Int = DEFAULT_MAX_FAILED_ATTEMPTS,
) {
  var state: BiometricGateState = BiometricGateState.Locked()
    private set

  fun onBiometricSucceeded(): BiometricGateState {
    state = BiometricGateState.Unlocked(UnlockMethod.BIOMETRIC)
    return state
  }

  fun onBiometricFailed(): BiometricGateState {
    val currentFailures = when (val current = state) {
      is BiometricGateState.Locked -> current.failedAttempts + 1
      is BiometricGateState.FallbackRequired -> current.failedAttempts + 1
      is BiometricGateState.Unlocked -> 1
    }
    state = if (currentFailures >= maxFailedAttempts) {
      BiometricGateState.FallbackRequired(
        failedAttempts = currentFailures,
        reason = "Biometric unlock did not match twice. Use your device PIN or Company Sign-In.",
      )
    } else {
      BiometricGateState.Locked(
        failedAttempts = currentFailures,
        statusMessage = "Biometric check did not match. Try again or use your device PIN.",
      )
    }
    return state
  }

  fun onBiometricUnavailable(reason: String): BiometricGateState {
    val currentFailures = (state as? BiometricGateState.Locked)?.failedAttempts ?: 0
    state = BiometricGateState.FallbackRequired(
      failedAttempts = currentFailures,
      reason = reason,
    )
    return state
  }

  fun onPinFallbackSucceeded(): BiometricGateState {
    state = BiometricGateState.Unlocked(UnlockMethod.DEVICE_PIN)
    return state
  }

  fun onCompanySignInFallbackSucceeded(): BiometricGateState {
    state = BiometricGateState.Unlocked(UnlockMethod.COMPANY_SIGN_IN)
    return state
  }

  fun lock(): BiometricGateState {
    state = BiometricGateState.Locked()
    return state
  }

  companion object {
    const val DEFAULT_MAX_FAILED_ATTEMPTS = 2
  }
}

/**
 * Native Android `BiometricPrompt` bridge for biometric confirmation and device-PIN fallback.
 */
object AndroidBiometricLauncher {
  fun canUseBiometrics(activity: FragmentActivity): Boolean {
    val manager = BiometricManager.from(activity)
    return manager.canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) ==
      BiometricManager.BIOMETRIC_SUCCESS
  }

  fun canUseDevicePin(activity: FragmentActivity): Boolean {
    val manager = BiometricManager.from(activity)
    return manager.canAuthenticate(BiometricManager.Authenticators.DEVICE_CREDENTIAL) ==
      BiometricManager.BIOMETRIC_SUCCESS
  }

  fun authenticateBiometric(
    activity: FragmentActivity,
    title: String,
    subtitle: String,
    negativeButtonText: String = "Use Device PIN",
    maxFailedAttempts: Int = BiometricUnlockPolicy.DEFAULT_MAX_FAILED_ATTEMPTS,
    onSuccess: () -> Unit,
    onFailedAttempt: () -> Unit,
    onFallbackRequested: (String) -> Unit,
  ) {
    val executor = ContextCompat.getMainExecutor(activity)
    var failedAttempts = 0
    lateinit var prompt: BiometricPrompt
    prompt = BiometricPrompt(
      activity,
      executor,
      object : BiometricPrompt.AuthenticationCallback() {
        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
          onSuccess()
        }

        override fun onAuthenticationFailed() {
          failedAttempts += 1
          onFailedAttempt()
          if (failedAttempts >= maxFailedAttempts) {
            prompt.cancelAuthentication()
          }
        }

        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
          if (failedAttempts >= maxFailedAttempts) {
            return
          }
          onFallbackRequested(errString.toString())
        }
      },
    )

    val promptInfo = BiometricPrompt.PromptInfo.Builder()
      .setTitle(title)
      .setSubtitle(subtitle)
      .setNegativeButtonText(negativeButtonText)
      .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG)
      .build()

    prompt.authenticate(promptInfo)
  }

  fun authenticateDevicePin(
    activity: FragmentActivity,
    title: String,
    subtitle: String,
    onSuccess: () -> Unit,
    onError: (String) -> Unit,
  ) {
    val executor = ContextCompat.getMainExecutor(activity)
    val prompt = BiometricPrompt(
      activity,
      executor,
      object : BiometricPrompt.AuthenticationCallback() {
        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
          onSuccess()
        }

        override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
          onError(errString.toString())
        }
      },
    )

    val promptInfo = BiometricPrompt.PromptInfo.Builder()
      .setTitle(title)
      .setSubtitle(subtitle)
      .setAllowedAuthenticators(BiometricManager.Authenticators.DEVICE_CREDENTIAL)
      .build()

    prompt.authenticate(promptInfo)
  }
}
