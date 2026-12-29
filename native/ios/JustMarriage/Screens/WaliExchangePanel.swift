import SwiftUI

@MainActor
struct WaliExchangePanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    @Environment(\.scenePhase) private var phase
    @State private var current: WaliExchange?
    @State private var receipt: String?
    @State private var invitation = false
    @State private var work: Task<Void, Never>?
    @State private var failed = false

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            if let receipt {
                Text(invitation ? copy.waliShare : copy.waliReply)
                Text(receipt)
                    .font(.body.monospaced())
                    .environment(\.layoutDirection, .leftToRight)
                    .privacySensitive()
            }
            if work != nil { ProgressView() }
            if failed { Text(copy.waliError) }
            if let current {
                if current.assignments.isEmpty && !current.verified && !current.claim {
                    Text(copy.waliContact)
                    Text(copy.waliVerify)
                }
                ForEach(current.assignments) { row in
                    WaliAssignmentCard(copy: copy, state: current, row: row) { load($0) }
                }
                if current.invite || current.claim {
                    WaliStart(copy: copy, state: current) { load($0) }
                }
            }
            Button(copy.waliReload) { load() }.disabled(work != nil)
            if current?.review == true {
                Text(copy.proposalReview).font(JMFont.sans(22, .bold))
                Text(copy.proposalReviewNote)
                IntroductionPanel(copy: copy, client: client, account: account, review: true)
            }
        }
        .onAppear { load() }
        .onDisappear {
            work?.cancel()
            work = nil
            receipt = nil
            current = nil
        }
        .task(id: receipt) {
            guard receipt != nil else { return }
            do { try await Task.sleep(nanoseconds: 120_000_000_000) } catch { return }
            receipt = nil
        }
    }

    private func load(_ request: WaliRequest? = nil) {
        guard work == nil, phase == .active else { return }
        current = nil
        receipt = nil
        failed = false
        work = Task {
            do {
                if let request {
                    let code = try await client.exchange(token: account.idToken, request: request)
                    try Task.checkCancellation()
                    invitation = request.action == "invite"
                    receipt = code
                }
                let latest = try await client.relationships(token: account.idToken)
                try Task.checkCancellation()
                current = latest
            } catch {
                guard !Task.isCancelled else { return }
                failed = true
            }
            work = nil
        }
    }
}

private struct WaliStart: View {
    let copy: ReviewLanguage
    let state: WaliExchange
    let send: (WaliRequest) -> Void
    @State private var choice: WaliRelation?
    @State private var code = ""

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x3) {
            Text(copy.waliPurpose)
            if state.claim {
                Text(copy.waliRole)
                WaliCode(label: copy.waliInvitation, value: $code)
            }
            Text(copy.waliRelationship).font(JMFont.sans(16, .bold))
            Picker(copy.waliRelationship, selection: $choice) {
                Text("—").tag(nil as WaliRelation?)
                ForEach(WaliRelation.allCases, id: \.self) { kind in
                    Text(copy.name(of: kind)).tag(Optional(kind))
                }
            }
            .pickerStyle(.menu)
            let request = choice.flatMap { state.begin($0, code: code) }
            Button { if let request { send(request) } } label: {
                Text(state.claim ? copy.waliClaim : copy.waliInvite)
                    .font(JMFont.sans(16, .bold))
                    .multilineTextAlignment(.center)
                    .padding()
                    .frame(maxWidth: .infinity)
                    .background(JMColor.ink900)
                    .foregroundColor(JMColor.white)
                    .cornerRadius(10)
            }
            .disabled(request == nil)
        }
    }
}

private struct WaliAssignmentCard: View {
    let copy: ReviewLanguage
    let state: WaliExchange
    let row: WaliAssignment
    let send: (WaliRequest) -> Void
    @State private var removing = false
    @State private var code = ""

    private var linked: Bool { row.stage == .linked }
    private var end: String { linked ? copy.waliRemove : copy.waliCancel }
    private var status: String {
        switch row.stage {
        case .invited: return copy.waliInvited
        case .claimed: return copy.waliClaimed
        case .answered: return copy.waliAnswered
        case .linked: return copy.waliLinked
        }
    }

    var body: some View {
        JMCard {
            VStack(alignment: .leading, spacing: JMSpace.x3) {
                if let kind = row.relationship { Text(copy.name(of: kind)).font(JMFont.sans(19, .bold)) }
                if state.assignments.count > 1 {
                    Text("#" + row.reference.prefix(8).uppercased()).font(.footnote.monospaced())
                        .environment(\.layoutDirection, .leftToRight)
                }
                Text(status)
                if removing {
                    if linked { Text(copy.waliWarning) }
                    Button(end) {
                        if let request = state.act(row, remove: true) { send(request) }
                    }.font(JMFont.sans(16, .bold)).frame(minHeight: 44)
                    Button(copy.proposalCancel) { removing = false }.frame(minHeight: 44)
                } else {
                    if !linked && !state.verified { Text(copy.waliVerify) }
                    if let request = state.act(row) {
                        Button(row.stage == .answered ? copy.waliAgain : copy.waliAttest) { send(request) }
                            .frame(minHeight: 44)
                    }
                    if state.verified && !state.wali && row.stage == .answered && row.relationship != nil {
                        WaliCode(label: copy.waliResponse, value: $code)
                        let request = state.act(row, code: code)
                        Button(copy.waliConfirm) { if let request { send(request) } }
                            .disabled(request == nil).frame(minHeight: 44)
                    }
                    Button(end) { code = ""; removing = true }.frame(minHeight: 44)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

private struct WaliCode: View {
    let label: String
    @Binding var value: String
    var body: some View {
        SecureField(label, text: $value)
            .font(.body.monospaced())
            .textFieldStyle(.roundedBorder)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .environment(\.layoutDirection, .leftToRight)
    }
}

private extension ReviewLanguage {
    func name(of kind: WaliRelation) -> String {
        switch kind {
        case .father: return waliFather
        case .brother: return waliBrother
        case .uncle: return waliUncle
        case .other: return waliOther
        }
    }
}
