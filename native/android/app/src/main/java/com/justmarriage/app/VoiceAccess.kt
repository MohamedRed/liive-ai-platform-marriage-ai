package com.justmarriage.app

class InterviewAccount(val token: String, val uid: String)
class InterviewTicket(val url: String, val accessToken: String, val room: String, val sessionId: String) {
    fun valid(host: String): Boolean =
        configured(host) && (url == "wss://$host" || url == "wss://$host/") && accessToken.isNotBlank() &&
            room.startsWith("jm-interview-") && uuid.matches(room.removePrefix("jm-interview-")) &&
            uuid.matches(sessionId)

    companion object {
        fun configured(host: String) = host.length <= 253 &&
            host.matches(Regex("([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}"))
    }
}

private val uuid = Regex("[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
private val invalidKeys = setOf("__proto__", "constructor", "toString", "valueOf", "hasOwnProperty",
    "isPrototypeOf", "propertyIsEnumerable", "toLocaleString", "__defineGetter__", "__defineSetter__",
    "__lookupGetter__", "__lookupSetter__")

class VoiceDraft(private val fields: Map<String, String>) {
    val text = fields.getValue("answer")

    fun open(rows: List<InterviewAnswer>, session: String, now: Long): AnswerReview? {
        val id = fields.getValue("questionId")
        val question = fields.getValue("question")
        val section = fields.getValue("section")
        val row = rows.firstOrNull { it.questionId == id }
        if (row != null && (row.question != question || row.section != section)) return null
        if (row == null && !id.matches(Regex("L3_[0-9a-f]{64}"))) return null
        val proposal = VoiceProposal(session, fields.getValue("requestId"), section)
        return AnswerReview.voice(question, id, row?.revision, proposal, now)
    }
}

class VoiceAccess(private val owner: String, private val issuedRoom: String) {
    private var identity: String? = null
    private var sid: String? = null
    private var closed = false
    private val seen = mutableSetOf<String>()
    val bound get() = identity != null

    fun allows(caller: String?, room: String?, local: String?, peer: String?, connection: String?,
               isAgent: Boolean): Boolean {
        if (closed || owner.isBlank() || owner != local || issuedRoom != room || !isAgent ||
            peer.isNullOrBlank() || connection.isNullOrBlank() || peer == local || peer != caller) return false
        if (identity == null) {
            identity = peer
            sid = connection
        }
        return identity == peer && sid == connection
    }

    fun take(fields: Map<String, String>): VoiceDraft? {
        if (closed || !bound || fields.size != 5 || fields.values.any { it.isBlank() }) return null
        val request = fields["requestId"] ?: return null
        val id = fields["questionId"] ?: return null
        if (!uuid.matches(request) || !id.matches(Regex("[a-zA-Z0-9_-]{1,128}")) || id in invalidKeys ||
            (fields["question"]?.length ?: 0) !in 1..500 || (fields["answer"]?.length ?: 0) !in 1..2000 ||
            (fields["section"]?.length ?: 0) !in 1..80 || !seen.add(request)) return null
        return VoiceDraft(fields.toMap())
    }

    fun close() { closed = true }
}
