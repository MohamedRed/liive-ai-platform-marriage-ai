import Foundation

func checkPhone() {
    let id = "1:123456:ios:" + String(repeating: "a", count: 24)
    let scheme = "app-" + id.replacingOccurrences(of: ":", with: "-")
    func configured(_ project: String, _ app: String, _ schemes: [String]) -> PhonePolicy? {
        PhonePolicy(project: "demo-project", enabled: project, appID: app, key: String(repeating: "x", count: 32),
                    schemes: schemes)
    }
    precondition(configured("demo-project", id, [scheme])?.sender == "123456")
    precondition(configured("", id, [scheme]) == nil && configured("other-project", id, [scheme]) == nil)
    precondition(configured("demo-project", id, ["wrong"]) == nil)
    precondition(configured("demo-project", id.replacingOccurrences(of: "ios", with: "android"), [scheme]) == nil)
    precondition(PhonePolicy.number("+1 (202) 555-0145") == "+12025550145")
    for number in ["123", "+1202555", "+0000000000", "+1234567890123456", "+12025550145ext"] {
        precondition(PhonePolicy.number(number) == nil)
    }
    precondition(PhonePolicy.validCode("001234"))
    for code in ["12345", "1234567", "123 45", "12345a", "123456\n"] {
        precondition(!PhonePolicy.validCode(code))
    }
}
