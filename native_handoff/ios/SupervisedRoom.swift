import AVFoundation
import Foundation
import LiveKit
import SwiftUI

@MainActor
final class SupervisedRoom: NSObject, ObservableObject, RoomDelegate {
    enum Status { case ready, requesting, waiting, live, failed, ended }
    @Published private(set) var status = Status.ready
    @Published private(set) var cameras: [String: VideoTrack] = [:]
    private(set) var seat = ""
    private var channel: Room?
    private var gate: VideoAccess?
    private var work: Task<Void, Never>?
    private var timeout: Task<Void, Never>?
    private var closed = false

    func start(client: InterviewClient, account: InterviewAccount, address: ConversationAddress) {
        guard !closed, status == .ready, InterviewTicket.configured(client.videoHost) else { return }
        status = .requesting
        work = Task {
            guard await AVCaptureDevice.requestAccess(for: .video), !closed,
                  await AVCaptureDevice.requestAccess(for: .audio), !closed else { close(); return }
            do {
                while UIApplication.shared.applicationState == .inactive {
                    try await Task.sleep(nanoseconds: 100_000_000)
                }
                guard !closed, UIApplication.shared.applicationState == .active else { close(); return }
                status = .waiting
                limit(seconds: 120)
                let ticket = try await client.video(token: account.idToken, revision: address.revision)
                guard !closed, ticket.valid(host: client.videoHost, expected: address.revision, wali: address.readOnly)
                else { close(); return }
                let room = Room(delegate: self)
                channel = room
                seat = ticket.seat
                gate = VideoAccess(ticket)
                try await room.connect(url: ticket.url, token: ticket.accessToken,
                                       connectOptions: ConnectOptions(autoSubscribe: false))
                while room.remoteParticipants.isEmpty { try await Task.sleep(nanoseconds: 100_000_000) }
                _ = try relay(room)
                guard let local = try await room.localParticipant.setCamera(enabled: true),
                      let camera = local.track as? VideoTrack else { close(); return }
                _ = try relay(room)
                guard try await room.localParticipant.setMicrophone(enabled: true) != nil else { close(); return }
                let publications = try await awaitPublications(room)
                for track in publications {
                    try verify(room, publications)
                    try await track.set(subscribed: true)
                }
                while publications.contains(where: { $0.track == nil }) {
                    try verify(room, publications)
                    try await Task.sleep(nanoseconds: 100_000_000)
                }
                try verify(room, publications)
                var views: [String: VideoTrack] = [seat: camera]
                for publication in publications where publication.kind == .video {
                    guard let video = publication.track as? VideoTrack else { close(); return }
                    views[String(publication.name.dropLast("-camera".count))] = video
                }
                guard views.count == 4 else { close(); return }
                cameras = views
                status = .live
                limit(seconds: 900)
                while !closed {
                    try verify(room, publications)
                    guard publications.allSatisfy({ $0.track != nil }) else { close(); return }
                    try await Task.sleep(nanoseconds: 150_000_000)
                }
            } catch {
                close()
            }
        }
    }

    private func limit(seconds: UInt64) {
        timeout?.cancel()
        timeout = Task {
            do { try await Task.sleep(nanoseconds: seconds * 1_000_000_000) } catch { return }
            close()
        }
    }

    private func relay(_ room: Room) throws -> RemoteParticipant {
        guard !closed, room === channel, room.connectionState == .connected,
              room.remoteParticipants.count == 1, let peer = room.remoteParticipants.values.first,
              gate?.verify(room: room.name, local: room.localParticipant.identity?.stringValue,
                           identity: peer.identity?.stringValue, sid: peer.sid?.stringValue, agent: peer.kind == .agent) == true
        else { throw URLError(.cancelled) }
        return peer
    }

    private func awaitPublications(_ room: Room) async throws -> [RemoteTrackPublication] {
        guard let gate else { throw URLError(.cancelled) }
        while true {
            let peer = try relay(room)
            var tracks: [RemoteTrackPublication] = []
            var names = Set<String>()
            for publication in peer.trackPublications.values {
                let camera = publication.source == .camera && publication.kind == .video
                let mic = publication.source == .microphone && publication.kind == .audio
                guard let track = publication as? RemoteTrackPublication, !track.isMuted, camera || mic,
                      gate.permits(track.name, camera: camera), names.insert(track.name).inserted
                else { throw URLError(.cancelled) }
                tracks.append(track)
            }
            if names == gate.expected { return tracks }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
    }

    private func verify(_ room: Room, _ tracks: [RemoteTrackPublication]) throws {
        let current = try relay(room).trackPublications
        guard current.count == tracks.count, tracks.allSatisfy({ current[$0.sid] === $0 && !$0.isMuted })
        else { throw URLError(.cancelled) }
    }

    func close() {
        guard !closed else { return }
        closed = true
        gate?.close()
        timeout?.cancel()
        work?.cancel()
        cameras = [:]
        status = status == .live ? .ended : .failed
        guard let room = channel else { return }
        channel = nil
        room.remove(delegate: self)
        Task { await room.disconnect() }
    }

    nonisolated func room(_ room: Room, didUpdateConnectionState state: ConnectionState, from old: ConnectionState) {
        if state == .disconnected || state == .reconnecting { Task { @MainActor in close() } }
    }

    nonisolated func room(_ room: Room, didStartReconnectWithMode mode: ReconnectMode) {
        Task { @MainActor in close() }
    }

    nonisolated func room(_ room: Room, participantDidDisconnect participant: RemoteParticipant) {
        Task { @MainActor in close() }
    }

    nonisolated func room(_ room: Room, participantDidConnect participant: RemoteParticipant) {
        if room.remoteParticipants.count > 1 { Task { @MainActor in close() } }
    }

    nonisolated func room(_ room: Room, participant: RemoteParticipant, didUnpublishTrack publication: RemoteTrackPublication) {
        Task { @MainActor in close() }
    }

    nonisolated func room(_ room: Room, participant: RemoteParticipant, didUnsubscribeTrack publication: RemoteTrackPublication) {
        Task { @MainActor in close() }
    }

    nonisolated func room(_ room: Room, participant: Participant, trackPublication: TrackPublication, didUpdateIsMuted muted: Bool) {
        if muted { Task { @MainActor in close() } }
    }
}
