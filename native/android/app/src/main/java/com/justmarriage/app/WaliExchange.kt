package com.justmarriage.app

enum class WaliRelation { father, brother, uncle, other }
enum class WaliStage { invited, claimed, answered, linked }

class WaliAssignment(val reference: String, val relationship: WaliRelation?, val stage: WaliStage)

class WaliRequest(val action: String, vararg fields: Pair<String, Any>) {
    val data = mapOf("action" to action, *fields)

    fun accepts(code: String?): Boolean = when (action) {
        "invite", "attest" -> code != null && validCode(code)
        else -> code == null
    }

    companion object {
        fun validCode(value: String) = value.matches(Regex("[A-Za-z0-9_-]{24}"))
    }
}

class WaliExchange(
    val wali: Boolean,
    val verified: Boolean,
    val canClaim: Boolean,
    val assignments: List<WaliAssignment>,
) {
    val valid get() = assignments.map { it.reference }.toSet().size == assignments.size &&
        (wali || assignments.size <= 1 && (!canClaim || !verified && assignments.isEmpty())) &&
        assignments.all { it.reference.matches(Regex("[a-f0-9]{64}")) && (!wali || it.stage != WaliStage.invited) }

    val invite get() = !wali && verified && assignments.isEmpty()
    val claim get() = canClaim && assignments.all { it.stage == WaliStage.linked }
    val review get() = wali && verified && assignments.any { it.stage == WaliStage.linked }

    fun begin(kind: WaliRelation, code: String): WaliRequest? {
        if (!valid) return null
        if (claim && WaliRequest.validCode(code)) {
            return WaliRequest("claim", "relationship" to kind.name, "code" to code, "waliOnly" to true)
        }
        if (invite && code.isEmpty()) return WaliRequest("invite", "relationship" to kind.name)
        return null
    }

    fun act(row: WaliAssignment, code: String = "", remove: Boolean = false): WaliRequest? {
        if (!valid) return null
        val current = assignments.singleOrNull { it.reference == row.reference } ?: return null
        val reference = "reference" to current.reference
        if (remove) return WaliRequest("remove", reference)
        if (!verified || current.relationship == null ||
            current.stage !in setOf(WaliStage.answered, WaliStage.claimed)) return null
        if (wali && code.isEmpty()) return WaliRequest("attest", reference, "confirmRelationship" to true)
        if (wali || current.stage != WaliStage.answered || !WaliRequest.validCode(code)) return null
        return WaliRequest("confirm", reference, "code" to code, "confirmRelationship" to true)
    }
}
