import Foundation

enum PilotCity: String, Codable {
    case uppsala, stockholm
    var other: PilotCity { self == .uppsala ? .stockholm : .uppsala }
}

struct PartnerPreferences: Codable {
    struct AgeRange: Codable { let min: Int; let max: Int }
    struct Geography: Codable {
        let home: PilotCity
        let maxDistanceKm: Int
        let relocateTo: [PilotCity]
        let acceptIncoming: Bool
    }
    let revision: String
    let ageRange: AgeRange
    let geography: Geography
}

struct PreferenceChange: Encodable {
    let expectedRevision: String?
    let updated: PartnerPreferences
    enum CodingKeys: String, CodingKey { case expectedRevision, requestId, ageRange, geography }

    func encode(to encoder: Encoder) throws {
        var row = encoder.container(keyedBy: CodingKeys.self)
        try row.encode(expectedRevision, forKey: .expectedRevision)
        try row.encode(updated.revision, forKey: .requestId)
        try row.encode(updated.ageRange, forKey: .ageRange)
        try row.encode(updated.geography, forKey: .geography)
    }
}

struct PreferenceDraft: Equatable {
    var youngest = ""
    var oldest = ""
    var distance = ""
    var home: PilotCity? {
        didSet {
            if oldValue != home { relocate = false; incoming = false }
        }
    }
    var relocate = false
    var incoming = false
    private var revision: String?

    init(_ current: PartnerPreferences? = nil) {
        guard let current else { return }
        revision = current.revision
        youngest = String(current.ageRange.min)
        oldest = String(current.ageRange.max)
        distance = String(current.geography.maxDistanceKm)
        home = current.geography.home
        relocate = current.geography.relocateTo.contains(current.geography.home.other)
        incoming = current.geography.acceptIncoming
    }

    private func number(_ text: String) -> Int? {
        guard (1...4).contains(text.count) else { return nil }
        var value = 0
        for character in text {
            guard character.unicodeScalars.count == 1, let scalar = character.unicodeScalars.first,
                  scalar.properties.numericType == .decimal, let digit = character.wholeNumberValue else { return nil }
            value = value * 10 + digit
        }
        return value
    }

    var valid: Bool {
        guard home != nil, let min = number(youngest), let max = number(oldest),
              let km = number(distance) else { return false }
        return (18...119).contains(min) && (min...119).contains(max) && (0...1000).contains(km)
    }

    func prepare() -> PreferenceChange? {
        guard valid, let home, let min = number(youngest), let max = number(oldest),
              let km = number(distance) else { return nil }
        let updated = PartnerPreferences(
            revision: UUID().uuidString.lowercased(), ageRange: .init(min: min, max: max),
            geography: .init(home: home, maxDistanceKm: km, relocateTo: relocate ? [home.other] : [],
                             acceptIncoming: incoming)
        )
        return PreferenceChange(expectedRevision: revision, updated: updated)
    }
}
