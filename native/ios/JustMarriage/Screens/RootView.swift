import SwiftUI
import UIKit

struct RootView: View {
    @StateObject private var app: AppState
    private let visualScreen: VisualParityScreen?

    init(visualScreen: VisualParityScreen? = VisualParityLaunch.processScreen()) {
        self.visualScreen = visualScreen
        _app = StateObject(wrappedValue: AppState(
            initialTab: visualScreen?.tab ?? .profile,
            onboarded: visualScreen != nil
        ))
        let appearance = UITabBarAppearance()
        appearance.configureWithOpaqueBackground()
        appearance.backgroundColor = UIColor(JMColor.white)
        appearance.stackedLayoutAppearance.selected.iconColor = UIColor(JMColor.primary)
        appearance.stackedLayoutAppearance.selected.titleTextAttributes = [.foregroundColor: UIColor(JMColor.primary)]
        appearance.stackedLayoutAppearance.normal.iconColor = UIColor(JMColor.ink400)
        appearance.stackedLayoutAppearance.normal.titleTextAttributes = [.foregroundColor: UIColor(JMColor.ink500)]
        UITabBar.appearance().standardAppearance = appearance
        UITabBar.appearance().scrollEdgeAppearance = appearance
    }

    var body: some View {
        ZStack {
            if visualScreen == .onboarding {
                OnboardingView().environmentObject(app)
            } else if visualScreen == .verification {
                VerifyView(autoFocus: false)
            } else if visualScreen == .chat {
                ChatView()
            } else if visualScreen == .membership {
                MembershipView()
            } else if visualScreen == .guarantee {
                GuaranteeView()
            } else {
                TabView(selection: $app.tab) {
                    CounselorHomeView(
                        initialMode: visualScreen == nil || visualScreen == .talkType ? .text : .voice,
                        preview: visualScreen != nil,
                        initialListening: visualScreen != .talkIdle
                    )
                    .tag(AppTab.talk)
                    .tabItem { Label(app.language.talk, systemImage: "mic.fill") }
                    Group {
                        if visualScreen == nil { ParticipationView(tab: .matches) }
                        else { MatchmakingView(initialShowDetail: visualScreen == .matchDetail) }
                    }
                    .tag(AppTab.matches)
                        .tabItem { Label(app.language.accountMatches, systemImage: "heart.fill") }
                    Group {
                        if visualScreen == nil { AccountView() } else { ProfileQuestionnaireView() }
                    }
                    .tag(AppTab.profile)
                        .tabItem { Label(app.language.accountProfile, systemImage: "person.fill") }
                    Group {
                        if visualScreen == nil { ParticipationView(tab: .wali) } else { WaliView() }
                    }
                    .tag(AppTab.wali)
                        .tabItem { Label(app.language.accountWali, systemImage: "shield.lefthalf.filled") }
                    Group {
                        if visualScreen == nil { ParticipationView() } else { SettingsView() }
                    }
                    .tag(AppTab.settings)
                        .tabItem { Label(app.language.accountSettings, systemImage: "gearshape.fill") }
                }
                .tint(JMColor.primary)
                .environmentObject(app)
                .environment(\.layoutDirection, app.language == .arabic ? .rightToLeft : .leftToRight)
            }
        }
    }
}
