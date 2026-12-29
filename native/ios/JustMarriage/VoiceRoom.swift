import Foundation
import AVFoundation
import LiveKit

@MainActor
final class VoiceRoom: NSObject, RoomDelegate {
    private let client: InterviewClient
    private let account: InterviewAccount
    private let onListening: () -> Void
    private let onReview: (AnswerReview, String) -> Void
    private let onEnded: () -> Void
    private var work: Task<Void, Never>?
    private var timeout: Task<Void, Never>?
    private var channel: Room?
    private var access: VoiceAccess?
    private var pending: CheckedContinuation<String, Never>?
    private var reading = false
    private var closed = false
    private var live = false

    init(client: InterviewClient, account: InterviewAccount, onListening: @escaping () -> Void,
         onReview: @escaping (AnswerReview, String) -> Void, onEnded: @escaping () -> Void) {
        self.client = client
        self.account = account
        self.onListening = onListening
        self.onReview = onReview
        self.onEnded = onEnded
    }

    func start(_ language: String) {
        guard work == nil, !closed, InterviewTicket.configured(client.voiceHost) else { return }
        work = Task {
            let permitted: Bool = await withCheckedContinuation { reply in
                AVAudioSession.sharedInstance().requestRecordPermission { reply.resume(returning: $0) }
            }
            guard permitted, !closed else { end(); return }
            do {
                let ticket = try await client.start(token: account.idToken, language: language)
                guard ticket.valid(client.voiceHost), !closed else { end(); return }
                access = VoiceAccess(owner: account.localId, room: ticket.room)
                let room = Room(delegate: self)
                channel = room
                let session = ticket.sessionId
                timeout = Task {
                    do { try await Task.sleep(nanoseconds: 45_000_000_000) } catch { return }
                    if !live { end() }
                }
                try await room.registerRpcMethod("verify_identity") { [weak self] call in
                    guard call.payload == "{}" else { return "false" }
                    return await self?.verify(call.callerIdentity.stringValue, session) ?? "false"
                }
                try await room.registerRpcMethod("interview_profile") { [weak self] call in
                    await self?.history(call.callerIdentity.stringValue, session) ?? "unavailable"
                }
                try await room.registerRpcMethod("review_interview_answer") { [weak self] call in
                    guard call.responseTimeout >= 140 else { return "unavailable" }
                    return await self?.propose(call.callerIdentity.stringValue, call.payload, session) ?? "unavailable"
                }
                try Task.checkCancellation()
                try await room.connect(url: ticket.url, token: ticket.accessToken)
                while room.remoteParticipants.isEmpty { try await Task.sleep(nanoseconds: 100_000_000) }
                guard allowed(), try await room.localParticipant.setMicrophone(enabled: true) != nil,
                      allowed() else { end(); return }
                live = true
                timeout?.cancel()
                onListening()
                let until = ProcessInfo.processInfo.systemUptime + 3480
                while allowed(), ProcessInfo.processInfo.systemUptime < until {
                    try await Task.sleep(nanoseconds: 250_000_000)
                }
            } catch {
                // Room and transport errors can contain credentials.
            }
            end()
        }
    }

    private func allowed(_ caller: String? = nil) -> Bool {
        guard !closed, let channel, channel.connectionState == .connected else { return false }
        let participants = channel.remoteParticipants
        guard participants.count == 1, let peer = participants.values.first else { return false }
        let identity = peer.identity?.stringValue
        return access?.allows(caller ?? identity, room: channel.name, local: channel.localParticipant.identity?.stringValue,
                              peer: identity, connection: peer.sid?.stringValue, isAgent: peer.kind == .agent) == true
    }

    var canSubmit: Bool { live && pending != nil && allowed() }

    private func verify(_ caller: String, _ session: String) async -> String {
        guard live, allowed(caller),
              let verified = try? await client.checkInterviewIdentity(token: account.idToken, sessionId: session),
              verified, !Task.isCancelled, allowed(caller) else { return "false" }
        return "true"
    }

    private func history(_ caller: String, _ session: String) async -> String {
        guard allowed(caller), let value = try? await client.history(token: account.idToken, sessionId: session),
              allowed(caller), value.utf8.count <= 14000 else { return "unavailable" }
        return value
    }

    private func propose(_ caller: String, _ payload: String, _ session: String) async -> String {
        guard live, !reading, pending == nil, allowed(caller), let draft = access?.take(payload) else {
            return "unavailable"
        }
        reading = true
        defer { reading = false }
        let started = ProcessInfo.processInfo.systemUptime
        guard let rows = try? await client.answers(token: account.idToken, sessionId: session),
              allowed(caller), !Task.isCancelled, ProcessInfo.processInfo.systemUptime - started < 15,
              let review = draft.open(rows, session: session, now: ProcessInfo.processInfo.systemUptime)
        else { return "unavailable" }
        return await withCheckedContinuation { reply in
            pending = reply
            onReview(review, draft.answer)
        }
    }

    func finish(_ result: String) {
        guard let reply = pending else { return }
        pending = nil
        reply.resume(returning: allowed() ? result : "discarded")
    }

    private func end() {
        guard !closed else { return }
        close()
        onEnded()
    }

    func close() {
        guard !closed else { return }
        closed = true
        access?.close()
        finish("discarded")
        work?.cancel()
        timeout?.cancel()
        guard let room = channel else { return }
        channel = nil
        room.remove(delegate: self)
        Task {
            await room.disconnect()
            await room.unregisterRpcMethod("verify_identity")
            await room.unregisterRpcMethod("interview_profile")
            await room.unregisterRpcMethod("review_interview_answer")
        }
    }

    nonisolated func room(_ room: Room, didUpdateConnectionState state: ConnectionState, from old: ConnectionState) {
        if state == .disconnected || state == .reconnecting { Task { @MainActor in end() } }
    }

    nonisolated func room(_ room: Room, didStartReconnectWithMode mode: ReconnectMode) {
        Task { @MainActor in end() }
    }

    nonisolated func room(_ room: Room, participantDidDisconnect participant: RemoteParticipant) {
        Task { @MainActor in end() }
    }

    nonisolated func room(_ room: Room, participantDidConnect participant: RemoteParticipant) {
        Task { @MainActor in if live && !allowed() { end() } }
    }
}
