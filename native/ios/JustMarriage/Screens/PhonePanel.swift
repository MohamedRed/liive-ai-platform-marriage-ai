import SwiftUI

@MainActor
struct PhonePanel<EmailEntry: View>: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let available: Bool
    var referral: SignupReferral? = nil
    let clearEmail: () -> Void
    let enter: (InterviewAccount) -> Void
    @ViewBuilder let emailEntry: () -> EmailEntry

    @Environment(\.scenePhase) private var phase
    @State private var phone = false
    @State private var number = ""
    @State private var code = ""
    @State private var challenge: String?
    @State private var count = false
    @State private var failed = false
    @State private var work: Task<Void, Never>?
    @State private var expiry: Task<Void, Never>?

    var body: some View {
        Group {
            if let policy = PhoneAuth.configuration() {
                if phone {
                    form(policy)
                } else {
                    emailEntry()
                    Button(copy.phoneTitle) {
                        clearEmail()
                        phone = true
                    }.disabled(!available).frame(minHeight: 44)
                }
            } else {
                emailEntry()
            }
        }
        .onOpenURL { url in
            if phone && work != nil && challenge == nil { PhoneAuth.handle(url) }
        }
        .onDisappear { clear(); phone = false }
        .onChange(of: phase) { state in
            if state == .background && (challenge != nil || work == nil) { clear() }
        }
    }

    @ViewBuilder private func form(_ policy: PhonePolicy) -> some View {
        Text(copy.phoneTitle).font(JMFont.sans(22, .bold))
        if challenge == nil {
            Text(copy.phoneNotice)
            Text(copy.signupTerms)
            TextField(copy.phoneNumber, text: $number)
                .keyboardType(.phonePad).textContentType(.telephoneNumber)
                .textFieldStyle(.roundedBorder).disabled(work != nil)
        } else {
            SecureField(copy.phoneCode, text: $code)
                .keyboardType(.numberPad).textContentType(.oneTimeCode)
                .textFieldStyle(.roundedBorder).disabled(work != nil)
        }
        if referral != nil { Toggle(copy.signupCount, isOn: $count).disabled(work != nil) }
        if failed { Text(challenge == nil ? copy.phoneError : copy.phoneInvalid) }
        JMButton(challenge == nil ? copy.phoneRequest : copy.phoneVerify, fullWidth: true) {
            submit(policy)
        }.disabled(!available || work != nil)
        if work != nil { ProgressView() }
        if challenge != nil || work != nil {
            Button(copy.phoneChange) { clear() }.disabled(work != nil && challenge != nil).frame(minHeight: 44)
        }
        Button(copy.phoneEmail) { clear(); phone = false }
            .disabled(work != nil && challenge != nil).frame(minHeight: 44)
    }

    private func submit(_ policy: PhonePolicy) {
        guard phase == .active, work == nil, available else { return }
        failed = false
        if let challenge {
            guard PhonePolicy.validCode(code) else { failed = true; return }
            let value = code
            code = ""
            let consent = count
            work = Task {
                do {
                    let (account, created) = try await PhoneAuth.confirm(challenge, code: value)
                    try Task.checkCancellation()
                    if let choice = referral?.consume(newAccount: created, consent: consent) {
                        await client.countSignup(token: account.idToken, choice: choice)
                    }
                    try Task.checkCancellation()
                    guard phase == .active else { clear(); return }
                    clear()
                    enter(account)
                } catch {
                    guard !Task.isCancelled else { return }
                    failed = true
                    work = nil
                }
            }
        } else {
            guard let input = PhonePolicy.number(number) else { failed = true; return }
            number = ""
            expiry = Task {
                do { try await Task.sleep(nanoseconds: 300_000_000_000) } catch { return }
                clear()
                failed = true
            }
            work = Task {
                do {
                    let next = try await PhoneAuth.request(input, language: copy.languageCode, policy: policy)
                    try Task.checkCancellation()
                    challenge = next
                } catch {
                    guard !Task.isCancelled else { return }
                    expiry?.cancel()
                    failed = true
                }
                work = nil
            }
        }
    }

    private func clear() {
        expiry?.cancel()
        expiry = nil
        work?.cancel()
        work = nil
        failed = false
        challenge = nil
        count = false
        number = ""
        code = ""
    }
}
