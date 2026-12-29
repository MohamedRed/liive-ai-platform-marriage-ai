// RootView.swift — tab navigation + onboarding gate for Just Marriage (SwiftUI).
import SwiftUI
import UIKit

struct RootView: View {
    @StateObject private var app: AppState
    private let visualScreen: VisualParityScreen?

    init(visualScreen: VisualParityScreen? = VisualParityLaunch.processScreen()) {
        self.visualScreen = visualScreen
        _app = StateObject(wrappedValue: AppState(
            initialTab: visualScreen?.tab ?? .talk,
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
                    .tabItem { Label("Talk", systemImage: "mic.fill") }
                    Group {
                        if visualScreen == nil { ParticipationView(tab: .matches) }
                        else { MatchmakingView(initialShowDetail: visualScreen == .matchDetail) }
                    }
                    .tag(AppTab.matches)
                        .tabItem { Label("Matches", systemImage: "heart.fill") }
                    ProfileQuestionnaireView().tag(AppTab.profile)
                        .tabItem { Label("Profile", systemImage: "person.fill") }
                    Group {
                        if visualScreen == nil { ParticipationView(tab: .wali) } else { WaliView() }
                    }
                    .tag(AppTab.wali)
                        .tabItem { Label("Wali", systemImage: "shield.lefthalf.filled") }
                    Group {
                        if visualScreen == nil { ParticipationView() } else { SettingsView() }
                    }
                    .tag(AppTab.settings)
                        .tabItem { Label("Settings", systemImage: "gearshape.fill") }
                }
                .tint(JMColor.primary)
                .environmentObject(app)
            }

            if visualScreen == nil && !app.onboarded {
                OnboardingView().environmentObject(app)
                    .transition(.move(edge: .trailing))
                    .zIndex(2)
            }
        }
        .animation(JMMotion.easeOut, value: app.onboarded)
    }
}
