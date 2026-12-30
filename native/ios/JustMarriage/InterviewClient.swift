import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct InterviewClient {
    private struct SignIn: Encodable {
        let email: String
        let password: String
        let returnSecureToken = true
    }
    private struct Input<T: Encodable>: Encodable { let data: T }
    private struct Response<T: Decodable>: Decodable { let result: T }
    private struct ListResult: Decodable { let answers: [InterviewAnswer] }
    private struct History: Decodable { let profile: String }
    private struct Receipt: Decodable { let success: Bool; let revision: String }

    let videoHost: String
    let voiceHost: String
    private let project: String
    private let webKey: String
    private let removalProject: String

    init(bundle: Bundle = .main) {
        removalProject = bundle.object(forInfoDictionaryKey: "JMDeletionSandboxProject") as? String ?? ""
        videoHost = bundle.object(forInfoDictionaryKey: "JMVideoSandboxHost") as? String ?? ""
        voiceHost = bundle.object(forInfoDictionaryKey: "JMVoiceSandboxHost") as? String ?? ""
        project = bundle.object(forInfoDictionaryKey: "JMSandboxProject") as? String ?? ""
        webKey = bundle.object(forInfoDictionaryKey: "JMSandboxWebKey") as? String ?? ""
    }

    var configured: Bool {
        project.wholeMatch(of: #/[a-z][a-z0-9-]{4,28}[a-z0-9]/#) != nil &&
            webKey.wholeMatch(of: #/[A-Za-z0-9_-]{20,128}/#) != nil
    }

    private func post<T: Encodable, Result: Decodable>(_ address: String, _ body: T, token: String? = nil,
                                                      language: String? = nil) async throws -> Result {
        guard configured, let url = URL(string: address), url.scheme == "https" else { throw URLError(.badURL) }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 20)
        request.httpMethod = "POST"
        request.httpBody = try JSONEncoder().encode(body)
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let language { request.setValue(language, forHTTPHeaderField: "X-Firebase-Locale") }
        if let token { request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        let session = URLSession(configuration: .ephemeral, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (data, response) = try await session.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw URLError(.badServerResponse) }
        return try JSONDecoder().decode(Result.self, from: data)
    }

    private func call<T: Encodable, R: Decodable>(_ name: String, _ data: T, token: String,
                                                  group: String = "marriageFunctions") async throws -> R {
        let url = "https://us-central1-\(project).cloudfunctions.net/\(group)-\(name)"
        let response: Response<R> = try await post(url, Input(data: data), token: token)
        return response.result
    }

    private struct AlertReceipt: Decodable { let enabled: Bool }

    func reviewAlerts(token: String, disable: ReviewAlerts? = nil) async throws -> ReviewAlerts {
        if let disable {
            guard let request = disable.optOut else { throw URLError(.badServerResponse) }
            let receipt: AlertReceipt = try await call("setReviewAlerts", request, token: token)
            guard !receipt.enabled else { throw URLError(.badServerResponse) }
        }
        let state: ReviewAlerts = try await call("getReviewAlerts", [String: String](), token: token)
        guard state.valid else { throw URLError(.badServerResponse) }
        return state
    }

    func video(token: String, revision: String) async throws -> VideoAdmission {
        let url = "https://us-central1-\(project).cloudfunctions.net/livekitToken"
        let response: Response<VideoAdmission> = try await post(url, Input(data: ["revision": revision]), token: token)
        return response.result
    }

    func signIn(email: String, password: String) async throws -> InterviewAccount {
        try await authenticate("signInWithPassword", email, password)
    }

    func signUp(email: String, password: String) async throws -> InterviewAccount {
        try await authenticate("signUp", email, password)
    }

    private func authenticate(_ operation: String, _ email: String, _ password: String) async throws -> InterviewAccount {
        let input = SignIn(email: email.trimmingCharacters(in: .whitespacesAndNewlines), password: password)
        let auth: InterviewAccount = try await post("https://identitytoolkit.googleapis.com/v1/accounts:" + operation + "?key=" + webKey, input)
        guard !auth.idToken.isEmpty, !auth.localId.isEmpty else { throw URLError(.userAuthenticationRequired) }
        return auth
    }

    private struct SetupResult: Decodable { let success: Bool }
    private struct MailResult: Decodable { let email: String }
    private struct Verification: Decodable { let status: IdentityStep; let url: String? }

    func countSignup(token: String, choice: SignupReferral.Choice) async {
        let _: SignupReferral.Receipt? = try? await call("recordReferral", choice, token: token, group: "userFunctions")
    }

    func setup(token: String, name: AccountName) async throws {
        let result: SetupResult = try await call("updateUserProfile", AccountSetup(name),
                                                 token: token, group: "userFunctions")
        guard result.success else { throw URLError(.badServerResponse) }
    }

    func sendVerification(token: String, language: String) async throws {
        let address = "https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key=" + webKey
        let result: MailResult = try await post(address, ["requestType": "VERIFY_EMAIL", "idToken": token],
                                               language: language)
        guard !result.email.isEmpty else { throw URLError(.badServerResponse) }
    }

    func identity(token: String) async throws -> IdentityStep {
        let result: Verification = try await call("getIdentityStatus", [String: String](), token: token,
                                                   group: "identityVerificationFunctions")
        return result.status
    }

    func startVerification(token: String) async throws -> URL? {
        let result: Verification = try await call("createIdentityVerificationSession", [String: String](),
                                                   token: token, group: "identityVerificationFunctions")
        guard result.status == .requiresInput else { return nil }
        guard let value = result.url, let url = IdentityStep.verificationLink(value) else { throw URLError(.badURL) }
        return url
    }

    var removalEnabled: Bool { configured && AccountRemoval.enabled(project: project, configured: removalProject) }

    func removalIntent(account: InterviewAccount, confirmed: Bool) -> AccountRemoval? {
        guard configured else { return nil }
        return AccountRemoval(project: project, configured: removalProject, owner: account.localId, confirmed: confirmed)
    }

    func checkRemoval(account: InterviewAccount) async throws -> String {
        guard removalEnabled else { throw URLError(.badURL) }
        let result: AccountRemoval.Readiness = try await call("checkAccountRemoval", [String: String](),
                                                             token: account.idToken, group: "userFunctions")
        return result.projectId
    }

    func remove(account: InterviewAccount, intent: AccountRemoval, projectId: String) async throws {
        guard removalEnabled, projectId == project, intent.allows(projectId: projectId, currentOwner: account.localId)
        else { throw URLError(.userAuthenticationRequired) }
        try Task.checkCancellation()
        let url = "https://identitytoolkit.googleapis.com/v1/accounts:delete?key=" + webKey
        let receipt: AccountRemoval.Receipt = try await post(url, ["idToken": account.idToken])
        guard receipt.removed else { throw URLError(.badServerResponse) }
    }

    func participation(token: String, change: Participation? = nil) async throws -> Participation {
        if let change {
            let receipt: Participation = try await call("setNetworkParticipation",
                Participation.Choice(current: change), token: token, group: "userFunctions")
            guard change.accepts(receipt) else { throw URLError(.badServerResponse) }
            return receipt
        }
        return try await call("getNetworkParticipation", [String: String](), token: token, group: "userFunctions")
    }

    private struct WaliReceipt: Decodable { let code: String? }

    func relationships(token: String) async throws -> WaliExchange {
        let result: WaliExchange = try await call("manageWali", ["action": "list"], token: token)
        guard result.valid else { throw URLError(.badServerResponse) }
        return result
    }

    func exchange(token: String, request: WaliRequest) async throws -> String? {
        let receipt: WaliReceipt = try await call("manageWali", request, token: token)
        guard request.accepts(code: receipt.code) else { throw URLError(.badServerResponse) }
        return receipt.code
    }

    private struct MatchSummary: Decodable { let answered: Int }

    func introductions(account: InterviewAccount, review: Bool) async throws -> Introductions {
        var answered: Int?
        if !review {
            let summary: MatchSummary = try await call("getMatchSummary", [String: String](), token: account.idToken)
            answered = summary.answered
        }
        let method = review ? "getWaliReviews" : "getMatchOverview"
        let rows: [Introduction] = try await call(method, [String: String](), token: account.idToken)
        let result = Introductions(answered: answered, rows: rows)
        guard result.valid(owner: account.localId, review: review) else { throw URLError(.badServerResponse) }
        return result
    }

    func conversation(token: String, address: ConversationAddress) async throws -> ConversationPage {
        let page: ConversationPage = try await call("getSupervisedChatMessages", address, token: token)
        guard address.accepts(page) else { throw URLError(.badServerResponse) }
        return page
    }

    func send(token: String, request: OutgoingMessage) async throws {
        let reply: OutgoingMessage.Receipt = try await call("sendSupervisedChatMessage", request, token: token)
        guard request.accepts(reply) else { throw URLError(.badServerResponse) }
    }

    func decide(account: InterviewAccount, request: DecisionRequest) async throws {
        let receipt: DecisionRequest.Receipt = try await call(request.method, request, token: account.idToken)
        guard request.accepts(receipt) else { throw URLError(.badServerResponse) }
    }

    private struct PreferenceResult: Decodable { let preferences: PartnerPreferences? }
    private struct PreferenceReceipt: Decodable { let revision: String }

    func preferences(token: String) async throws -> PreferenceDraft {
        let result: PreferenceResult = try await call("getPartnerPreferences", [String: String](),
                                                       token: token, group: "userFunctions")
        let draft = PreferenceDraft(result.preferences)
        guard result.preferences == nil || draft.valid else { throw URLError(.badServerResponse) }
        return draft
    }

    func savePreferences(token: String, change: PreferenceChange) async throws {
        let result: PreferenceReceipt = try await call("setPartnerPreferences", change,
                                                        token: token, group: "userFunctions")
        guard result.revision == change.updated.revision else { throw URLError(.badServerResponse) }
    }

    func start(token: String, language: String) async throws -> InterviewTicket {
        try await call("startVoiceInterview", ["language": language], token: token)
    }

    private struct VoiceIdentity: Decodable { let verified: Bool }

    func checkInterviewIdentity(token: String, sessionId: String) async throws -> Bool {
        let reply: VoiceIdentity = try await call("checkInterviewIdentity", ["sessionId": sessionId], token: token)
        return reply.verified
    }

    func history(token: String, sessionId: String) async throws -> String {
        let history: History = try await call("getReviewableAnswers", ["sessionId": sessionId], token: token)
        return history.profile
    }

    func answers(token: String, sessionId: String? = nil) async throws -> [InterviewAnswer] {
        let data = sessionId.map { ["sessionId": $0] } ?? [:]
        let list: ListResult = try await call("getReviewableAnswers", data, token: token)
        return list.answers
    }

    func save(token: String, confirmation: Confirmation) async throws -> String {
        let receipt: Receipt = try await call("updateUserAnswers", confirmation, token: token)
        guard receipt.success else { throw URLError(.badServerResponse) }
        return receipt.revision
    }
}
