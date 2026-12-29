package io.shiftpulse.android.network

import io.shiftpulse.android.auth.TokenStore
import io.shiftpulse.contracts.models.AttendanceSyncBatchRequest
import io.shiftpulse.contracts.models.AttendanceSyncBatchResponse
import io.shiftpulse.contracts.models.CurrentPrincipalResponse
import io.shiftpulse.contracts.models.DeviceRegisterRequest
import io.shiftpulse.contracts.models.DeviceResponse
import io.shiftpulse.contracts.models.HealthResponse
import io.shiftpulse.contracts.models.ShiftListResponse
import io.shiftpulse.contracts.models.ShiftResponse
import io.shiftpulse.contracts.models.TimesheetListResponse
import io.shiftpulse.contracts.models.WorkSiteListResponse
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Response
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import java.util.concurrent.TimeUnit

interface ShiftPulseApi {
  @GET("api/health")
  suspend fun getHealth(): HealthResponse

  @GET("api/v1/auth/me")
  suspend fun getCurrentPrincipal(): CurrentPrincipalResponse

  @POST("api/v1/devices")
  suspend fun registerDevice(@Body request: DeviceRegisterRequest): DeviceResponse

  @GET("api/v1/shifts")
  suspend fun listShifts(): ShiftListResponse

  @POST("api/v1/shifts/{shift_id}/claim")
  suspend fun claimShift(@Path("shift_id") shiftId: String): ShiftResponse

  @GET("api/v1/work-sites")
  suspend fun listWorkSites(): WorkSiteListResponse

  @GET("api/v1/timesheets")
  suspend fun listTimesheets(): TimesheetListResponse

  @POST("api/v1/sync/attendance")
  suspend fun syncAttendance(
    @Body request: AttendanceSyncBatchRequest,
  ): AttendanceSyncBatchResponse
}

class BearerAuthInterceptor(
  private val tokenStore: TokenStore,
) : Interceptor {
  override fun intercept(chain: Interceptor.Chain): Response {
    val accessToken = tokenStore.readTokens()?.accessToken
    val request = if (accessToken.isNullOrBlank()) {
      chain.request()
    } else {
      chain.request().newBuilder()
        .header("Authorization", "Bearer $accessToken")
        .build()
    }
    return chain.proceed(request)
  }
}

object ShiftPulseNetworkFactory {
  fun createOkHttpClient(tokenStore: TokenStore): OkHttpClient =
    OkHttpClient.Builder()
      .addInterceptor(BearerAuthInterceptor(tokenStore))
      .connectTimeout(15, TimeUnit.SECONDS)
      .readTimeout(20, TimeUnit.SECONDS)
      .writeTimeout(20, TimeUnit.SECONDS)
      .build()

  fun createApi(baseUrl: String, okHttpClient: OkHttpClient): ShiftPulseApi {
    val normalizedBaseUrl = if (baseUrl.endsWith("/")) baseUrl else "$baseUrl/"
    val contentType = "application/json".toMediaType()
    return Retrofit.Builder()
      .baseUrl(normalizedBaseUrl)
      .client(okHttpClient)
      .addConverterFactory(ShiftPulseJson.asConverterFactory(contentType))
      .build()
      .create(ShiftPulseApi::class.java)
  }
}
