import SwiftData
import SwiftUI

@main
public struct ShiftPulseApp: App {
    private let modelContainer: ModelContainer
    @State private var viewModel: AppShellViewModel

    public init() {
        let container: ModelContainer
        do {
            container = try ShiftPulseModelContainerFactory.makeContainer(inMemory: false)
        } catch {
            container = try! ShiftPulseModelContainerFactory.makeContainer(inMemory: true)
        }
        self.modelContainer = container

        let tokenStore = KeychainTokenStore()
        let pkceConfig = WorkOsPkceConfig.default
        let authClient = WorkOsAuthClient(config: pkceConfig)
        let apiBaseURL = URL(string: "https://shift-pulse-dev.orynlabs.site")!
        let api = URLSessionShiftPulseApi(baseURL: apiBaseURL, tokenStore: tokenStore)
        let signer = SecureEnclaveDeviceKeySigner()
        let localStore = ShiftPulseLocalStore(context: container.mainContext)
        let enrollmentManager = DeviceEnrollmentManager(
            api: api,
            deviceKeySigner: signer,
            localStore: localStore
        )
        let biometricAuthenticator = LocalAuthenticationAuthenticator()

        _viewModel = State(
            initialValue: AppShellViewModel(
                pkceConfig: pkceConfig,
                tokenStore: tokenStore,
                authClient: authClient,
                api: api,
                deviceKeySigner: signer,
                enrollmentManager: enrollmentManager,
                biometricAuthenticator: biometricAuthenticator,
                localStore: localStore
            )
        )
    }

    public var body: some Scene {
        WindowGroup {
            RootContentView(viewModel: viewModel)
        }
        .modelContainer(modelContainer)
    }
}
