import Foundation

final class SignupReferral {
    struct Choice: Encodable {
        let code: String
        let consent = true
    }

    struct Receipt: Decodable { let received: Bool }

    private var code: String?

    init?(_ link: String, host: String) {
        guard host.utf8.count <= 253,
              host.wholeMatch(of: #/([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}/#) != nil else {
            return nil
        }
        let prefix = "https://" + host + "/auth/firebase/sign-up#ref="
        guard link.hasPrefix(prefix) else { return nil }
        let value = String(link.dropFirst(prefix.count))
        guard value.wholeMatch(of: #/[a-f0-9]{48}/#) != nil else { return nil }
        code = value
    }

    func consume(newAccount: Bool, consent: Bool) -> Choice? {
        defer { discard() }
        guard newAccount, consent, let code else { return nil }
        return Choice(code: code)
    }

    func discard() { code = nil }
}

extension ReviewLanguage {
    var signupCount: String {
        ["Let Just Married count my signup for this link. Optional.",
         "Låt Just Married räkna min registrering för den här länken. Frivilligt.",
         "Autoriser Just Married à compter mon inscription pour ce lien. Facultatif.",
         "أسمح لـ Just Married باحتساب تسجيلي ضمن إحصاءات هذا الرابط. اختياري."][rawValue]
    }
}
