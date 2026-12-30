import BackgroundTasks
import Foundation
import Network

/// `BGTaskScheduler` background sync coordinator for flushing queued offline attendance events.
public final class BGTaskSchedulerOutboxScheduler: OutboxSyncScheduling, @unchecked Sendable {
    public static let taskIdentifier = "io.shiftpulse.worker.sync-outbox"

    private let lock = NSLock()
    private var isRegistered = false

    public init() {}

    public func register(flushHandler: @escaping @Sendable () async -> Bool) {
        lock.lock()
        let alreadyRegistered = isRegistered
        isRegistered = true
        lock.unlock()

        guard !alreadyRegistered else { return }

        BGTaskScheduler.shared.register(
            forTaskWithIdentifier: Self.taskIdentifier,
            using: nil
        ) { [weak self] task in
            guard let refreshTask = task as? BGAppRefreshTask else {
                task.setTaskCompleted(success: false)
                return
            }
            self?.handleAppRefresh(task: refreshTask, flushHandler: flushHandler)
        }
    }

    public func scheduleBackgroundSync() {
        let request = BGAppRefreshTaskRequest(identifier: Self.taskIdentifier)
        request.earliestBeginDate = Date(timeIntervalSinceNow: 60)
        try? BGTaskScheduler.shared.submit(request)
    }

    private func handleAppRefresh(
        task: BGAppRefreshTask,
        flushHandler: @escaping @Sendable () async -> Bool
    ) {
        let completionLock = NSLock()
        var completed = false
        let finishOnce: @Sendable (Bool) -> Void = { success in
            completionLock.lock()
            let shouldFinish = !completed
            completed = true
            completionLock.unlock()
            if shouldFinish {
                task.setTaskCompleted(success: success)
            }
        }

        let work = Task {
            let success = await flushHandler()
            finishOnce(success)
            if !success {
                scheduleBackgroundSync()
            }
        }
        task.expirationHandler = {
            work.cancel()
            finishOnce(false)
        }
    }
}

/// Observes foreground network path transitions (`NWPathMonitor`) and triggers an outbox flush
/// whenever connectivity is restored.
public final class ConnectivitySyncMonitor {
    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "io.shiftpulse.worker.connectivity-monitor")
    private let lock = NSLock()
    private var isStarted = false
    private var wasSatisfied = false

    public init() {}

    public func start(onConnectivityRestored: @escaping @MainActor () -> Void) {
        lock.lock()
        let alreadyStarted = isStarted
        isStarted = true
        lock.unlock()

        guard !alreadyStarted else { return }

        monitor.pathUpdateHandler = { [weak self] path in
            guard let self else { return }
            let isSatisfied = path.status == .satisfied
            let transitionedOnline = isSatisfied && !self.wasSatisfied
            self.wasSatisfied = isSatisfied

            if transitionedOnline {
                Task { @MainActor in
                    onConnectivityRestored()
                }
            }
        }
        monitor.start(queue: queue)
    }

    public func stop() {
        monitor.cancel()
    }

    deinit {
        monitor.cancel()
    }
}
