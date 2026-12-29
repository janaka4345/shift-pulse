import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
  alias(libs.plugins.kotlin.jvm)
  alias(libs.plugins.kotlin.serialization)
}

java {
  sourceCompatibility = JavaVersion.VERSION_17
  targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
  compilerOptions {
    jvmTarget.set(JvmTarget.JVM_17)
  }
}

sourceSets {
  main {
    kotlin.srcDir("../../../contracts/generated/kotlin/src/main/kotlin")
  }
}

dependencies {
  api(libs.kotlinx.serialization.json)
}
