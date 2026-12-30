package com.justmarriage.app

import org.json.JSONObject

private suspend fun InterviewClient.link(token: String, review: Boolean, sideA: Boolean) {
    val initial = relationships(token)
    val invite = JSONObject().put("step", "invited")
    if (!review) {
        check(initial.invite)
        invite.put("code", exchange(token, checkNotNull(initial.begin(WaliRelation.father, ""))))
    }
    val received = relay(invite)
    if (review) {
        check(initial.claim)
        exchange(token, checkNotNull(initial.begin(WaliRelation.father, received.getString("code"))))
    }
    step("claimed")
    val response = JSONObject().put("step", "attested")
    if (review) {
        val claimed = relationships(token)
        check(claimed.verified && claimed.wali && !claimed.review)
        response.put("code", exchange(token, checkNotNull(claimed.act(claimed.assignments.single()))))
    }
    val answer = relay(response)
    if (!review) {
        val current = relationships(token)
        exchange(token, checkNotNull(current.act(current.assignments.single(), answer.getString("code"))))
        val draft = preferences(token).copy(youngest = "26", oldest = "31", distance = "64",
            home = if (sideA) PilotCity.uppsala else PilotCity.stockholm)
        savePreferences(token, checkNotNull(draft.prepare()))
        check(participation(token, participation(token)).enabled)
    }
    step("linked")
    val linked = relationships(token)
    check(linked.review == review && linked.assignments.single().stage == WaliStage.linked)
}

internal suspend fun InterviewClient.introductionCheck(role: String, owner: InterviewAccount) {
    val review = role.startsWith("wali")
    val sideA = role.endsWith("A")
    val token = owner.token
    link(token, review, sideA)

    suspend fun current() = introductions(owner, review).rows.single()
    suspend fun agree(row: Introduction) {
        val request = checkNotNull(row.request(IntentChoice.Accept))
        decide(owner, request)
        decide(owner, request)
    }

    val initial = introductions(owner, review)
    if (review) check(initial.rows.isEmpty() && initial.answered == null)
    else {
        val row = initial.rows.single()
        check(initial.answered == 0 && row.compatibility == 84.0 && !row.recorded && row.conversation == null)
        if (sideA) agree(row)
    }
    step("firstAccepted")
    if (review) check(introductions(owner, true).rows.isEmpty())
    else check(current().recorded == sideA)
    step("private")
    if (role == "memberB") agree(initial.rows.single())
    step("mutual")
    if (role == "waliA") agree(current())
    step("firstReviewed")
    val pending = current()
    check(!pending.introduced && pending.conversation == null && pending.recorded == (!review || sideA))
    denied { video(token, pending.revision) }
    step("isolated")
    if (role == "waliB") agree(pending)
    step("approved")

    val approved = current()
    val address = checkNotNull(approved.conversation)
    val grant = video(token, approved.revision)
    check(grant.valid("video.example.invalid", approved.revision, review))
    check(address.readOnly == review && approved.revision == pending.revision)
    val first = "En promenad vid sjön?"
    val second = "نعم، يوم السبت."
    if (review) check(address.prepare("Read only") == null)
    if (role == "memberA") {
        val message = checkNotNull(address.prepare(first))
        send(token, message)
        send(token, message)
    }
    step("sent")
    if (role == "memberB") {
        check(conversation(token, address).messages.single().body == first)
        send(token, checkNotNull(address.prepare(second)))
    }
    step("replied")
    val rows = conversation(token, address).messages
    check(rows.map { it.body } == listOf(first, second))
    check(rows.map { it.fromParticipant } == listOf(sideA, !sideA))
    when (relay(JSONObject().put("step", "checked")).getString("action")) {
        "end" -> decide(owner, checkNotNull(approved.request(IntentChoice.End)))
        "report" -> {
            val request = checkNotNull(approved.request(IntentChoice.BlockAndReport))
            decide(owner, request)
            decide(owner, request)
        }
        "remove" -> {
            val linked = relationships(token)
            exchange(token, checkNotNull(linked.act(linked.assignments.single(), remove = true)))
        }
        "wait" -> Unit
        else -> error("Unknown test action")
    }
    step("closed")
    check(introductions(owner, review).rows.isEmpty())
    denied { video(token, approved.revision) }
    denied { conversation(token, address) }
    if (!review) denied { send(token, checkNotNull(address.prepare("Too late"))) }
    step("done")
}
