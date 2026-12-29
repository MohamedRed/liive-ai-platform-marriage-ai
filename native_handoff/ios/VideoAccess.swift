import Foundation

struct VideoAdmission: Decodable {
    let url: String
    let accessToken: String
    let room: String
    let seat: String
    let revision: String

    func valid(host: String, expected: String, wali: Bool) -> Bool {
        InterviewTicket.configured(host) && (url == "wss://\(host)" || url == "wss://\(host)/") &&
            !accessToken.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
            revision == expected && revision.wholeMatch(of: #/[0-9a-f]{64}/#) != nil &&
            room.wholeMatch(of: #/jm-supervised-[0-9a-f]{64}/#) != nil &&
            (wali ? ["seat-2", "seat-3"] : ["seat-0", "seat-1"]).contains(seat)
    }
}

// Room zero receives the dispatched agent. The other three receive its named relay.
final class VideoAccess {
    private let admission: VideoAdmission
    private var connection: (String, String)?
    private var closed = false
    let expected: Set<String>

    init(_ grant: VideoAdmission) {
        admission = grant
        expected = Set((0...3).filter { "seat-\($0)" != grant.seat }
            .flatMap { ["seat-\($0)-camera", "seat-\($0)-mic"] })
    }

    func verify(room: String?, local: String?, identity: String?, sid: String?, agent: Bool) -> Bool {
        guard !closed, room == admission.room, local == admission.seat,
              let identity, !identity.isEmpty, let sid, !sid.isEmpty,
              local == "seat-0" ? agent : identity == "jm-supervised-bridge",
              connection.map({ $0 == (identity, sid) }) ?? true else {
            close()
            return false
        }
        connection = (identity, sid)
        return true
    }

    func permits(_ name: String, camera: Bool) -> Bool {
        !closed && connection != nil && expected.contains(name) && name.hasSuffix(camera ? "-camera" : "-mic")
    }

    func close() {
        connection = nil
        closed = true
    }
}
