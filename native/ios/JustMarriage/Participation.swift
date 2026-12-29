import Foundation

struct Participation: Decodable {
    let enabled: Bool
    let revision: UUID?

    func accepts(_ receipt: Participation) -> Bool {
        receipt.enabled != enabled && receipt.revision != nil && receipt.revision != revision
    }

    struct Choice: Encodable {
        let current: Participation

        enum CodingKeys: String, CodingKey { case enabled, consentVersion, expectedRevision }

        func encode(to encoder: Encoder) throws {
            var row = encoder.container(keyedBy: CodingKeys.self)
            try row.encode(!current.enabled, forKey: .enabled)
            if !current.enabled {
                try row.encode("unified-network-v1", forKey: .consentVersion)
                try row.encode(current.revision?.uuidString.lowercased(), forKey: .expectedRevision)
            }
        }
    }
}

struct ReviewAlerts: Decodable {
    let enabled: Bool
    let revision: String

    struct Disable: Encodable {
        let enabled = false
        let revision: String
    }

    var valid: Bool { revision.wholeMatch(of: #/[a-f0-9]{64}/#) != nil }
    var optOut: Disable? { enabled && valid ? Disable(revision: revision) : nil }
}
