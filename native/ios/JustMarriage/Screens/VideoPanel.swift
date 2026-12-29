import SwiftUI
import LiveKit

@MainActor
struct VideoPanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    let address: ConversationAddress
    let back: () -> Void

    @Environment(\.scenePhase) private var phase
    @StateObject private var session = SupervisedRoom()

    private var message: String {
        switch session.status {
        case .ready: return copy.videoNote
        case .requesting, .waiting: return copy.videoWaiting
        case .live: return copy.videoActive
        case .failed: return copy.videoFailed
        case .ended: return copy.videoEnded
        }
    }

    private var inCall: Bool {
        session.status == .waiting || session.status == .live || session.status == .requesting
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(copy.videoTitle).font(JMFont.sans(19, .bold))
            Text(message)
            if session.status == .ready {
                Button(copy.videoJoin) {
                    if phase == .active { session.start(client: client, account: account, address: address) }
                }.frame(minHeight: 44)
            }
            Button(inCall ? copy.videoLeave : copy.videoClose) {
                session.close()
                back()
            }.frame(minHeight: 44)
            if session.status == .live {
                LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 8) {
                    ForEach(0..<4) { slot in
                        let seat = "seat-\(slot)"
                        if let camera = session.cameras[seat] {
                            VStack(alignment: .leading) {
                                Text(session.seat == seat ? copy.videoYou :
                                    (slot < 2 ? copy.videoParticipant : copy.videoWali))
                                SwiftUIVideoView(camera, layoutMode: .fit)
                                    .aspectRatio(1, contentMode: .fit)
                            }
                        }
                    }
                }
            }
        }
        .onDisappear { session.close() }
        .onChange(of: phase) { state in
            if state == .background || (state != .active && session.status != .requesting && inCall) {
                session.close()
            }
        }
    }
}
