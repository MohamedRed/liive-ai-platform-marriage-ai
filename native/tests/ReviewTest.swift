import Foundation

@main struct ReviewTest {
    static func main() throws {
        let alertRevision = String(repeating: "a", count: 64)
        let alerts = ReviewAlerts(enabled: true, revision: alertRevision)
        let alertBody = try JSONSerialization.jsonObject(with: JSONEncoder().encode(alerts.optOut)) as! NSDictionary
        precondition(alertBody == ["enabled": false, "revision": alertRevision] as NSDictionary)
        precondition(ReviewAlerts(enabled: false, revision: alertRevision).optOut == nil)
        precondition(ReviewAlerts(enabled: true, revision: "bad").optOut == nil)
        checkPhone()
        checkVideo()
        try checkSignupReferral()
        try checkWaliExchange()
        precondition(!AccountRemoval.enabled(project: "", configured: ""))
        precondition(AccountRemoval(project: "demo", configured: "else", owner: "owner", confirmed: true) == nil)
        precondition(AccountRemoval(project: "demo", configured: "demo", owner: "owner", confirmed: false) == nil)
        let intent = AccountRemoval(project: "demo", configured: "demo", owner: "owner", confirmed: true)!
        precondition(!intent.allows(projectId: "demo", currentOwner: "other"))
        precondition(!intent.allows(projectId: "else", currentOwner: "owner"))
        precondition(intent.allows(projectId: "demo", currentOwner: "owner"))
        precondition(AccountRemoval.Receipt(kind: "identitytoolkit#DeleteAccountResponse").removed)
        precondition(!AccountRemoval.Receipt(kind: "unexpected").removed)
        let name = AccountName("  First ", "  Last ")!
        let encoded = try JSONEncoder().encode(AccountSetup(name))
        let profile = try JSONSerialization.jsonObject(with: encoded) as! NSDictionary
        precondition(profile == ["displayName": "First Last", "name": ["firstName": "First", "lastName": "Last"]])
        precondition(AccountName("  ", "Last") == nil)
        precondition(AccountName("First", String(repeating: "😀", count: 41)) == nil)
        let safeLink = "https://verify.stripe.com/start/test"
        precondition(IdentityStep.verificationLink(safeLink)?.absoluteString == safeLink)
        for invalid in ["http://verify.stripe.com/start", "https://verify.stripe.com.evil.test/start",
                        "https://verify.stripe.com@evil.test/start", "https://verify.stripe.com:444/start",
                        "https://verify.stripe.com/"] {
            precondition(IdentityStep.verificationLink(invalid) == nil)
        }
        for step in ["verify_contact", "underage", "processing", "verified"] {
            precondition(IdentityStep(rawValue: step)?.canStart == false)
        }
        for step in ["start", "expired", "requires_input", "canceled", "redacted", "incomplete"] {
            precondition(IdentityStep(rawValue: step)?.canStart == true)
        }
        precondition(IdentityStep(rawValue: "unknown") == nil)
        let row = InterviewAnswer(questionId: "Q1", question: "Fictional question", answer: "Old", revision: "legacy")
        var review = AnswerReview(edit: row, now: 1)
        precondition(review.confirm("  ", now: 1) == nil)
        precondition(review.confirm(String(repeating: "a", count: 2001), now: 2) == nil)
        precondition(review.confirm(String(repeating: "😀", count: 1001), now: 2) == nil)
        let payload = review.confirm("  Edited  ", now: 2)!
        let fields = try JSONSerialization.jsonObject(with: JSONEncoder().encode(payload)) as! NSDictionary
        precondition(fields == ["expectedRevision": "legacy", "source": "profile", "answer": "Edited",
                                "confirmed": true, "questionId": "Q1", "requestId": payload.requestId])
        precondition(review.confirm("Edited", now: 3) == nil)
        precondition(!review.finish(success: false, receipt: nil))
        precondition(review.confirm("Changed", now: 4) == nil)
        precondition(review.confirm("Edited", now: 5)?.requestId == payload.requestId)
        precondition(!review.finish(success: true, receipt: "other"))
        precondition(review.confirm("Edited", now: 6)?.requestId == payload.requestId)
        precondition(review.finish(success: true, receipt: payload.requestId))
        precondition(review.confirm("Edited", now: 7) == nil)
        let proposal = VoiceProposal(sessionId: "session", requestId: "request", section: "family")
        func voice() -> AnswerReview {
            AnswerReview(question: "Fictional question", questionId: "Q2", revision: nil, proposal: proposal, now: 0)
        }
        var discarded = voice()
        discarded.discard()
        precondition(discarded.confirm("spoken yes", now: 1) == nil)
        var timeout = voice()
        precondition(timeout.confirm("Edited", now: 120) == nil)
        precondition(timeout.confirm("Edited", now: 1) == nil)
        var last = voice()
        let input = last.confirm("إجابة", now: 119.9)!
        let data = try JSONSerialization.jsonObject(with: JSONEncoder().encode(input)) as! NSDictionary
        precondition(data == ["source": "voice", "expectedRevision": NSNull(), "confirmed": true,
                             "questionId": "Q2", "question": "Fictional question", "section": "family",
                             "requestId": "request", "sessionId": "session", "answer": "إجابة"])
        last.discard()
        precondition(!last.finish(success: true, receipt: input.requestId))
        func change(_ state: Participation) throws -> NSDictionary {
            let bytes = try JSONEncoder().encode(Participation.Choice(current: state))
            return try JSONSerialization.jsonObject(with: bytes) as! NSDictionary
        }
        let initial = Participation(enabled: false, revision: nil)
        let join = try change(initial)
        precondition(join == ["enabled": true, "consentVersion": "unified-network-v1", "expectedRevision": NSNull()])
        let participating = Participation(enabled: true, revision: UUID())
        precondition(initial.accepts(participating))
        let leave = try change(participating)
        precondition(leave == ["enabled": false])
        precondition(!participating.accepts(initial) && !participating.accepts(participating))
        precondition(!participating.accepts(Participation(enabled: false, revision: participating.revision)))
        let withdrawn = Participation(enabled: false, revision: UUID())
        let rejoin = try change(withdrawn)
        precondition(participating.accepts(withdrawn))
        precondition(rejoin["expectedRevision"] as? String == withdrawn.revision?.uuidString.lowercased())
        try voiceAccess()
        try preferences()
        try introductionChecks()
        print("Swift account, review, voice, participation, preferences, wali exchange, introductions and messages passed")
    }
}

