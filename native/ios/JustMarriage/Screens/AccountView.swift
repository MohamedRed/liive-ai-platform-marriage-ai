import SwiftUI

@MainActor
struct AccountView: View {
    @EnvironmentObject private var app: AppState
    @Environment(\.scenePhase) private var phase
    @Environment(\.openURL) private var openURL
    private let client = InterviewClient()
    private var copy: ReviewLanguage { app.language }
    @State private var creating = false
    @State private var referral: SignupReferral?
    @State private var countSignup = false
    @State private var removing = false
    @State private var first = ""
    @State private var last = ""
    @State private var email = ""
    @State private var password = ""
    @State private var account: InterviewAccount?
    @State private var setup: AccountName?
    @State private var status: IdentityStep?
    @State private var message: Notice?
    @State private var work: Task<Void, Never>?
    @State private var expiry: Task<Void, Never>?
    private enum Notice { case failed, incomplete, sent, external, removed, removalUnknown }
    private enum Action { case enter, finish, refresh, send, verify }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: JMSpace.x4) {
                HStack {
                    Text("Just Married").font(JMFont.sans(20, .bold))
                    Spacer()
                    Picker(copy.label, selection: $app.language) {
                        ForEach(ReviewLanguage.allCases, id: \.self) { Text($0.label).tag($0) }
                    }.pickerStyle(.menu)
                }
                if !client.configured {
                    Text(copy.proofDisabled)
                } else if removing, let owner = account {
                    RemovalPanel(copy: copy, client: client, account: owner, isOwner: {
                        removing && account?.localId == owner.localId
                    }, onCancel: { removing = false }, onComplete: { removed in
                        close()
                        message = removed ? .removed : .removalUnknown
                    })
                } else {
                    if let message { notice(message) }
                    if account == nil {
                        PhonePanel(copy: copy, client: client, available: work == nil, referral: referral, clearEmail: {
                            email = ""
                            password = ""
                            first = ""
                            last = ""
                            countSignup = false
                            message = nil
                        }, enter: { auth in
                            account = auth
                            referral = nil
                            creating = false
                            request(.refresh)
                        }) { entry }
                    } else {
                        identity
                        Button(copy.signOut, action: close)
                        if client.removalEnabled {
                            Button(copy.removalOpen) { removing = true }.disabled(work != nil)
                        }
                    }
                    if work != nil { ProgressView() }
                }
            }
            .font(JMFont.sans(16, .regular))
            .foregroundColor(JMColor.ink900)
            .frame(maxWidth: 520, alignment: .leading)
            .padding(JMSpace.gutter)
        }
        .scrollDismissesKeyboard(.interactively)
        .frame(maxWidth: .infinity)
        .background(JMColor.surfacePage)
        .environment(\.colorScheme, .light)
        .onOpenURL(perform: openSignup)
        .onContinueUserActivity(NSUserActivityTypeBrowsingWeb) { activity in
            if let url = activity.webpageURL { openSignup(url) }
        }
        .onDisappear(perform: close)
        .onChange(of: phase) { if $0 == .background { close() } }
    }

    private func openSignup(_ url: URL) {
        guard url.scheme == "https", account == nil, work == nil, client.configured else { return }
        let host = Bundle.main.object(forInfoDictionaryKey: "JMReferralHost") as? String ?? ""
        countSignup = false
        referral = SignupReferral(url.absoluteString, host: host)
        if referral != nil { creating = true }
    }

    private var entry: some View {
        Group {
            Text(creating ? copy.signupTitle : copy.signIn).font(JMFont.sans(26, .bold))
            Text(copy.signupIntro)
            if creating {
                TextField(copy.signupFirst, text: $first).textContentType(.givenName)
                TextField(copy.signupLast, text: $last).textContentType(.familyName)
            }
            TextField(copy.email, text: $email).textInputAutocapitalization(.never)
                .autocorrectionDisabled().keyboardType(.emailAddress).textContentType(.username)
            SecureField(copy.password, text: $password).textContentType(creating ? .newPassword : .password)
            if creating {
                Text(copy.signupMinimum)
                Text(copy.signupTerms)
                if referral != nil { Toggle(copy.signupCount, isOn: $countSignup) }
            }
            JMButton(creating ? copy.signupCreate : copy.signIn, fullWidth: true) { request(.enter) }
                .disabled(email.isEmpty || password.isEmpty ||
                    (creating && (password.utf16.count < 6 || AccountName(first, last) == nil)))
            Button(creating ? copy.signIn : copy.signupTitle) {
                let next = !creating
                close()
                creating = next
            }
        }
        .textFieldStyle(.roundedBorder)
        .disabled(work != nil)
    }

    @ViewBuilder private func notice(_ notice: Notice) -> some View {
        switch notice {
        case .failed: Text(copy.signupError)
        case .incomplete: Text(copy.signupPending)
        case .sent: Text(copy.signupSent)
        case .external: Text(copy.proofFailed)
        case .removed: Text(copy.removalDone)
        case .removalUnknown: Text(copy.removalFailed)
        }
    }

    private var identity: some View {
        Group {
            if setup != nil {
                JMButton(copy.signupRetry, fullWidth: true) { request(.finish) }
            } else {
                if let status {
                    Text(copy.title(for: status)).font(JMFont.sans(22, .bold))
                    if status == .verifyContact {
                        Button(copy.proofSend) { request(.send) }
                    } else if status.canStart {
                        if status == .start { Text(copy.waliFirst) }
                        Text(copy.proofIntro)
                        Text(copy.proofPrivacy)
                        JMButton(status == .requiresInput ? copy.proofResume : copy.proofAction, fullWidth: true) {
                            request(.verify)
                        }
                    }
                }
                Button(copy.proofReload) { request(.refresh) }
            }
        }
        .disabled(work != nil)
    }

    private func request(_ action: Action) {
        guard phase == .active, work == nil else { return }
        let secret = password
        password = ""
        message = nil
        expiry?.cancel()
        status = nil
        work = Task {
            do {
                if action == .enter {
                    let auth: InterviewAccount
                    if creating {
                        guard let name = AccountName(first, last) else { throw URLError(.badURL) }
                        auth = try await client.signUp(email: email, password: secret)
                        try Task.checkCancellation()
                        setup = name
                    } else {
                        auth = try await client.signIn(email: email, password: secret)
                    }
                    try Task.checkCancellation()
                    account = auth
                    email = ""
                    first = ""
                    last = ""
                }
                guard let account else { throw URLError(.userAuthenticationRequired) }
                let token = account.idToken
                if setup != nil || action == .send {
                    if let setup {
                        try await client.setup(token: token, name: setup)
                        try Task.checkCancellation()
                        self.setup = nil
                    }
                    status = .verifyContact
                    try await client.sendVerification(token: token, language: copy.languageCode)
                    try Task.checkCancellation()
                    message = .sent
                    let choice = referral?.consume(newAccount: creating, consent: countSignup)
                    countSignup = false
                    referral = nil
                    if let choice {
                        await client.countSignup(token: token, choice: choice)
                        try Task.checkCancellation()
                    }
                } else if action == .verify, let url = try await client.startVerification(token: token) {
                    try Task.checkCancellation()
                    guard phase == .active else { throw URLError(.cancelled) }
                    openURL(url)
                } else {
                    let latest = try await client.identity(token: token)
                    try Task.checkCancellation()
                    status = latest
                    expiry = Task {
                        do { try await Task.sleep(nanoseconds: 60_000_000_000) } catch { return }
                        status = nil
                    }
                }
            } catch {
                guard !Task.isCancelled else { return }
                message = setup != nil ? .incomplete : (action == .verify ? .external : .failed)
            }
            work = nil
        }
    }

    private func close() {
        work?.cancel()
        expiry?.cancel()
        work = nil
        creating = false
        referral = nil
        countSignup = false
        removing = false
        first = ""
        last = ""
        email = ""
        password = ""
        account = nil
        setup = nil
        status = nil
        message = nil
    }
}

private extension ReviewLanguage {
    func title(for step: IdentityStep) -> String {
        switch step {
        case .start: return proofStart
        case .verifyContact: return proofEmail
        case .processing: return proofProcessing
        case .requiresInput: return proofRequiresInput
        case .underage: return proofUnderage
        case .incomplete: return proofIncomplete
        case .verified: return proofVerified
        case .redacted: return proofRedacted
        case .expired: return proofExpired
        case .canceled: return proofCanceled
        }
    }
}
