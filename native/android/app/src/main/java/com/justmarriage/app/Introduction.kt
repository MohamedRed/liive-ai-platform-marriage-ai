package com.justmarriage.app

enum class IntentChoice { Accept, End, Block, BlockAndReport }

class Introduction(
    private val counterpart: String,
    private val participant: String?,
    val revision: String,
    val compatibility: Double?,
    val recorded: Boolean,
    val introduced: Boolean,
) {
    val wali get() = participant != null

    fun valid(owner: String, review: Boolean): Boolean =
        review == wali && owner.isNotBlank() && owner != counterpart && owner != participant &&
            counterpart.isNotBlank() && participant != counterpart && participant?.isBlank() != true &&
            revision.matches(Regex("[0-9a-f]{64}")) && (!introduced || recorded) &&
            (if (review) compatibility == null else compatibility?.let { it in 0.0..100.0 } ?: recorded)

    val conversation get() = if (introduced && recorded) ConversationAddress(counterpart, revision, participant) else null

    fun request(choice: IntentChoice): DecisionRequest? {
        if (choice == IntentChoice.Block || choice == IntentChoice.BlockAndReport) {
            if (wali) return null
            val target = mapOf("targetUserId" to counterpart)
            return if (choice == IntentChoice.BlockAndReport)
                DecisionRequest("blockAndReportMarriageUser", target, "blocked_and_reported")
            else DecisionRequest("blockMarriageUser", target, "blocked")
        }
        val positive = choice == IntentChoice.Accept
        if (recorded && positive) return null
        val fields = mapOf("matchedUserId" to counterpart, "revision" to revision)
        return when {
            participant != null -> DecisionRequest("reviewIntroduction",
                fields + mapOf("userId" to participant, "approve" to positive), null)
            positive -> DecisionRequest("acceptMatch", fields, "accepted")
            recorded -> DecisionRequest("unmatch", fields, "unmatched")
            else -> DecisionRequest("declineMatch", fields, "declined")
        }
    }
}

class DecisionRequest(val method: String, val data: Map<String, Any>, private val expected: String?) {
    fun accepts(status: String?, recorded: Boolean?, other: String?, target: String?) = when (expected) {
        null -> recorded == true
        "blocked", "blocked_and_reported" -> status == expected && target == data["targetUserId"]
        "accepted" -> status == expected
        else -> status == expected && other == data["matchedUserId"]
    }
}

class Introductions(val answered: Int?, val rows: List<Introduction>) {
    fun valid(owner: String, review: Boolean): Boolean =
        (if (review) answered == null else answered != null && answered >= 0) &&
            rows.all { it.valid(owner, review) } && rows.distinctBy { it.revision }.size == rows.size
}
