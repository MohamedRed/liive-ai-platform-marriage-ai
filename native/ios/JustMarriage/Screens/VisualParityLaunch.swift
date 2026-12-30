import Foundation

enum AppTab: Hashable { case talk, matches, profile, wali, settings }

enum VisualParityScreen: String {
    case onboarding
    case talkActive = "talk-active"
    case talkIdle = "talk-idle"
    case talkType = "talk-type"
    case matches
    case matchDetail = "match-detail"
    case profile
    case wali
    case verification
    case chat
    case settings
    case membership
    case guarantee

    var tab: AppTab? {
        switch self {
        case .talkActive, .talkIdle, .talkType:
            return .talk
        case .matches, .matchDetail:
            return .matches
        case .profile:
            return .profile
        case .wali:
            return .wali
        case .settings:
            return .settings
        case .onboarding, .verification, .chat, .membership, .guarantee:
            return nil
        }
    }
}

enum VisualParityLaunch {
    static func processScreen(setting: (String) -> String? = {
        Bundle.main.object(forInfoDictionaryKey: $0) as? String
    }) -> VisualParityScreen? {
        #if DEBUG
        let settings = ["JMSandboxProject", "JMSandboxWebKey", "JMReferralHost",
                        "JMPhoneSandboxProject", "JMVoiceSandboxHost", "JMVideoSandboxHost"]
        guard settings.allSatisfy({ (setting($0) ?? "").isEmpty }) else { return nil }
        let args = ProcessInfo.processInfo.arguments
        if let index = args.firstIndex(of: "-visual-screen"), args.indices.contains(index + 1) {
            return parse(args[index + 1])
        }
        if let raw = ProcessInfo.processInfo.environment["VISUAL_SCREEN"] {
            return parse(raw)
        }
        #endif
        return nil
    }

    static func parse(_ raw: String?) -> VisualParityScreen? {
        guard let normalized = raw?.trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased()
            .replacingOccurrences(of: "_", with: "-")
        else { return nil }
        return VisualParityScreen(rawValue: normalized)
    }
}
