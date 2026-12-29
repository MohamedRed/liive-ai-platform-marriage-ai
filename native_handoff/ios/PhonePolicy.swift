import Foundation

struct PhonePolicy {
    let project: String
    let appID: String
    let key: String
    let sender: String

    init?(project: String, enabled: String, appID: String, key: String, schemes: [String]) {
        guard project == enabled, project.wholeMatch(of: #/[a-z][a-z0-9-]{4,28}[a-z0-9]/#) != nil,
              let match = appID.wholeMatch(of: #/1:([0-9]{1,20}):ios:[a-f0-9]{16,64}/#),
              key.wholeMatch(of: #/[a-zA-Z0-9_-]{20,128}/#) != nil,
              schemes.contains("app-" + appID.replacingOccurrences(of: ":", with: "-")) else { return nil }
        self.project = project
        self.appID = appID
        self.key = key
        sender = String(match.1)
    }

    static func number(_ input: String) -> String? {
        let value = input.replacing(#/[\s()-]/#, with: "")
        return value.wholeMatch(of: #/\+[1-9][0-9]{7,14}/#) != nil ? value : nil
    }

    static func validCode(_ input: String) -> Bool {
        input.wholeMatch(of: #/[0-9]{6}/#) != nil
    }
}
