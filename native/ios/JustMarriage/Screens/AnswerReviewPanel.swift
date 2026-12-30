import SwiftUI

@MainActor
struct AnswerReviewPanel: View {
    let copy: ReviewLanguage
    let voiceMode: Bool
    private let client = InterviewClient()
    @Environment(\.scenePhase) private var phase
    @State private var account: InterviewAccount?
    @State private var voice: VoiceRoom?
    @State private var listening = false
    @State private var email = ""
    @State private var password = ""
    @State private var rows: [InterviewAnswer] = []
    @State private var review: AnswerReview?
    @State private var draft = ""
    @State private var notice = ""
    @State private var uncertain = false
    @State private var deadlinePassed = false
    @State private var work: Task<Void, Never>?
    @State private var deadline: Task<Void, Never>?
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }
    private var pending: Bool { work != nil }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: JMSpace.x4) {
                Text(voiceMode ? copy.talk : copy.title).font(JMFont.sans(22, .bold))
                if !notice.isEmpty { Text(notice) }
                if voice != nil {
                    Text(listening ? copy.micOn : copy.voiceConnecting)
                    Button(copy.endVoice, action: endVoice)
                }
                if voiceMode && !InterviewTicket.configured(client.voiceHost) {
                    Text(copy.voiceUnavailable)
                } else if !client.configured {
                    Text(copy.unavailable)
                } else if account == nil {
                    PhonePanel(copy: copy, client: client, available: !pending, clearEmail: {
                        email = ""
                        password = ""
                    }, enter: { auth in
                        account = auth
                        load()
                    }) { login }
                } else if let active = review {
                    editor(active)
                } else if voiceMode {
                    if voice == nil {
                        Text(copy.voiceNotice)
                        JMButton(copy.startVoice, fullWidth: true, action: startVoice).disabled(pending)
                    }
                    Button(copy.signOut, action: close)
                } else {
                    answers
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .font(JMFont.sans(16, .regular))
            .foregroundColor(JMColor.white)
        }
        .environment(\.colorScheme, .light)
        .environment(\.layoutDirection, copy == .arabic ? .rightToLeft : .leftToRight)
        .onDisappear(perform: close)
        .onChange(of: voiceMode) { _ in endVoice() }
        .onChange(of: copy) { _ in endVoice() }
        .onChange(of: phase) { value in
            if value == .background { close() }
        }
    }

    private var login: some View {
        Group {
            TextField(copy.email, text: $email)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .keyboardType(.emailAddress)
                .textContentType(.username)
            SecureField(copy.password, text: $password).textContentType(.password)
            JMButton(copy.signIn, fullWidth: true, action: load)
                .disabled(email.isEmpty || password.isEmpty)
        }
        .textFieldStyle(.roundedBorder)
        .foregroundColor(JMColor.ink900)
        .disabled(pending)
    }

    private var answers: some View {
        Group {
            if rows.isEmpty && !pending { Text(copy.empty) }
            ForEach(rows) { row in
                Button { edit(row) } label: {
                    Text(row.question)
                        .multilineTextAlignment(.leading)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.vertical, JMSpace.x3)
                }
                .disabled(pending)
            }
            JMButton(copy.reload, fullWidth: true, action: load).disabled(pending)
            Button(copy.signOut, action: close)
        }
    }

    private func editor(_ active: AnswerReview) -> some View {
        Group {
            Text(active.question).font(JMFont.sans(18, .bold))
            Text(copy.note)
            TextField(copy.answer, text: $draft, axis: .vertical)
                .lineLimit(3...8)
                .textFieldStyle(.roundedBorder)
                .foregroundColor(JMColor.ink900)
                .disabled(uncertain)
            JMButton(copy.confirm, fullWidth: true, action: save)
                .disabled(!(1...2000).contains(draft.trimmingCharacters(in: .whitespacesAndNewlines).utf16.count))
            if uncertain { Button(copy.reload, action: load) }
            Button(copy.discard) { clearReview() }
        }
        .disabled(pending)
    }

    private func edit(_ row: InterviewAnswer) {
        begin(AnswerReview(edit: row, now: now), row.answer)
    }

    private func startVoice() {
        guard let account, voice == nil, voiceMode, !pending, phase == .active else { return }
        notice = ""
        let channel = VoiceRoom(client: client, account: account, onListening: { listening = true },
                                onReview: begin, onEnded: { endVoice(); notice = copy.voiceEnded })
        voice = channel
        channel.start(copy.languageCode)
    }

    private func begin(_ active: AnswerReview, _ text: String) {
        notice = ""
        draft = text
        review = active
        deadline = Task { @MainActor in
            do { try await Task.sleep(nanoseconds: 120_000_000_000) } catch { return }
            guard !Task.isCancelled else { return }
            if pending {
                deadlinePassed = true
                return
            }
            clearReview("expired")
            notice = copy.expired
        }
    }

    private func load() {
        guard !pending else { return }
        endVoice()
        let secret = password
        password = ""
        work = Task { @MainActor in
            do {
                let auth: InterviewAccount
                if let account { auth = account }
                else { auth = try await client.signIn(email: email, password: secret) }
                try Task.checkCancellation()
                let answers = try await client.answers(token: auth.idToken)
                guard !Task.isCancelled else { return }
                email = ""
                rows = answers
                account = auth
                work = nil
            } catch {
                guard !Task.isCancelled else { return }
                close()
                notice = copy.failed
            }
        }
    }

    private func save() {
        if voiceMode && voice?.canSubmit != true {
            endVoice()
            notice = copy.voiceEnded
            return
        }
        guard let account, !pending, let payload = review?.confirm(draft, now: now) else { return }
        work = Task { @MainActor in
            do {
                let receipt = try await client.save(token: account.idToken, confirmation: payload)
                guard !Task.isCancelled else { return }
                guard review?.finish(success: true, receipt: receipt) == true else {
                    throw URLError(.badServerResponse)
                }
                if let question = review?.question {
                    let updated = InterviewAnswer(questionId: payload.questionId, question: question,
                                                 answer: payload.answer, revision: receipt)
                    if let index = rows.firstIndex(where: { $0.questionId == payload.questionId }) {
                        rows[index] = updated
                    } else { rows.append(updated) }
                }
                clearReview("saved")
                notice = copy.saved
            } catch {
                guard !Task.isCancelled else { return }
                _ = review?.finish(success: false, receipt: nil)
                if deadlinePassed { clearReview("expired") } else { uncertain = true }
                notice = copy.uncertain
            }
            work = nil
        }
    }

    private func clearReview(_ result: String = "discarded") {
        voice?.finish(result)
        deadline?.cancel()
        deadline = nil
        review?.discard()
        review = nil
        draft = ""
        uncertain = false
        deadlinePassed = false
        notice = ""
    }

    private func endVoice() {
        voice?.close()
        voice = nil
        listening = false
        work?.cancel()
        work = nil
        clearReview()
    }

    private func close() {
        endVoice()
        account = nil
        email = ""
        password = ""
        rows = []
    }
}
