package com.justmarriage.app

class VideoAdmission(
    val url: String,
    val accessToken: String,
    val room: String,
    val seat: String,
    private val revision: String,
) {
    fun valid(host: String, expected: String, wali: Boolean) =
        InterviewTicket.configured(host) && (url == "wss://$host" || url == "wss://$host/") &&
            accessToken.isNotBlank() && revision == expected && revision.matches(Regex("[a-f0-9]{64}")) &&
            room.matches(Regex("jm-supervised-[a-f0-9]{64}")) &&
            if (wali) seat == "seat-2" || seat == "seat-3" else seat == "seat-0" || seat == "seat-1"
}

// Room zero receives the dispatched agent. The other three receive its named relay.
class VideoAccess(private val admission: VideoAdmission) {
    private var connection: Pair<String, String>? = null
    private var closed = false
    val expected = (0..3).filter { "seat-$it" != admission.seat }
        .flatMap { listOf("seat-$it-camera", "seat-$it-mic") }.toSet()

    fun verify(room: String?, local: String?, identity: String?, sid: String?, agent: Boolean): Boolean {
        if (closed || room != admission.room || local != admission.seat ||
            identity.isNullOrBlank() || sid.isNullOrBlank() ||
            (if (local == "seat-0") !agent else identity != "jm-supervised-bridge") ||
            (connection != null && connection != (identity to sid))) {
            close()
            return false
        }
        connection = identity to sid
        return true
    }

    fun permits(name: String, camera: Boolean) = !closed && connection != null &&
        name in expected && name.endsWith(if (camera) "-camera" else "-mic")

    fun close() {
        connection = null
        closed = true
    }
}
