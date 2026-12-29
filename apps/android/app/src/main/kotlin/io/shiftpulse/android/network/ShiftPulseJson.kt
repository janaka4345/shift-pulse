@file:OptIn(kotlinx.serialization.ExperimentalSerializationApi::class)

package io.shiftpulse.android.network

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KSerializer
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonEncoder
import kotlinx.serialization.json.JsonUnquotedLiteral
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.modules.SerializersModule
import kotlinx.serialization.modules.contextual
import java.math.BigDecimal
import java.util.UUID

object UuidAsStringSerializer : KSerializer<UUID> {
  override val descriptor: SerialDescriptor =
    PrimitiveSerialDescriptor("io.shiftpulse.UUID", PrimitiveKind.STRING)

  override fun serialize(encoder: Encoder, value: UUID) {
    encoder.encodeString(value.toString())
  }

  override fun deserialize(decoder: Decoder): UUID = UUID.fromString(decoder.decodeString())
}

object BigDecimalAsNumberSerializer : KSerializer<BigDecimal> {
  override val descriptor: SerialDescriptor =
    PrimitiveSerialDescriptor("io.shiftpulse.BigDecimal", PrimitiveKind.DOUBLE)

  override fun serialize(encoder: Encoder, value: BigDecimal) {
    if (encoder is JsonEncoder) {
      encoder.encodeJsonElement(JsonUnquotedLiteral(value.toPlainString()))
    } else {
      encoder.encodeDouble(value.toDouble())
    }
  }

  override fun deserialize(decoder: Decoder): BigDecimal {
    return if (decoder is JsonDecoder) {
      BigDecimal(decoder.decodeJsonElement().jsonPrimitive.content)
    } else {
      BigDecimal.valueOf(decoder.decodeDouble())
    }
  }
}

val ShiftPulseSerializersModule = SerializersModule {
  contextual(UuidAsStringSerializer)
  contextual(BigDecimalAsNumberSerializer)
}

val ShiftPulseJson: Json = Json {
  ignoreUnknownKeys = true
  encodeDefaults = true
  explicitNulls = false
  serializersModule = ShiftPulseSerializersModule
}
