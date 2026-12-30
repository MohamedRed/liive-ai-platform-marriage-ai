import SwiftUI

@MainActor
struct ParticipationView: View {
    var tab: AppTab = .settings
    private var settings: Bool { tab == .settings }
    private var review: Bool { tab == .wali }
    @Environment(\.scenePhase) private var phase
    @EnvironmentObject private var app: AppState
    private var copy: ReviewLanguage { app.language }
    @State private var email = ""
    @State private var password = ""
    @State private var account: InterviewAccount?
    @State private var choice: Participation?
    @State private var work: Task<Void, Never>?
    @State private var error: Failure?
    private let client = InterviewClient()
    private enum Failure { case signIn, load, change }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: JMSpace.x4) {
                Picker(copy.label, selection: $app.language) {
                    ForEach(ReviewLanguage.allCases, id: \.self) { Text($0.label).tag($0) }
                }
                .pickerStyle(.menu)
                .frame(maxWidth: .infinity, alignment: .trailing)
                let title = settings ? copy.networkHeading : (review ? copy.waliTitle : copy.proposalTitle)
                Text(title).font(JMFont.sans(26, .bold))
                if settings {
                    Text(copy.networkIntro)
                    Text(copy.networkDetail)
                } else if !review {
                    Text(copy.proposalNote)
                }
                if let error {
                    switch error {
                    case .signIn: Text(copy.networkLoginFailure)
                    case .load: Text(copy.networkUnavailable)
                    case .change: Text(copy.networkFailure)
                    }
                }
                if !client.configured {
                    Text(settings ? copy.networkBuild : copy.proposalBuild)
                } else if account == nil {
                    PhonePanel(copy: copy, client: client, available: work == nil, clearEmail: {
                        email = ""
                        password = ""
                    }, enter: { auth in
                        account = auth
                        request()
                    }) { login }
                } else if let account {
                    if settings {
                        choices
                    } else if review {
                        WaliExchangePanel(copy: copy, client: client, account: account)
                            .id(account.localId)
                    } else {
                        IntroductionPanel(copy: copy, client: client, account: account, review: false)
                            .id(account.localId)
                    }
                    Button(copy.signOut, action: close)
                    if settings {
                        PreferencePanel(copy: copy, client: client, account: account)
                            .id(account.localId)
                        AlertPanel(copy: copy, client: client, account: account)
                            .id(account.localId)
                    }
                }
                if work != nil { ProgressView() }
            }
            .font(JMFont.sans(16, .regular))
            .foregroundColor(JMColor.ink900)
            .frame(maxWidth: 520, alignment: .leading)
            .padding(JMSpace.gutter)
        }
        .frame(maxWidth: .infinity)
        .background(JMColor.surfacePage)
        .environment(\.colorScheme, .light)
        .environment(\.layoutDirection, copy == .arabic ? .rightToLeft : .leftToRight)
        .onDisappear(perform: close)
        .onChange(of: phase) { if $0 == .background { close() } }
    }

    private var login: some View {
        Group {
            TextField(copy.email, text: $email)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .keyboardType(.emailAddress)
                .textContentType(.username)
            SecureField(copy.password, text: $password).textContentType(.password)
            JMButton(copy.signIn, fullWidth: true) { request() }
                .disabled(email.isEmpty || password.isEmpty)
        }
        .textFieldStyle(.roundedBorder)
        .disabled(work != nil)
    }

    private var choices: some View {
        Group {
            if let choice {
                Text(choice.enabled ? copy.networkEnabled : copy.networkDisabled).font(JMFont.sans(19, .bold))
                if choice.enabled { Text(copy.networkEffect) }
                Button { request(change: choice) } label: {
                    Text(choice.enabled ? copy.networkLeave : copy.networkJoin)
                        .font(JMFont.sans(16, .bold))
                        .multilineTextAlignment(.center)
                        .padding()
                        .frame(maxWidth: .infinity)
                        .background(JMColor.ink900)
                        .foregroundColor(JMColor.white)
                        .cornerRadius(10)
                }
            }
            Button(copy.networkReload) { request() }
        }
        .disabled(work != nil)
    }

    private func request(change: Participation? = nil) {
        guard work == nil, phase == .active else { return }
        let secret = password
        password = ""
        error = nil
        choice = nil
        work = Task {
            do {
                let auth: InterviewAccount
                if let account { auth = account }
                else { auth = try await client.signIn(email: email, password: secret) }
                try Task.checkCancellation()
                account = auth
                email = ""
                if settings {
                    let latest = try await client.participation(token: auth.idToken, change: change)
                    try Task.checkCancellation()
                    choice = latest
                }
            } catch {
                guard !Task.isCancelled else { return }
                self.error = account == nil ? .signIn : (change == nil ? .load : .change)
            }
            work = nil
        }
    }

    private func close() {
        work?.cancel()
        work = nil
        account = nil
        choice = nil
        email = ""
        password = ""
        error = nil
    }
}
