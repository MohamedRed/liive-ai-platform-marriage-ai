import Foundation
import FirebaseCore
import FirebaseAuth

@MainActor
enum PhoneAuth {
    private static let name = "JustMarriedPhone"
    private static var service: Auth?
    private static var confirming = false

    static func configuration(bundle: Bundle = .main) -> PhonePolicy? {
        func value(_ key: String) -> String { bundle.object(forInfoDictionaryKey: key) as? String ?? "" }
        let types = bundle.object(forInfoDictionaryKey: "CFBundleURLTypes") as? [[String: Any]] ?? []
        let schemes = types.compactMap { $0["CFBundleURLSchemes"] as? [String] }.flatMap { $0 }
        return PhonePolicy(project: value("JMSandboxProject"), enabled: value("JMPhoneSandboxProject"),
                           appID: value("JMPhoneAppID"), key: value("JMSandboxWebKey"), schemes: schemes)
    }

    static func handle(_ url: URL) {
        _ = service?.canHandle(url)
    }

    static func request(_ number: String, language: String, policy: PhonePolicy) async throws -> String {
        guard PhonePolicy.number(number) == number, !confirming else { throw URLError(.cancelled) }
        if service == nil {
            let options = FirebaseOptions(googleAppID: policy.appID, gcmSenderID: policy.sender)
            options.apiKey = policy.key
            options.projectID = policy.project
            FirebaseApp.configure(name: name, options: options)
            guard let app = FirebaseApp.app(name: name) else { throw URLError(.cannotConnectToHost) }
            service = Auth.auth(app: app)
        }
        guard let service else { throw URLError(.cancelled) }
        try service.signOut()
        service.languageCode = language
        let provider = PhoneAuthProvider.provider(auth: service)
        let challenge = try await provider.verifyPhoneNumber(number, uiDelegate: nil)
        guard !challenge.isEmpty else { throw URLError(.badServerResponse) }
        return challenge
    }

    static func confirm(_ id: String, code: String) async throws -> (InterviewAccount, Bool) {
        guard let service, !confirming, !id.isEmpty, PhonePolicy.validCode(code) else { throw URLError(.cancelled) }
        confirming = true
        defer { confirming = false }
        let credential = PhoneAuthProvider.provider(auth: service)
            .credential(withVerificationID: id, verificationCode: code)
        do {
            let result = try await service.signIn(with: credential)
            try Task.checkCancellation()
            let token = try await result.user.getIDToken()
            guard !token.isEmpty, !result.user.uid.isEmpty, result.user.phoneNumber?.isEmpty == false,
                  service.currentUser?.uid == result.user.uid else { throw URLError(.badServerResponse) }
            let account = InterviewAccount(idToken: token, localId: result.user.uid)
            try service.signOut()
            return (account, result.additionalUserInfo?.isNewUser == true)
        } catch {
            try service.signOut()
            throw error
        }
    }
}
