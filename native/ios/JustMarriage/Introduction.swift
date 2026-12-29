import Foundation

enum IntentChoice { case accept, end, block, blockAndReport }

struct Introduction: Decodable, Identifiable {
    private let idFromServer: String?
    private let matchedUserId: String?
    private let userId: String?
    private let accepted: Bool?
    private let approved: Bool?
    let revision: String
    let compatibility: Double?
    let introduced: Bool
    var id: String { revision }
    var wali: Bool { userId != nil }
    var recorded: Bool { (wali ? approved : accepted) == true }
    private var counterpart: String? { wali ? matchedUserId : idFromServer }

    enum CodingKeys: String, CodingKey {
        case idFromServer = "id"
        case userId, matchedUserId, accepted, approved, revision, compatibility, introduced
    }

    func valid(owner: String, review: Bool) -> Bool {
        guard review == wali, !owner.isEmpty, let counterpart, !counterpart.isEmpty, owner != counterpart,
              owner != userId, userId != counterpart, revision.wholeMatch(of: #/[0-9a-f]{64}/#) != nil,
              !introduced || recorded else { return false }
        if review {
            return userId?.isEmpty == false && idFromServer == nil && approved != nil &&
                compatibility == nil && accepted == nil
        }
        guard matchedUserId == nil, approved == nil, accepted != nil else { return false }
        if let compatibility { return (0...100).contains(compatibility) }
        return recorded
    }

    var conversation: ConversationAddress? {
        guard introduced, recorded, let counterpart else { return nil }
        return ConversationAddress(matchedUserId: counterpart, revision: revision, userId: userId)
    }

    func request(_ choice: IntentChoice) -> DecisionRequest? {
        guard let counterpart else { return nil }
        if choice == .block || choice == .blockAndReport {
            guard !wali else { return nil }
            let method = choice == .blockAndReport ? "blockAndReportMarriageUser" : "blockMarriageUser"
            return DecisionRequest(method: method, targetUserId: counterpart)
        }
        let positive = choice == .accept
        if positive && recorded { return nil }
        if let userId {
            return DecisionRequest(method: "reviewIntroduction", matchedUserId: counterpart, revision: revision,
                                   userId: userId, approve: positive)
        }
        return DecisionRequest(method: positive ? "acceptMatch" : (recorded ? "unmatch" : "declineMatch"),
                               matchedUserId: counterpart, revision: revision)
    }
}

struct DecisionRequest: Encodable {
    let method: String
    var matchedUserId: String?
    var revision: String?
    var userId: String?
    var approve: Bool?
    var targetUserId: String?

    enum CodingKeys: String, CodingKey { case matchedUserId, revision, userId, approve, targetUserId }

    struct Receipt: Decodable {
        let status: String?
        let recorded: Bool?
        let matchedUserId: String?
        let targetUserId: String?
    }

    func accepts(_ receipt: Receipt) -> Bool {
        switch method {
        case "acceptMatch": return receipt.status == "accepted"
        case "declineMatch": return receipt.status == "declined" && receipt.matchedUserId == matchedUserId
        case "unmatch": return receipt.status == "unmatched" && receipt.matchedUserId == matchedUserId
        case "reviewIntroduction": return receipt.recorded == true
        case "blockAndReportMarriageUser": return receipt.status == "blocked_and_reported" && receipt.targetUserId == targetUserId
        case "blockMarriageUser": return receipt.status == "blocked" && receipt.targetUserId == targetUserId
        default: return false
        }
    }
}

struct Introductions {
    let answered: Int?
    let rows: [Introduction]

    func valid(owner: String, review: Bool) -> Bool {
        guard review ? answered == nil : (answered ?? -1) >= 0 else { return false }
        return rows.allSatisfy { $0.valid(owner: owner, review: review) } &&
            Set(rows.map { $0.revision }).count == rows.count
    }
}
