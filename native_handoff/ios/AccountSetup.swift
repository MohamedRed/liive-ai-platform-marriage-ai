import Foundation

struct AccountName: Encodable {
    let firstName: String
    let lastName: String

    init?(_ first: String, _ last: String) {
        firstName = first.trimmingCharacters(in: .whitespacesAndNewlines)
        lastName = last.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (1...80).contains(firstName.utf16.count), (1...80).contains(lastName.utf16.count) else { return nil }
    }
}

struct AccountSetup: Encodable {
    let name: AccountName
    let displayName: String
    init(_ name: AccountName) {
        self.name = name
        displayName = name.firstName + " " + name.lastName
    }
}

enum IdentityStep: String, Decodable {
    case verifyContact = "verify_contact"
    case start, processing, underage, incomplete, redacted, canceled, expired, verified
    case requiresInput = "requires_input"

    var canStart: Bool {
        switch self {
        case .start, .requiresInput, .incomplete, .redacted, .canceled, .expired: return true
        default: return false
        }
    }

    static func verificationLink(_ value: String) -> URL? {
        guard value.hasPrefix("https://verify.stripe.com/"), !value.contains("\\"),
              let url = URL(string: value), url.scheme == "https", url.host == "verify.stripe.com",
              url.user == nil, url.password == nil, url.port == nil, url.path.count > 1 else { return nil }
        return url
    }
}
