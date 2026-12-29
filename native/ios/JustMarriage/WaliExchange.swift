import Foundation

enum WaliRelation: String, Codable, CaseIterable { case father, brother, uncle, other }
enum WaliStage: String, Decodable { case invited, claimed, answered, linked }

struct WaliAssignment: Decodable, Identifiable {
    let reference: String
    let relationship: WaliRelation?
    let stage: WaliStage
    var id: String { reference }
}

struct WaliRequest: Encodable {
    let action: String
    var reference: String?
    var relationship: WaliRelation?
    var code: String?
    var waliOnly: Bool?
    var confirmRelationship: Bool?

    static func validCode(_ value: String) -> Bool {
        value.wholeMatch(of: #/[A-Za-z0-9_-]{24}/#) != nil
    }

    func accepts(code: String?) -> Bool {
        if action == "invite" || action == "attest" {
            return code.map(Self.validCode) == true
        }
        return code == nil
    }
}

struct WaliExchange: Decodable {
    let wali: Bool
    let verified: Bool
    let canClaim: Bool
    let assignments: [WaliAssignment]

    var valid: Bool {
        guard Set(assignments.map(\.reference)).count == assignments.count,
              wali || (assignments.count <= 1 && (!canClaim || (!verified && assignments.isEmpty))) else {
            return false
        }
        return assignments.allSatisfy {
            $0.reference.wholeMatch(of: #/[a-f0-9]{64}/#) != nil && (!wali || $0.stage != .invited)
        }
    }

    var invite: Bool { !wali && verified && assignments.isEmpty }
    var claim: Bool { canClaim && assignments.allSatisfy { $0.stage == .linked } }
    var review: Bool { wali && verified && assignments.contains { $0.stage == .linked } }

    func begin(_ kind: WaliRelation, code: String) -> WaliRequest? {
        guard valid else { return nil }
        if claim && WaliRequest.validCode(code) {
            return WaliRequest(action: "claim", relationship: kind, code: code, waliOnly: true)
        }
        if invite && code.isEmpty { return WaliRequest(action: "invite", relationship: kind) }
        return nil
    }

    func act(_ row: WaliAssignment, code: String = "", remove: Bool = false) -> WaliRequest? {
        guard valid, let current = assignments.first(where: { $0.reference == row.reference }) else { return nil }
        if remove { return WaliRequest(action: "remove", reference: current.reference) }
        guard verified, current.relationship != nil, current.stage == .answered || current.stage == .claimed else {
            return nil
        }
        if wali && code.isEmpty {
            return WaliRequest(action: "attest", reference: current.reference, confirmRelationship: true)
        }
        guard !wali, current.stage == .answered, WaliRequest.validCode(code) else { return nil }
        return WaliRequest(action: "confirm", reference: current.reference, code: code, confirmRelationship: true)
    }
}