private func voiceAccess() throws {
    let request = "48eb7b9c-0488-4daf-b4a4-ab51c9ca5e1d"
    let room = "jm-interview-" + request
    let host = "voice.example.org"
    func ticket(_ url: String) -> InterviewTicket {
        InterviewTicket(url: url, accessToken: "synthetic", room: room, sessionId: request)
    }
    precondition(ticket("wss://" + host + "/").valid(host))
    for url in ["ws://" + host, "wss://" + host + "/path", "wss://" + host + "@other.example", "wss://" + host + ".example"] {
        precondition(!ticket(url).valid(host))
    }
    precondition(!ticket("wss://").valid(""))
    let gate = VoiceAccess(owner: "owner", room: room)
    let fields = ["requestId": request, "section": "family", "questionId": "Q1",
                  "question": "Fictional question", "answer": "إجابة"]
    func encode(_ fields: [String: String]) throws -> String {
        String(decoding: try JSONEncoder().encode(fields), as: UTF8.self)
    }
    let payload = try encode(fields)
    precondition(gate.take(payload) == nil)
    func allowed(_ caller: String = "agent", local: String = "owner", name: String = room,
                 sid: String = "A", kind: Bool = true) -> Bool {
        gate.allows(caller, room: name, local: local, peer: "agent", connection: sid, isAgent: kind)
    }
    precondition(!allowed("stranger") && !allowed(local: "other") && !allowed(name: "other"))
    precondition(!allowed(kind: false) && !allowed(sid: "") && !gate.bound)
    precondition(allowed() && !allowed(sid: "B") && !allowed(kind: false))
    precondition(!gate.allows("other", room: room, local: "owner", peer: "other", connection: "A", isAgent: true))
    for (key, value) in [("answer", " "), ("answer", String(repeating: "😀", count: 1001)),
                         ("question", String(repeating: "a", count: 501)), ("section", String(repeating: "a", count: 81)),
                         ("questionId", "__proto__"), ("requestId", "invalid"), ("sessionId", "injected")] {
        var invalid = fields
        invalid[key] = value
        let text = try encode(invalid)
        precondition(gate.take(text) == nil)
    }
    precondition(gate.take("{\"question\":3}") == nil)
    let draft = gate.take(payload)!
    precondition(gate.take(payload) == nil)
    func row(_ section: String = "family", _ question: String = "Fictional question") -> InterviewAnswer {
        InterviewAnswer(questionId: "Q1", question: question, answer: "Old", revision: "legacy", section: section)
    }
    precondition(draft.open([], session: request, now: 0) == nil)
    precondition(draft.open([row("other")], session: request, now: 0) == nil)
    precondition(draft.open([row("family", "changed")], session: request, now: 0) == nil)
    var review = draft.open([row()], session: "session", now: 42)!
    let confirmed = review.confirm("Edited", now: 44)!
    precondition(confirmed.requestId == request && confirmed.expectedRevision == "legacy")
    precondition(confirmed.sessionId == "session" && confirmed.answer == "Edited")
    gate.close()
    precondition(!allowed() && gate.take(payload.replacingOccurrences(of: request, with: UUID().uuidString.lowercased())) == nil)
}

