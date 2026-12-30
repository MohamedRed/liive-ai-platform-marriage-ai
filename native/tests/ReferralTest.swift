import Foundation

func checkSignupReferral() throws {
    let host = "signup.example.invalid"
    let code = String(repeating: "a9", count: 24)
    let path = "/auth/firebase/sign-up#ref=" + code
    let valid = "https://" + host + path
    for invalid in ["http://" + host + path, "https://other.test" + path,
                    "https://user@" + host + path, "https://" + host + ":443" + path,
                    "https://" + host + "/auth/firebase/sign-up?ref=" + code,
                    valid + "&next=1", valid + "#", String(valid.dropLast()), valid.uppercased()] {
        precondition(SignupReferral(invalid, host: host) == nil)
    }
    precondition(SignupReferral(valid, host: "") == nil)
    for (fresh, agree) in [(false, false), (false, true), (true, false), (true, true)] {
        let offer = SignupReferral(valid, host: host)!
        let choice = offer.consume(newAccount: fresh, consent: agree)
        precondition((choice != nil) == (fresh && agree))
        if let choice {
            let data = try JSONSerialization.jsonObject(with: JSONEncoder().encode(choice)) as! NSDictionary
            precondition(data == ["code": code, "consent": true])
        }
        precondition(offer.consume(newAccount: true, consent: true) == nil)
    }
    let canceled = SignupReferral(valid, host: host)!
    canceled.discard()
    precondition(canceled.consume(newAccount: true, consent: true) == nil)
}
