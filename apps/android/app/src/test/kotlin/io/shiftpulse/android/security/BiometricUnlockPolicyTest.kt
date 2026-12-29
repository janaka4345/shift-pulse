package io.shiftpulse.android.security

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BiometricUnlockPolicyTest {

  @Test
  fun `falls back cleanly to PIN or company sign-in after two failed biometric attempts`() {
    val policy = BiometricUnlockPolicy()
    assertTrue(policy.state is BiometricGateState.Locked)

    val firstFailure = policy.onBiometricFailed()
    assertTrue(firstFailure is BiometricGateState.Locked)
    assertEquals(1, (firstFailure as BiometricGateState.Locked).failedAttempts)

    val secondFailure = policy.onBiometricFailed()
    assertTrue(secondFailure is BiometricGateState.FallbackRequired)
    assertEquals(2, (secondFailure as BiometricGateState.FallbackRequired).failedAttempts)

    val unlockedWithPin = policy.onPinFallbackSucceeded()
    assertEquals(BiometricGateState.Unlocked(UnlockMethod.DEVICE_PIN), unlockedWithPin)
  }

  @Test
  fun `biometric success unlocks immediately and lock resets failure counter`() {
    val policy = BiometricUnlockPolicy()
    policy.onBiometricFailed()

    val unlocked = policy.onBiometricSucceeded()
    assertEquals(BiometricGateState.Unlocked(UnlockMethod.BIOMETRIC), unlocked)

    val relocked = policy.lock()
    assertEquals(BiometricGateState.Locked(failedAttempts = 0), relocked)
  }

  @Test
  fun `company sign-in fallback unlocks from fallback required state`() {
    val policy = BiometricUnlockPolicy()
    policy.onBiometricUnavailable("No biometric sensor enrolled on this device.")
    assertTrue(policy.state is BiometricGateState.FallbackRequired)

    val unlocked = policy.onCompanySignInFallbackSucceeded()
    assertEquals(BiometricGateState.Unlocked(UnlockMethod.COMPANY_SIGN_IN), unlocked)
  }
}