private func preferences() throws {
    var draft = PreferenceDraft()
    draft.youngest = "١٨"
    draft.oldest = "119"
    draft.distance = "٠"
    precondition(draft.prepare() == nil)
    draft.home = .stockholm
    draft.relocate = true
    draft.incoming = true
    let first = draft.prepare()!
    let input = try JSONSerialization.jsonObject(with: JSONEncoder().encode(first)) as! NSDictionary
    precondition(input["expectedRevision"] is NSNull && input["requestId"] as? String == first.updated.revision)
    precondition(input["ageRange"] as? [String: Int] == ["min": 18, "max": 119])
    let geography = input["geography"] as! NSDictionary
    precondition(geography == ["home": "stockholm", "maxDistanceKm": 0,
                                "relocateTo": ["uppsala"], "acceptIncoming": true])
    draft = PreferenceDraft(first.updated)
    draft.home = .stockholm
    precondition(draft.incoming && draft.relocate)
    draft.home = .uppsala
    draft.distance = "1000"
    precondition(!draft.incoming && !draft.relocate)
    let next = draft.prepare()!
    precondition(next.expectedRevision == first.updated.revision && next.updated.revision != first.updated.revision)
    precondition(next.updated.geography.relocateTo.isEmpty)
    for distance in ["", "-1", "1.5", "1001", "+1", " 28"] {
        draft.distance = distance
        precondition(draft.prepare() == nil)
    }
    draft.distance = "64"
    for (low, high) in [("17", "34"), ("18", "120"), ("29", "28")] {
        draft.youngest = low
        draft.oldest = high
        precondition(draft.prepare() == nil)
    }
}

private func introductionChecks() throws {
    let revision = String(repeating: "a", count: 64)
    func row(_ fields: [String: Any]) throws -> Introduction {
        let input = ["revision": revision, "introduced": false] as [String: Any]
        let data = try JSONSerialization.data(withJSONObject: input.merging(fields) { _, value in value })
        return try JSONDecoder().decode(Introduction.self, from: data)
    }
    func encoded(_ change: DecisionRequest) throws -> NSDictionary {
        try JSONSerialization.jsonObject(with: JSONEncoder().encode(change)) as! NSDictionary
    }
    let first = try row(["id": "peer", "compatibility": 89.5, "accepted": false])
    precondition(first.valid(owner: "owner", review: false) && !first.valid(owner: "owner", review: true))
    precondition(!first.valid(owner: "peer", review: false))
    let yes = first.request(.accept)!
    let accept = try encoded(yes)
    precondition(yes.method == "acceptMatch" && accept == ["matchedUserId": "peer", "revision": revision])
    precondition(yes.accepts(.init(status: "accepted", recorded: nil, matchedUserId: nil, targetUserId: nil)))
    let no = first.request(.end)!
    precondition(no.method == "declineMatch")
    precondition(!no.accepts(.init(status: "declined", recorded: nil, matchedUserId: "other", targetUserId: nil)))
    let block = try encoded(first.request(.block)!)
    precondition(block == ["targetUserId": "peer"])
    let accepted = try row(["id": "peer", "accepted": true])
    precondition(accepted.valid(owner: "owner", review: false) && accepted.request(.accept) == nil)
    precondition(accepted.request(.end)?.method == "unmatch")
    let review = try row(["userId": "owner", "matchedUserId": "peer", "approved": false])
    precondition(review.valid(owner: "wali", review: true) && !review.valid(owner: "owner", review: true))
    precondition(!review.valid(owner: "wali", review: false) && review.request(.block) == nil)
    precondition(review.request(.blockAndReport) == nil)
    let report = first.request(.blockAndReport)!
    let target = try encoded(report)
    precondition(report.method == "blockAndReportMarriageUser" && target == block)
    precondition(!report.accepts(.init(status: "blocked", recorded: nil, matchedUserId: nil, targetUserId: "peer")))
    precondition(report.accepts(.init(status: "blocked_and_reported", recorded: nil, matchedUserId: nil, targetUserId: "peer")))
    precondition(first.conversation == nil && review.conversation == nil && accepted.conversation == nil)
    let memberChat = try row(["id": "peer", "accepted": true, "introduced": true]).conversation!
    let waliChat = try row(["userId": "owner", "matchedUserId": "peer", "approved": true, "introduced": true]).conversation!
    let read = try JSONSerialization.jsonObject(with: JSONEncoder().encode(waliChat)) as! NSDictionary
    precondition(read == ["matchedUserId": "peer", "userId": "owner", "revision": revision])
    precondition(waliChat.readOnly && waliChat.prepare("text") == nil)
    precondition(memberChat.prepare("  ") == nil && memberChat.prepare(String(repeating: "😀", count: 1001)) == nil)
    let sending = memberChat.prepare(" Hi ")!
    let payload = try JSONSerialization.jsonObject(with: JSONEncoder().encode(sending)) as! NSDictionary
    precondition(payload == ["matchedUserId": "peer", "message": "Hi", "revision": revision,
                             "idempotencyKey": sending.idempotencyKey])
    precondition(sending.idempotencyKey != memberChat.prepare("Hi")!.idempotencyKey)
    precondition(sending.accepts(.init(status: "sent", chatId: memberChat.chatId, messageId: revision)))
    precondition(!sending.accepts(.init(status: "sent", chatId: "other", messageId: revision)))
    let message = ConversationPage.Entry(id: "message", body: "Text", fromParticipant: true)
    precondition(memberChat.accepts(ConversationPage(chatId: memberChat.chatId, messages: [message])))
    precondition(!memberChat.accepts(ConversationPage(chatId: "other", messages: [message])))
    precondition(!memberChat.accepts(ConversationPage(chatId: memberChat.chatId, messages: [message, message])))
    let approve = try encoded(review.request(.accept)!)
    precondition(approve == ["userId": "owner", "matchedUserId": "peer", "revision": revision, "approve": true])
    precondition(review.request(.end)?.approve == false)
    let premature = try row(["id": "peer", "compatibility": 81, "accepted": false, "introduced": true])
    let badScore = try row(["id": "peer", "compatibility": 101, "accepted": false])
    precondition(!premature.valid(owner: "owner", review: false) && !badScore.valid(owner: "owner", review: false))
    precondition(!Introductions(answered: 2, rows: [first, first]).valid(owner: "owner", review: false))
    precondition(!Introductions(answered: 0, rows: [review]).valid(owner: "wali", review: true))
}

