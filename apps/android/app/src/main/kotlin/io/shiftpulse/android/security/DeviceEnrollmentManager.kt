package io.shiftpulse.android.security

import io.shiftpulse.android.data.local.DeviceKeyDao
import io.shiftpulse.android.data.local.DeviceKeyRecordEntity
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.contracts.models.DeviceRegisterRequest
import java.util.UUID

class DeviceEnrollmentManager(
  private val api: ShiftPulseApi,
  private val deviceKeySigner: DeviceKeySigner,
  private val deviceKeyDao: DeviceKeyDao,
) {
  /**
   * Ensures the signed-in Worker has a non-exportable EC P-256 key enrolled with `POST /api/v1/devices`
   * and cached in Room as [DeviceKeyRecordEntity].
   */
  suspend fun ensureDeviceEnrolled(
    userId: UUID,
    orgId: UUID,
    deviceIdentifier: String,
    keyAlias: String = DEFAULT_KEY_ALIAS,
  ): DeviceKeyRecordEntity {
    val existing = deviceKeyDao.findActiveForUser(userId.toString(), orgId.toString())
    if (existing != null && deviceKeySigner.hasKey(existing.keyAlias)) {
      return existing
    }

    val publicKeyPem = deviceKeySigner.getOrCreatePublicKeyPem(keyAlias)
    val response = api.registerDevice(
      DeviceRegisterRequest(
        deviceIdentifier = deviceIdentifier,
        platform = PLATFORM_ANDROID,
        publicKeyPem = publicKeyPem,
        storageMode = deviceKeySigner.storageMode,
      ),
    )

    val record = DeviceKeyRecordEntity(
      deviceId = response.id.toString(),
      orgId = response.orgId.toString(),
      userId = response.userId.toString(),
      deviceIdentifier = response.deviceIdentifier,
      keyAlias = keyAlias,
      publicKeyPem = publicKeyPem,
      storageMode = response.storageMode.value,
      isActive = response.isActive,
      enrolledAtIso = response.enrolledAt,
    )
    deviceKeyDao.deactivateAllForUser(userId.toString())
    deviceKeyDao.upsert(record)
    return record
  }

  companion object {
    const val DEFAULT_KEY_ALIAS = "shiftpulse_worker_ec_p256_v1"
    const val PLATFORM_ANDROID = "android"
  }
}
