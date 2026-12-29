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
        let configuredClientId = (Bundle.main.object(forInfoDictionaryKey: "WORKOS_CLIENT_ID") as? String)
            .flatMap { $0.isEmpty ? nil : $0 } ?? WorkOsPkceConfig.default.clientId
        let pkceConfig = WorkOsPkceConfig(
            authorizeBaseURL: WorkOsPkceConfig.default.authorizeBaseURL,
            tokenURL: WorkOsPkceConfig.default.tokenURL,
            clientId: configuredClientId,
            redirectURI: WorkOsPkceConfig.default.redirectURI
        )
        let authClient = WorkOsAuthClient(config: pkceConfig)
        let configuredApiBase = (Bundle.main.object(forInfoDictionaryKey: "SHIFTPULSE_API_BASE_URL") as? String)
            .flatMap(URL.init(string:)) ?? URL(string: "https://shift-pulse-dev.orynlabs.site")!
        let api = URLSessionShiftPulseApi(baseURL: configuredApiBase, tokenStore: tokenStore)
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
