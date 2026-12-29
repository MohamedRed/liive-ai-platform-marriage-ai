import SwiftUI

struct AnswerReviewPanel: View {
    let copy: ReviewLanguage
    private let client = InterviewClient()
    @Environment(\.scenePhase) private var phase
    @State private var token = ""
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
                Text(copy.title).font(JMFont.sans(22, .bold))
                if !notice.isEmpty { Text(notice) }
                if !client.configured {
                    Text(copy.unavailable)
                } else if token.isEmpty {
                    login
                } else if let active = review {
                    editor(active)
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
            Button(copy.discard, action: clearReview)
        }
        .disabled(pending)
    }

    private func edit(_ row: InterviewAnswer) {
        notice = ""
        draft = row.answer
        review = AnswerReview(edit: row, now: now)
        deadline = Task { @MainActor in
            do { try await Task.sleep(nanoseconds: 120_000_000_000) } catch { return }
            guard !Task.isCancelled else { return }
            if pending {
                deadlinePassed = true
                return
            }
            clearReview()
            notice = copy.expired
        }
    }

    private func load() {
        guard !pending else { return }
        clearReview()
        let secret = password
        password = ""
        work = Task { @MainActor in
            do {
                var auth = token
                if auth.isEmpty { auth = try await client.signIn(email: email, password: secret) }
                try Task.checkCancellation()
                let answers = try await client.answers(token: auth)
                guard !Task.isCancelled else { return }
                email = ""
                rows = answers
                token = auth
                work = nil
            } catch {
                guard !Task.isCancelled else { return }
                close()
                notice = copy.failed
            }
        }
    }

    private func save() {
        guard !pending, let payload = review?.confirm(draft, now: now) else { return }
        work = Task { @MainActor in
            do {
                let receipt = try await client.save(token: token, confirmation: payload)
                guard !Task.isCancelled else { return }
                guard review?.finish(success: true, receipt: receipt) == true else {
                    throw URLError(.badServerResponse)
                }
                rows = rows.map { row in
                    guard row.questionId == payload.questionId else { return row }
                    return InterviewAnswer(questionId: row.questionId, question: row.question,
                                           answer: payload.answer, revision: receipt)
                }
                clearReview()
                notice = copy.saved
            } catch {
                guard !Task.isCancelled else { return }
                _ = review?.finish(success: false, receipt: nil)
                if deadlinePassed { clearReview() } else { uncertain = true }
                notice = copy.uncertain
            }
            work = nil
        }
    }

    private func clearReview() {
        deadline?.cancel()
        deadline = nil
        review?.discard()
        review = nil
        draft = ""
        uncertain = false
        deadlinePassed = false
        notice = ""
    }

    private func close() {
        work?.cancel()
        work = nil
        token = ""
        email = ""
        password = ""
        rows = []
        clearReview()
    }
}
