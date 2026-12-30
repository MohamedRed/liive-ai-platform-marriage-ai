import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

func relay(_ message: [String: Any]) throws -> [String: Any] {
    let data = try JSONSerialization.data(withJSONObject: message)
    FileHandle.standardOutput.write(data + Data([10]))
    guard let line = readLine(), let body = try JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any]
    else { throw URLError(.cannotParseResponse) }
    return body
}

final class LocalProtocol: URLProtocol {
    static var configuration: URLSessionConfiguration {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [LocalProtocol.self]
        return config
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        do {
            guard let url = request.url, url.scheme == "https", request.httpMethod == "POST",
                  request.value(forHTTPHeaderField: "Content-Type") == "application/json",
                  let body = request.httpBody else { throw URLError(.badURL) }
            let reply = try relay(["url": url.absoluteString, "body": try JSONSerialization.jsonObject(with: body),
                                   "auth": request.value(forHTTPHeaderField: "Authorization") ?? ""])
            guard let status = reply["status"] as? Int,
                  let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil),
                  let payload = reply["body"] else { throw URLError(.badServerResponse) }
            let data = try JSONSerialization.data(withJSONObject: payload)
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    override func stopLoading() {}
}

func step(_ name: String) throws {
    guard try relay(["step": name])["ok"] as? Bool == true else { throw URLError(.cancelled) }
}

func denied(_ block: () async throws -> Void) async throws {
    do { try await block() } catch URLError.badServerResponse { return }
    throw URLError(.userAuthenticationRequired)
}

private extension InterviewClient {
    func openDraft(_ owner: InterviewAccount, _ ticket: InterviewTicket) async throws -> AnswerReview {
        let rows = try await answers(token: owner.idToken, sessionId: ticket.sessionId)
        let access = VoiceAccess(owner: owner.localId, room: ticket.room)
        precondition(access.allows("agent", room: ticket.room, local: owner.localId, peer: "agent",
                                   connection: "test-connection", isAgent: true))
        let fields = ["requestId": UUID().uuidString.lowercased(), "questionId": "weekend",
                      "section": "Family", "question": rows[0].question, "answer": "Unconfirmed speech"]
        let payload = String(decoding: try JSONEncoder().encode(fields), as: UTF8.self)
        return access.take(payload)!.open(rows, session: ticket.sessionId, now: 0)!
    }

    func saveTwice(_ token: String, _ original: AnswerReview, _ value: String) async throws {
        var draft = original
        let update = draft.confirm(value, now: 1)!
        let revision = try await save(token: token, confirmation: update)
        precondition(!draft.finish(success: false, receipt: nil))
        let retry = draft.confirm(value, now: 2)!
        let duplicate = try await save(token: token, confirmation: retry)
        precondition(duplicate == revision && draft.finish(success: true, receipt: revision))
    }

    func exercise(first: Bool) async throws {
        let owner = try await signIn(email: readLine()!, password: readLine()!)
        let token = owner.idToken
        guard try await identity(token: token) == .verified else { throw URLError(.userAuthenticationRequired) }
        let row = try await answers(token: token)[0]
        let initial = try await participation(token: token)
        var empty = try await preferences(token: token)
        precondition(!empty.valid && !initial.enabled && row.revision == "legacy")
        empty.youngest = "٢٣"
        empty.oldest = "35"
        empty.home = .uppsala
        empty.incoming = true
        empty.relocate = true
        empty.distance = "64"
        let edit = empty.prepare()!
        var previous: (String, Confirmation)?
        try step("opened")
        if first {
            try await savePreferences(token: token, change: edit)
            try await savePreferences(token: token, change: edit)
            let ticket = try await start(token: token, language: "sv")
            let current = try await checkInterviewIdentity(token: token, sessionId: ticket.sessionId)
            precondition(ticket.valid("room.example.invalid") && current)
            let voice = try await openDraft(owner, ticket)
            let emptyHistory = try await history(token: token, sessionId: ticket.sessionId)
            precondition(emptyHistory == "[]")
            try await saveTwice(token, voice, "En promenad vid sjön.")
            var pending = try await openDraft(owner, ticket)
            previous = (ticket.sessionId, pending.confirm("Replaced session", now: 1)!)
            let joined = try await participation(token: token, change: initial)
            let left = try await participation(token: token, change: joined)
            precondition(joined.enabled && !left.enabled)
        }
        try step("written")
        if !first {
            var stale = AnswerReview(edit: row, now: 0)
            let obsolete = stale.confirm("Obsolete", now: 1)!
            try await denied { _ = try await save(token: token, confirmation: obsolete) }
            try await denied { try await savePreferences(token: token, change: edit) }
            try await denied { _ = try await participation(token: token, change: initial) }
            let current = try await answers(token: token)[0]
            var fresh = try await preferences(token: token)
            precondition(fresh.valid && fresh.incoming && fresh.relocate && fresh.youngest == "23")
            precondition(current.answer == "En promenad vid sjön.")
            fresh.home = .stockholm
            try await savePreferences(token: token, change: fresh.prepare()!)
            let ticket = try await start(token: token, language: "ar")
            let active = try await checkInterviewIdentity(token: token, sessionId: ticket.sessionId)
            precondition(ticket.valid("room.example.invalid") && active)
            let confirmed = try await history(token: token, sessionId: ticket.sessionId)
            precondition(confirmed.contains("En promenad vid sjön.") && !confirmed.contains("Unconfirmed speech"))
            try await saveTwice(token, AnswerReview(edit: current, now: 0), "زيارة المكتبة.")
        }
        try step("updated")
        if let (session, update) = previous {
            try await denied { _ = try await checkInterviewIdentity(token: token, sessionId: session) }
            try await denied { _ = try await history(token: token, sessionId: session) }
            try await denied { _ = try await save(token: token, confirmation: update) }
        }
        let final = try await answers(token: token)[0]
        let saved = try await preferences(token: token)
        let choice = try await participation(token: token)
        precondition(saved.home == .stockholm && !saved.incoming && !saved.relocate)
        precondition(!choice.enabled && final.answer == "زيارة المكتبة.")
        let alerts = try await reviewAlerts(token: token)
        let exchange = try await relationships(token: token)
        precondition(!alerts.enabled && alerts.valid && exchange.verified)
        var draft = AnswerReview(edit: final, now: 0)
        let pending = draft.confirm("Late edit", now: 1)!
        try step("revoke")
        let status = try await identity(token: token)
        precondition(status != .verified)
        try await denied { _ = try await answers(token: token) }
        try await denied { _ = try await save(token: token, confirmation: pending) }
        try step("done")
    }
}

@main enum EmulatorClient {
    static func main() async throws {
        let bundle = Bundle(path: CommandLine.arguments[1])!
        let client = InterviewClient(bundle: bundle)
        let role = CommandLine.arguments[2]
        if role == "first" || role == "second" {
            try await client.exercise(first: role == "first")
        } else {
            let owner = try await client.signIn(email: readLine()!, password: readLine()!)
            try await client.introductionCheck(role, owner)
        }
    }
}
