import SwiftUI

@MainActor
struct ConversationPanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    let address: ConversationAddress
    let onClose: () -> Void
    @Environment(\.scenePhase) private var phase
    @State private var page: ConversationPage?
    @State private var pending: OutgoingMessage?
    @State private var draft = ""
    @State private var failed = false
    @State private var deadline: TimeInterval = 0
    @State private var work: Task<Void, Never>?
    @State private var expiry: Task<Void, Never>?

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            Text(address.readOnly ? copy.chatReadOnly : copy.chatNote)
            if work != nil { ProgressView() }
            if work == nil && pending != nil { Text(copy.chatUncertain) }
            else if failed { Text(copy.chatError) }
            if let page {
                if page.messages.isEmpty { Text(copy.chatEmpty) }
                if page.messages.count == 50 { Text(copy.chatLatest) }
                ForEach(page.messages) { entry in
                    VStack(alignment: .leading, spacing: 4) {
                        let mine = address.readOnly ? copy.chatMember : copy.chatYou
                        Text(entry.fromParticipant ? mine : copy.chatOther).font(JMFont.sans(15, .bold))
                        Text(verbatim: entry.body)
                    }
                }
                if !address.readOnly && pending == nil {
                    TextField(copy.chatInput, text: $draft, axis: .vertical)
                        .textFieldStyle(.roundedBorder)
                        .autocorrectionDisabled()
                        .lineLimit(2...5)
                }
            }
            if !address.readOnly && deadline > 0 && (pending != nil || page != nil) {
                Button(pending == nil ? copy.chatSend : copy.chatRetry) { load(sending: true) }
                    .font(JMFont.sans(16, .bold))
                    .frame(minHeight: 44)
                    .disabled(work != nil || (pending == nil &&
                        (draft.utf16.count > 2000 || draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)))
            }
            Button(copy.chatRefresh) { load() }.disabled(work != nil).frame(minHeight: 44)
            Button(copy.chatClose) { clear(); onClose() }.frame(minHeight: 44)
        }
        .privacySensitive()
        .onAppear { load() }
        .onDisappear(perform: clear)
    }

    private func clear() {
        work?.cancel()
        expiry?.cancel()
        work = nil
        deadline = 0
        draft = ""
        page = nil
        pending = nil
    }

    private func load(sending: Bool = false) {
        guard phase == .active, work == nil else { return }
        if sending {
            guard !address.readOnly, ProcessInfo.processInfo.systemUptime < deadline,
                  pending != nil || page != nil, let request = pending ?? address.prepare(draft) else { return }
            pending = request
        }
        let request = sending ? pending : nil
        failed = false
        page = nil
        work = Task {
            do {
                if let request {
                    try await client.send(token: account.idToken, request: request)
                    try Task.checkCancellation()
                    pending = nil
                    draft = ""
                }
                let latest = try await client.conversation(token: account.idToken, address: address)
                try Task.checkCancellation()
                expiry?.cancel()
                page = latest
                deadline = ProcessInfo.processInfo.systemUptime + 60
                expiry = Task {
                    do { try await Task.sleep(nanoseconds: 60_000_000_000) } catch { return }
                    deadline = 0
                    page = nil
                }
            } catch {
                guard !Task.isCancelled else { return }
                draft = ""
                failed = true
            }
            work = nil
        }
    }
}
