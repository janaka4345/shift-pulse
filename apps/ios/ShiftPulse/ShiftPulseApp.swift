import SwiftData
import SwiftUI

@main
public struct ShiftPulseApp: App {
    @Environment(\.scenePhase) private var scenePhase
    private let modelContainer: ModelContainer
    private let backgroundScheduler: BGTaskSchedulerOutboxScheduler
    private let connectivityMonitor: ConnectivitySyncMonitor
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
        let workerRepository = WorkerRepository(api: api, localStore: localStore)
        let scheduler = BGTaskSchedulerOutboxScheduler()
        let outboxManager = AttendanceOutboxManager(
            api: api,
            authClient: authClient,
            tokenStore: tokenStore,
            deviceKeySigner: signer,
            localStore: localStore,
            scheduler: scheduler
        )
        let locationProvider = CoreLocationDeviceProvider()

        self.backgroundScheduler = scheduler
        self.connectivityMonitor = ConnectivitySyncMonitor()

        let shellViewModel = AppShellViewModel(
            pkceConfig: pkceConfig,
            tokenStore: tokenStore,
            authClient: authClient,
            api: api,
            deviceKeySigner: signer,
            enrollmentManager: enrollmentManager,
            biometricAuthenticator: biometricAuthenticator,
            localStore: localStore,
            workerRepository: workerRepository,
            outboxManager: outboxManager,
            syncScheduler: scheduler,
            locationProvider: locationProvider
        )
        _viewModel = State(initialValue: shellViewModel)

        scheduler.register {
            let outcome = await outboxManager.flushOutbox(isOnlineSubmission: false)
            await MainActor.run {
                shellViewModel.reloadLocalCache()
            }
            switch outcome {
            case .nothingPending, .completed, .authRequired:
                return true
            case .retryableFailure:
                return false
            }
        }
    }

    public var body: some Scene {
        WindowGroup {
            RootContentView(viewModel: viewModel)
                .onAppear {
                    connectivityMonitor.start {
                        Task { await viewModel.handleConnectivityRestored() }
                    }
                }
                .onChange(of: scenePhase) { _, newPhase in
                    if newPhase == .active {
                        Task { await viewModel.handleConnectivityRestored() }
                    }
                }
        }
        .modelContainer(modelContainer)
    }
}
