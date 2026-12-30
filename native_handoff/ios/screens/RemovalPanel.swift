import SwiftUI

@MainActor
struct RemovalPanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    let isOwner: () -> Bool
    let onCancel: () -> Void
    let onComplete: (Bool) -> Void
    @Environment(\.scenePhase) private var phase
    @State private var accepted = false
    @State private var work: Task<Void, Never>?

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            Text(copy.removalTitle).font(JMFont.sans(24, .bold))
            Text(copy.removalEffect)
            Text(copy.removalRetained)
            Toggle(copy.removalAcknowledge, isOn: $accepted)
            Button(copy.removalCancel, action: onCancel)
                .font(JMFont.sans(16, .bold)).frame(minHeight: 44)
            Button(copy.removalConfirm, role: .destructive, action: submit)
                .frame(minHeight: 44)
                .disabled(!accepted)
            if work != nil { ProgressView() }
        }
        .disabled(work != nil)
        .onDisappear {
            accepted = false
            work?.cancel()
            work = nil
        }
    }

    private func submit() {
        guard phase == .active, work == nil, isOwner(),
              let intent = client.removalIntent(account: account, confirmed: accepted) else { return }
        accepted = false
        work = Task {
            do {
                let project = try await client.checkRemoval(account: account)
                try Task.checkCancellation()
                guard phase == .active, isOwner() else { work = nil; return }
                try await client.remove(account: account, intent: intent, projectId: project)
                try Task.checkCancellation()
                onComplete(true)
            } catch {
                if !Task.isCancelled && isOwner() { onComplete(false) }
            }
        }
    }
}
