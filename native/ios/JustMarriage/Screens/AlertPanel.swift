import SwiftUI

@MainActor
struct AlertPanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    @Environment(\.scenePhase) private var phase
    @State private var choice: ReviewAlerts?
    @State private var failed = false
    @State private var work: Task<Void, Never>?

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            Text(copy.alertsHeading).font(JMFont.sans(20, .bold))
            if failed { Text(copy.alertsError) }
            if let choice {
                Text(choice.enabled ? copy.alertsOn : copy.alertsOff)
                if choice.enabled {
                    Button(copy.alertsDisable) { request(choice) }.frame(minHeight: 44)
                }
            }
            Button(copy.alertsCheck) { request() }.frame(minHeight: 44)
            if work != nil { ProgressView() }
        }
        .disabled(work != nil)
        .onDisappear { work?.cancel(); work = nil; choice = nil }
    }

    private func request(_ disable: ReviewAlerts? = nil) {
        guard work == nil, phase == .active else { return }
        failed = false
        choice = nil
        work = Task {
            defer { if !Task.isCancelled { work = nil } }
            do {
                let receipt = try await client.reviewAlerts(token: account.idToken, disable: disable)
                if !Task.isCancelled && phase == .active { choice = receipt }
            } catch {
                if !Task.isCancelled { failed = true }
            }
        }
    }
}
