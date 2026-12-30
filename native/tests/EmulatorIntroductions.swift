import Foundation

private extension InterviewClient {
    func link(_ token: String, review: Bool, sideA: Bool) async throws {
        let initial = try await relationships(token: token)
        var invite = ["step": "invited"]
        if !review {
            precondition(initial.invite)
            invite["code"] = try await exchange(token: token, request: initial.begin(.father, code: "")!)
        }
        let received = try relay(invite)
        if review {
            precondition(initial.claim)
            let claim = initial.begin(.father, code: received["code"] as! String)!
            _ = try await exchange(token: token, request: claim)
        }
        try step("claimed")
        var response = ["step": "attested"]
        if review {
            let claimed = try await relationships(token: token)
            precondition(claimed.verified && claimed.wali && !claimed.review)
            response["code"] = try await exchange(token: token, request: claimed.act(claimed.assignments[0])!)
        }
        let answer = try relay(response)
        if !review {
            let current = try await relationships(token: token)
            let confirm = current.act(current.assignments[0], code: answer["code"] as! String)!
            _ = try await exchange(token: token, request: confirm)
            var draft = try await preferences(token: token)
            draft.youngest = "26"
            draft.oldest = "31"
            draft.distance = "64"
            draft.home = sideA ? .uppsala : .stockholm
            try await savePreferences(token: token, change: draft.prepare()!)
            let settings = try await participation(token: token)
            let joined = try await participation(token: token, change: settings)
            precondition(joined.enabled)
        }
        try step("linked")
        let linked = try await relationships(token: token)
        precondition(linked.review == review && linked.assignments.count == 1 && linked.assignments[0].stage == .linked)
    }
}

extension InterviewClient {
    func introductionCheck(_ role: String, _ owner: InterviewAccount) async throws {
        let review = role.hasPrefix("wali")
        let sideA = role.hasSuffix("A")
        let token = owner.idToken
        try await link(token, review: review, sideA: sideA)

        func current() async throws -> Introduction {
            let result = try await introductions(account: owner, review: review)
            precondition(result.rows.count == 1)
            return result.rows[0]
        }
        func agree(_ row: Introduction) async throws {
            let request = row.request(.accept)!
            try await decide(account: owner, request: request)
            try await decide(account: owner, request: request)
        }

        let initial = try await introductions(account: owner, review: review)
        if review {
            precondition(initial.rows.isEmpty && initial.answered == nil)
        } else {
            let row = initial.rows[0]
            precondition(initial.answered == 0 && row.compatibility == 84 && !row.recorded && row.conversation == nil)
            if sideA { try await agree(row) }
        }
        try step("firstAccepted")
        let partial = try await introductions(account: owner, review: review)
        precondition(review ? partial.rows.isEmpty : partial.rows[0].recorded == sideA)
        try step("private")
        if role == "memberB" { try await agree(initial.rows[0]) }
        try step("mutual")
        if role == "waliA" { try await agree(current()) }
        try step("firstReviewed")
        let pending = try await current()
        precondition(!pending.introduced && pending.conversation == nil && pending.recorded == (!review || sideA))
        try await denied { _ = try await video(token: token, revision: pending.revision) }
        try step("isolated")
        if role == "waliB" { try await agree(pending) }
        try step("approved")

        let approved = try await current()
        let address = approved.conversation!
        let grant = try await video(token: token, revision: approved.revision)
        precondition(grant.valid(host: "video.example.invalid", expected: approved.revision, wali: review))
        precondition(address.readOnly == review && approved.revision == pending.revision)
        let first = "En promenad vid sjön?"
        let second = "نعم، يوم السبت."
        if review { precondition(address.prepare("Read only") == nil) }
        if role == "memberA" {
            let message = address.prepare(first)!
            try await send(token: token, request: message)
            try await send(token: token, request: message)
        }
        try step("sent")
        if role == "memberB" {
            let page = try await conversation(token: token, address: address)
            precondition(page.messages.count == 1 && page.messages[0].body == first)
            try await send(token: token, request: address.prepare(second)!)
        }
        try step("replied")
        let rows = try await conversation(token: token, address: address).messages
        precondition(rows.map(\.body) == [first, second])
        precondition(rows.map(\.fromParticipant) == [sideA, !sideA])
        switch try relay(["step": "checked"])["action"] as? String {
        case "end":
            try await decide(account: owner, request: approved.request(.end)!)
        case "report":
            let request = approved.request(.blockAndReport)!
            try await decide(account: owner, request: request)
            try await decide(account: owner, request: request)
        case "remove":
            let linked = try await relationships(token: token)
            let remove = linked.act(linked.assignments[0], remove: true)!
            _ = try await exchange(token: token, request: remove)
        case "wait": break
        default: preconditionFailure("Unknown test action")
        }
        try step("closed")
        let closed = try await introductions(account: owner, review: review)
        precondition(closed.rows.isEmpty)
        try await denied { _ = try await video(token: token, revision: approved.revision) }
        try await denied { _ = try await conversation(token: token, address: address) }
        if !review {
            try await denied { try await send(token: token, request: address.prepare("Too late")!) }
        }
        try step("done")
    }
}
