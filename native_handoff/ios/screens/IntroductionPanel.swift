import SwiftUI

@MainActor
struct IntroductionPanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    let review: Bool
    @State private var video: ConversationAddress?
    @State private var selected: ConversationAddress?
    @State private var current: Introductions?
    @State private var work: Task<Void, Never>?
    @State private var expiry: Task<Void, Never>?
    @State private var deadline: TimeInterval = 0
    @State private var failed = false

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            if let video {
                VideoPanel(copy: copy, client: client, account: account, address: video) {
                    self.video = nil
                    refresh()
                }
            } else if let selected {
                ConversationPanel(copy: copy, client: client, account: account, address: selected) {
                    self.selected = nil
                    refresh()
                }
            } else if let current {
                if let count = current.answered {
                    Text(copy.proposalAnswered + " " + String(count))
                }
                if current.rows.isEmpty { Text(copy.proposalEmpty) }
                ForEach(current.rows) { row in
                    IntroductionDecision(copy: copy, row: row, canJoin: InterviewTicket.configured(client.videoHost),
                                         open: { showVideo in
                        guard ProcessInfo.processInfo.systemUptime < deadline else { return }
                        expiry?.cancel()
                        if showVideo { video = row.conversation } else { selected = row.conversation }
                        self.current = nil
                    }) { act(row, $0) }
                }
            }
            if failed { Text(copy.proposalError) }
            if work != nil { ProgressView() }
            if video == nil && selected == nil { Button(copy.proposalRetry) { refresh() }.disabled(work != nil) }
        }
        .onAppear { if current == nil { refresh() } }
        .onDisappear {
            expiry?.cancel()
            work?.cancel()
            work = nil
            current = nil
            deadline = 0
            video = nil
            selected = nil
        }
    }

    private func act(_ row: Introduction, _ choice: IntentChoice) {
        guard work == nil, current?.rows.contains(where: { $0.revision == row.revision }) == true,
              ProcessInfo.processInfo.systemUptime < deadline,
              let request = row.request(choice) else { return }
        refresh(request)
    }

    private func refresh(_ request: DecisionRequest? = nil) {
        guard work == nil else { return }
        expiry?.cancel()
        current = nil
        failed = false
        work = Task {
            do {
                if let request { try await client.decide(account: account, request: request) }
                try Task.checkCancellation()
                let latest = try await client.introductions(account: account, review: review)
                try Task.checkCancellation()
                deadline = ProcessInfo.processInfo.systemUptime + 60
                current = latest
                expiry = Task {
                    do { try await Task.sleep(nanoseconds: 60_000_000_000) } catch { return }
                    current = nil
                }
            } catch {
                guard !Task.isCancelled else { return }
                failed = true
            }
            work = nil
        }
    }
}

private struct IntroductionDecision: View {
    let copy: ReviewLanguage
    let row: Introduction
    let canJoin: Bool
    let open: (Bool) -> Void
    let act: (IntentChoice) -> Void
    @State private var pending: IntentChoice?

    private var title: String {
        guard let score = row.compatibility else { return row.wali ? copy.proposalReview : copy.proposalTitle }
        let value = (score / 100).formatted(.percent.precision(.fractionLength(0...1))
            .locale(Locale(identifier: copy.languageCode)))
        return copy.proposalEstimate + " " + value
    }

    private var status: String {
        if row.introduced { return copy.proposalIntroduced }
        return row.wali ? copy.proposalApproved : copy.proposalAccepted
    }

    var body: some View {
        JMCard {
            VStack(alignment: .leading, spacing: JMSpace.x3) {
                Text(title).font(JMFont.sans(19, .bold))
                Text("#" + row.revision.prefix(8).uppercased()).font(.footnote.monospaced())
                    .environment(\.layoutDirection, .leftToRight)
                if row.recorded { Text(status) }
                let end = row.recorded ? copy.proposalWithdraw : copy.proposalDecline
                if let pending {
                    Text(pending == .block ? copy.proposalBlockNote : copy.proposalConfirm)
                    Button(pending == .block ? copy.proposalBlock : end) { act(pending) }
                        .font(JMFont.sans(16, .bold)).frame(minHeight: 44)
                    if pending == .block {
                        Button(copy.proposalReport) { act(.blockAndReport) }.frame(minHeight: 44)
                    }
                    Button(copy.proposalCancel) { self.pending = nil }.frame(minHeight: 44)
                } else {
                    if row.conversation != nil {
                        Button(copy.chatOpen) { open(false) }.font(JMFont.sans(16, .bold)).frame(minHeight: 44)
                        if canJoin { Button(copy.videoTitle) { open(true) }.frame(minHeight: 44) }
                    }
                    if !row.recorded {
                        Button(row.wali ? copy.proposalApprove : copy.proposalAccept) { act(.accept) }
                            .font(JMFont.sans(16, .bold)).frame(minHeight: 44)
                    }
                    Button(end) { pending = .end }.frame(minHeight: 44)
                    if !row.wali { Button(copy.proposalBlock) { pending = .block }.frame(minHeight: 44) }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}
