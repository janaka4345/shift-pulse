package io.shiftpulse.android.di

import android.content.Context
import androidx.room.Room
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import io.shiftpulse.android.BuildConfig
import io.shiftpulse.android.auth.AndroidKeystoreTokenStore
import io.shiftpulse.android.auth.TokenStore
import io.shiftpulse.android.auth.WorkOsAuthClient
import io.shiftpulse.android.auth.WorkOsPkceConfig
import io.shiftpulse.android.data.WorkerRepository
import io.shiftpulse.android.data.local.CachedShiftDao
import io.shiftpulse.android.data.local.CachedTimesheetDao
import io.shiftpulse.android.data.local.DatabasePassphraseProvider
import io.shiftpulse.android.data.local.DeviceKeyDao
import io.shiftpulse.android.data.local.PendingAttendanceEventDao
import io.shiftpulse.android.data.local.ShiftPulseDatabase
import io.shiftpulse.android.data.sync.AttendanceOutboxManager
import io.shiftpulse.android.data.sync.OutboxSyncScheduler
import io.shiftpulse.android.data.sync.WorkManagerOutboxScheduler
import io.shiftpulse.android.network.ShiftPulseApi
import io.shiftpulse.android.network.ShiftPulseNetworkFactory
import io.shiftpulse.android.security.AndroidKeystoreDeviceKeySigner
import io.shiftpulse.android.security.DeviceEnrollmentManager
import io.shiftpulse.android.security.DeviceKeySigner
import okhttp3.OkHttpClient
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

  @Provides
  @Singleton
  fun provideWorkOsPkceConfig(): WorkOsPkceConfig = WorkOsPkceConfig(
    authorizeBaseUrl = BuildConfig.WORKOS_AUTH_BASE_URL,
    tokenUrl = BuildConfig.WORKOS_TOKEN_URL,
    clientId = BuildConfig.WORKOS_CLIENT_ID,
    redirectUri = BuildConfig.WORKOS_REDIRECT_URI,
  )

  @Provides
  @Singleton
  fun provideTokenStore(@ApplicationContext context: Context): TokenStore =
    AndroidKeystoreTokenStore(context)

  @Provides
  @Singleton
  fun provideOkHttpClient(tokenStore: TokenStore): OkHttpClient =
    ShiftPulseNetworkFactory.createOkHttpClient(tokenStore)

  @Provides
  @Singleton
  fun provideShiftPulseApi(okHttpClient: OkHttpClient): ShiftPulseApi =
    ShiftPulseNetworkFactory.createApi(BuildConfig.API_BASE_URL, okHttpClient)

  @Provides
  @Singleton
  fun provideWorkOsAuthClient(
    config: WorkOsPkceConfig,
    okHttpClient: OkHttpClient,
  ): WorkOsAuthClient = WorkOsAuthClient(config, okHttpClient)

  @Provides
  @Singleton
  fun provideDeviceKeySigner(): DeviceKeySigner = AndroidKeystoreDeviceKeySigner()

  @Provides
  @Singleton
  fun provideDatabase(@ApplicationContext context: Context): ShiftPulseDatabase {
    System.loadLibrary("sqlcipher")
    val passphrase = DatabasePassphraseProvider(context).getOrCreatePassphrase()
    val factory = net.zetetic.database.sqlcipher.SupportOpenHelperFactory(passphrase)
    return Room.databaseBuilder(context, ShiftPulseDatabase::class.java, "shiftpulse_worker_enc.db")
      .openHelperFactory(factory)
      .addMigrations(ShiftPulseDatabase.MIGRATION_1_2)
      .build()
  }

  @Provides
  fun provideCachedShiftDao(db: ShiftPulseDatabase): CachedShiftDao = db.cachedShiftDao()

  @Provides
  fun provideCachedTimesheetDao(db: ShiftPulseDatabase): CachedTimesheetDao =
    db.cachedTimesheetDao()

  @Provides
  fun provideDeviceKeyDao(db: ShiftPulseDatabase): DeviceKeyDao = db.deviceKeyDao()

  @Provides
  fun providePendingAttendanceEventDao(db: ShiftPulseDatabase): PendingAttendanceEventDao =
    db.pendingAttendanceEventDao()

  @Provides
  @Singleton
  fun provideWorkerRepository(
    api: ShiftPulseApi,
    cachedShiftDao: CachedShiftDao,
    cachedTimesheetDao: CachedTimesheetDao,
  ): WorkerRepository = WorkerRepository(api, cachedShiftDao, cachedTimesheetDao)

  @Provides
  @Singleton
  fun provideOutboxSyncScheduler(@ApplicationContext context: Context): OutboxSyncScheduler =
    WorkManagerOutboxScheduler(context)

  @Provides
  @Singleton
  fun provideAttendanceOutboxManager(
    api: ShiftPulseApi,
    authClient: WorkOsAuthClient,
    tokenStore: TokenStore,
    deviceKeySigner: DeviceKeySigner,
    deviceKeyDao: DeviceKeyDao,
    cachedShiftDao: CachedShiftDao,
    pendingAttendanceEventDao: PendingAttendanceEventDao,
    scheduler: OutboxSyncScheduler,
  ): AttendanceOutboxManager = AttendanceOutboxManager(
    api = api,
    authClient = authClient,
    tokenStore = tokenStore,
    deviceKeySigner = deviceKeySigner,
    deviceKeyDao = deviceKeyDao,
    cachedShiftDao = cachedShiftDao,
    outboxDao = pendingAttendanceEventDao,
    scheduler = scheduler,
  )

  @Provides
  @Singleton
  fun provideDeviceEnrollmentManager(
    api: ShiftPulseApi,
    signer: DeviceKeySigner,
    deviceKeyDao: DeviceKeyDao,
  ): DeviceEnrollmentManager = DeviceEnrollmentManager(api, signer, deviceKeyDao)
}