private func checkWaliExchange() throws {
    let ref = String(repeating: "a", count: 64)
    let code = String(repeating: "aB_1-0", count: 4)
    func fields(_ request: WaliRequest) throws -> NSDictionary {
        try JSONSerialization.jsonObject(with: JSONEncoder().encode(request)) as! NSDictionary
    }
    let newAccount = WaliExchange(wali: false, verified: false, canClaim: true, assignments: [])
    precondition(newAccount.begin(.uncle, code: "") == nil)
    precondition(newAccount.begin(.uncle, code: code + "x") == nil)
    let claim = try fields(newAccount.begin(.uncle, code: code)!)
    precondition(claim == ["action": "claim", "relationship": "uncle", "code": code, "waliOnly": true])
    let owner = WaliExchange(wali: false, verified: true, canClaim: false, assignments: [])
    let invite = owner.begin(.brother, code: "")!
    let invitation = try fields(invite)
    precondition(invitation == ["action": "invite", "relationship": "brother"])
    precondition(invite.accepts(code: code) && !invite.accepts(code: nil) && !invite.accepts(code: "wrong"))
    precondition(owner.begin(.brother, code: code) == nil)
    let row = WaliAssignment(reference: ref, relationship: .uncle, stage: .answered)
    let pending = WaliExchange(wali: false, verified: true, canClaim: false, assignments: [row])
    precondition(pending.act(row) == nil && owner.act(row, remove: true) == nil)
    let confirm = try fields(pending.act(row, code: code)!)
    precondition(confirm == ["action": "confirm", "reference": ref, "code": code, "confirmRelationship": true])
    let expired = WaliExchange(wali: true, verified: false, canClaim: true, assignments: [row])
    precondition(expired.act(row) == nil && !expired.claim && !expired.review)
    let end = try fields(expired.act(row, remove: true)!)
    precondition(end == ["action": "remove", "reference": ref])
    let wali = WaliExchange(wali: true, verified: true, canClaim: true, assignments: [row])
    let attest = try fields(wali.act(row)!)
    precondition(attest == ["action": "attest", "reference": ref, "confirmRelationship": true])
    precondition(!wali.review && wali.act(row, code: code) == nil)
    let active = WaliAssignment(reference: ref, relationship: .uncle, stage: .linked)
    let linked = WaliExchange(wali: true, verified: true, canClaim: true, assignments: [active])
    precondition(linked.review && linked.act(active) == nil && linked.act(active, remove: true) != nil)
    precondition(!WaliExchange(wali: true, verified: true, canClaim: true, assignments: [row, row]).valid)
    precondition(!WaliExchange(wali: false, verified: true, canClaim: true, assignments: []).valid)
}
