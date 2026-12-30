package com.justmarriage.app

fun checkVideo() {
    val revision = "a".repeat(64)
    val room = "jm-supervised-" + "c".repeat(64)
    val host = "rooms.example.invalid"
    for (i in 0..3) {
        val ticket = VideoAdmission("wss://$host", "fixture", room, "seat-$i", revision)
        val wali = i > 1
        check(ticket.valid(host, revision, wali))
        check(!ticket.valid("", revision, wali) && !ticket.valid("wrong.invalid", revision, wali))
        check(!ticket.valid(host, revision, !wali) && !ticket.valid(host, "b".repeat(64), wali))
        val peer = if (i == 0) "agent" else "jm-supervised-bridge"
        val gate = VideoAccess(ticket)
        val track = "seat-${(i + 1) % 4}-camera"
        check(!gate.permits(track, true))
        check(gate.verify(room, ticket.seat, peer, "first", i == 0))
        check(gate.expected.size == 6 && gate.permits(track, true) && !gate.permits(track, false))
        check(!gate.permits("seat-$i-mic", false) && !gate.permits("seat-4-camera", true))
        check(!gate.verify(room, ticket.seat, peer, "switched", i == 0))
        check(!gate.verify(room, ticket.seat, peer, "first", i == 0))
        check(!gate.permits(track, true))
        check(!VideoAccess(ticket).verify(room, ticket.seat, "unknown", "first", false))
        check(!VideoAccess(ticket).verify(room, "seat-4", peer, "first", i == 0))
        check(!VideoAccess(ticket).verify("other", ticket.seat, peer, "first", i == 0))
    }
}
