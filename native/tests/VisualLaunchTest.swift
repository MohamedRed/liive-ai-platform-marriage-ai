import Foundation

@main
struct VisualLaunchTest {
    static func main() {
        let launch = VisualParityLaunch.processScreen { _ in nil }
        #if DEBUG
        precondition(launch == .matchDetail && launch?.tab == .matches)
        #else
        precondition(launch == nil)
        #endif
        for name in ["JMSandboxProject", "JMSandboxWebKey", "JMReferralHost",
                     "JMPhoneSandboxProject", "JMVoiceSandboxHost", "JMVideoSandboxHost"] {
            precondition(VisualParityLaunch.processScreen { $0 == name ? "configured" : nil } == nil)
        }
        print("Swift launch policy passed")
    }
}
