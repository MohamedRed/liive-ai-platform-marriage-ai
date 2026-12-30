import Foundation

struct InterviewAccount: Decodable {
    let idToken: String
    let localId: String
}

private func validUUID(_ value: String) -> Bool {
    value.wholeMatch(of: #/[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}/#) != nil
}

struct InterviewTicket: Decodable {
    let url: String
    let accessToken: String
    let room: String
    let sessionId: String

    static func configured(_ host: String) -> Bool {
        host.utf8.count <= 253 &&
            host.wholeMatch(of: #/([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}/#) != nil
    }

    func valid(_ host: String) -> Bool {
        let prefix = "jm-interview-"
        return Self.configured(host) && (url == "wss://\(host)" || url == "wss://\(host)/") &&
            !accessToken.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
            room.hasPrefix(prefix) && validUUID(String(room.dropFirst(prefix.count))) && validUUID(sessionId)
    }
}

struct VoiceDraft: Decodable {
    let requestId: String
    let questionId: String
    let section: String
    let question: String
    let answer: String

    func open(_ rows: [InterviewAnswer], session: String, now: TimeInterval) -> AnswerReview? {
        let row = rows.first { $0.questionId == questionId }
        if let row {
            guard row.question == question, row.section == section else { return nil }
        } else if questionId.wholeMatch(of: #/L3_[0-9a-f]{64}/#) == nil { return nil }
        let proposal = VoiceProposal(sessionId: session, requestId: requestId, section: section)
        return AnswerReview(question: question, questionId: questionId, revision: row?.revision,
                            proposal: proposal, now: now)
    }
}

final class VoiceAccess {
    private let owner: String
    private let issuedRoom: String
    private var identity: String?
    private var sid: String?
    private var closed = false
    private var seen = Set<String>()
    var bound: Bool { identity != nil }

    init(owner: String, room: String) {
        self.owner = owner
        issuedRoom = room
    }

    func allows(_ caller: String?, room: String?, local: String?, peer: String?,
                connection: String?, isAgent: Bool) -> Bool {
        guard !closed, !owner.isEmpty, owner == local, issuedRoom == room, isAgent,
              let peer, !peer.isEmpty, let connection, !connection.isEmpty,
              peer != local, caller == peer else { return false }
        if identity == nil {
            identity = peer
            sid = connection
        }
        return identity == peer && sid == connection
    }

    func take(_ payload: String) -> VoiceDraft? {
        let invalid = ["__proto__", "constructor", "toString", "valueOf", "hasOwnProperty", "isPrototypeOf",
                       "propertyIsEnumerable", "toLocaleString", "__defineGetter__", "__defineSetter__",
                       "__lookupGetter__", "__lookupSetter__"]
        guard !closed, bound, payload.utf8.count <= 14000 else { return nil }
        let data = Data(payload.utf8)
        guard let fields = try? JSONDecoder().decode([String: String].self, from: data), fields.count == 5,
              fields.values.allSatisfy({ !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }),
              let draft = try? JSONDecoder().decode(VoiceDraft.self, from: data),
              validUUID(draft.requestId), !invalid.contains(draft.questionId),
              draft.questionId.wholeMatch(of: #/[A-Za-z0-9_-]{1,128}/#) != nil,
              draft.question.utf16.count <= 500, draft.section.utf16.count <= 80,
              draft.answer.utf16.count <= 2000, seen.insert(draft.requestId).inserted else { return nil }
        return draft
    }

    func close() { closed = true }
}
