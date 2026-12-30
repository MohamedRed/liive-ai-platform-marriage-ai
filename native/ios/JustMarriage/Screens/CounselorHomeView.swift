// CounselorHomeView.swift — voice-first home with a Talk / Type toggle (SwiftUI).
import SwiftUI

struct CounselorHomeView: View {
    @EnvironmentObject var app: AppState
    enum Mode { case voice, text }
    @State private var mode: Mode
    private var language: ReviewLanguage { app.language }
    private let preview: Bool
    @State private var listening: Bool
    @State private var notificationNotice: String? = nil

    init(initialMode: Mode = .text, preview: Bool = false, initialListening: Bool = false) {
        self.preview = preview
        _mode = State(initialValue: initialMode)
        _listening = State(initialValue: initialListening)
    }

    var body: some View {
        ZStack {
            JMColor.ink900.ignoresSafeArea()
            VStack(spacing: JMSpace.x4) {
                if preview {
                    header
                } else {
                    Text("Just Married")
                        .font(JMFont.sans(20, .bold))
                        .foregroundColor(.white)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                if preview, let notificationNotice {
                    Text(notificationNotice)
                        .font(JMFont.sans(12, .semibold))
                        .foregroundColor(.white.opacity(0.72))
                        .frame(maxWidth: .infinity, alignment: .trailing)
                }
                toggle
                if mode == .voice && preview {
                    voiceBody
                } else {
                    Picker(language.label, selection: $app.language) {
                        ForEach(ReviewLanguage.allCases, id: \.self) { Text($0.label).tag($0) }
                    }
                    .tint(JMColor.white)
                    AnswerReviewPanel(copy: language, voiceMode: mode == .voice)
                }
            }
            .padding(JMSpace.x5)
        }
    }

    private var header: some View {
        HStack {
            JMBrandWordmark(compact: true)
            Spacer()
            Button {
                notificationNotice = PreviewJustMarriageServices.current.notifications.openNotifications().message
            } label: {
                Image(systemName: "bell.fill")
                    .foregroundColor(.white.opacity(0.88))
                    .frame(width: 38, height: 38)
                    .background(Color.white.opacity(0.08))
                    .clipShape(Circle())
            }
            .buttonStyle(.plain)
        }
    }

    private var toggle: some View {
        HStack(spacing: 4) {
            toggleButton(language.talk, "mic.fill", .voice)
            toggleButton(language.review, "bubble.left.fill", .text)
        }
        .padding(4)
        .background(Color.white.opacity(0.1))
        .clipShape(Capsule())
    }

    private func toggleButton(_ label: String, _ icon: String, _ m: Mode) -> some View {
        Button { withAnimation(JMMotion.easeOut) { mode = m } } label: {
            HStack(spacing: 6) { Image(systemName: icon); Text(label) }
                .font(JMFont.sans(13, .bold))
                .padding(.vertical, 7).padding(.horizontal, 18)
                .background(mode == m ? Color.white : .clear)
                .foregroundColor(mode == m ? JMColor.ink900 : .white.opacity(0.75))
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    private var voiceBody: some View {
        VStack(spacing: JMSpace.x5) {
            Spacer(minLength: 28)
            JMBadge("AI MARRIAGE COUNSELOR", tone: .cyan, uppercased: true)
            voiceOrb
            VStack(spacing: JMSpace.x2) {
                Text(listening ? "Listening..." : "Tap to start your session")
                    .font(JMFont.sans(22, .bold))
                    .foregroundColor(.white)
                    .multilineTextAlignment(.center)
                if listening {
                    Text("“What matters most to you in a spouse?”")
                        .font(JMFont.sans(16, .semibold))
                        .foregroundColor(.white.opacity(0.68))
                        .multilineTextAlignment(.center)
                }
            }
            .frame(maxWidth: 310, minHeight: 72)

            if listening {
                Button { listening = false } label: {
                    HStack(spacing: 8) { Image(systemName: "phone.down.fill"); Text("End session") }
                        .font(JMFont.sans(14, .bold))
                        .foregroundColor(.white)
                        .padding(.vertical, 11).padding(.horizontal, 22)
                        .overlay(Capsule().strokeBorder(Color.white.opacity(0.34), lineWidth: 1.5))
                }
                .buttonStyle(.plain)
            } else {
                JMButton("Start talking", variant: .primary, size: .lg, pill: true, systemIcon: "mic.fill") {
                    listening = true
                }
            }

            Spacer()
            HStack(spacing: JMSpace.x3) {
                shortcut("heart.fill", "Matches", "1 new") { app.tab = .matches }
                shortcut("person.fill", "Profile", "62%") { app.tab = .profile }
            }
        }
    }

    private var voiceOrb: some View {
        ZStack {
            Circle()
                .fill(JMColor.cyanBright.opacity(listening ? 0.18 : 0.08))
                .frame(width: 174, height: 174)
                .blur(radius: 18)
            Circle()
                .fill(JMColor.pink500.opacity(listening ? 0.32 : 0.14))
                .frame(width: 132, height: 132)
                .blur(radius: 12)
            Circle()
                .fill(Color.white.opacity(0.08))
                .frame(width: 116, height: 116)
                .overlay(Circle().strokeBorder(Color.white.opacity(0.12), lineWidth: 1))
            JMVoiceBars(active: listening, tint: JMColor.pink500, height: listening ? 66 : 48)
                .frame(width: 104)
        }
        .frame(width: 190, height: 190)
    }

    private func shortcut(_ icon: String, _ label: String, _ sub: String, _ tap: @escaping () -> Void) -> some View {
        Button(action: tap) {
            HStack(spacing: 12) {
                Image(systemName: icon).font(.system(size: 22)).foregroundColor(JMColor.cyanBright)
                VStack(alignment: .leading, spacing: 1) {
                    Text(label).font(JMFont.sans(15, .bold)).foregroundColor(.white)
                    Text(sub).font(JMFont.sans(12, .semibold)).foregroundColor(.white.opacity(0.7))
                }
                Spacer()
            }
            .padding(14).frame(maxWidth: .infinity)
            .background(Color.white.opacity(0.08))
            .clipShape(RoundedRectangle(cornerRadius: JMRadius.lg))
        }
        .buttonStyle(.plain)
    }
}
