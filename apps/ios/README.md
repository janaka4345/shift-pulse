# ShiftPulse iOS Worker App

Native Swift + SwiftUI (`@Observable` MVVM/UDF) Worker app implementing the UI/UX v2 Cyan Ops design system, WorkOS PKCE auth with iOS Keychain token storage, non-exportable Secure Enclave EC P-256 device enrollment (`POST /api/v1/devices`), `LocalAuthentication` (Face ID / Touch ID with 2-strike fallback to iPhone Passcode or Company Sign-In), and SwiftData offline storage (`CachedShift`, `DeviceKeyRecord`, `PendingAttendanceEvent`).

## Project Generation & CI Build (`macos-15`)

The Xcode project is generated deterministically from [project.yml](project.yml) via XcodeGen and consumes the OpenAPI-generated Swift `Codable` DTOs directly from `../../contracts/generated/swift/ShiftPulseContracts/Classes/OpenAPIs/Models`:

```bash
cd apps/ios
xcodegen generate --spec project.yml
```

GitHub Actions (`macos-15`) runs Swift Testing + XCTest with in-memory SwiftData and `MockURLProtocol` (`CODE_SIGNING_ALLOWED=NO`), builds `ShiftPulse.app` for `iphoneos`, packages `Payload/ShiftPulse.app` into `ShiftPulse-unsigned.ipa`, and uploads it as the `shiftpulse-ios-unsigned-ipa` workflow artifact.

## Sideloading on iPhone from Windows 11

1. Download `shiftpulse-ios-unsigned-ipa` from the GitHub Actions run.
2. Unzip `ShiftPulse-unsigned.ipa`.
3. Sideload onto your iPhone using Sideloadly or AltStore with your free Apple ID.
