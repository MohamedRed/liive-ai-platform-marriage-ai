import Foundation

func checkVideo() {
    let revision = String(repeating: "a", count: 64)
    let room = "jm-supervised-" + String(repeating: "c", count: 64)
    let host = "rooms.example.invalid"
    for i in 0...3 {
        let seat = "seat-\(i)"
        let ticket = VideoAdmission(url: "wss://\(host)", accessToken: "fixture", room: room, seat: seat, revision: revision)
        let wali = i > 1
        precondition(ticket.valid(host: host, expected: revision, wali: wali))
        precondition(!ticket.valid(host: "", expected: revision, wali: wali))
        precondition(!ticket.valid(host: "wrong.invalid", expected: revision, wali: wali))
        precondition(!ticket.valid(host: host, expected: revision, wali: !wali))
        precondition(!ticket.valid(host: host, expected: String(repeating: "b", count: 64), wali: wali))
        let peer = i == 0 ? "agent" : "jm-supervised-bridge"
        let gate = VideoAccess(ticket)
        let track = "seat-\((i + 1) % 4)-camera"
        precondition(!gate.permits(track, camera: true))
        precondition(gate.verify(room: room, local: seat, identity: peer, sid: "one", agent: i == 0))
        precondition(gate.expected.count == 6 && gate.permits(track, camera: true) && !gate.permits(track, camera: false))
        precondition(!gate.permits("\(seat)-mic", camera: false) && !gate.permits("seat-4-camera", camera: true))
        precondition(!gate.verify(room: room, local: seat, identity: peer, sid: "two", agent: i == 0))
        precondition(!gate.verify(room: room, local: seat, identity: peer, sid: "one", agent: i == 0))
        precondition(!gate.permits(track, camera: true))
        precondition(!VideoAccess(ticket).verify(room: room, local: seat, identity: "other", sid: "one", agent: false))
        precondition(!VideoAccess(ticket).verify(room: room, local: "seat-4", identity: peer, sid: "one", agent: i == 0))
        precondition(!VideoAccess(ticket).verify(room: "other", local: seat, identity: peer, sid: "one", agent: i == 0))
    }
}
