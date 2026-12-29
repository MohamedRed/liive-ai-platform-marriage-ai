package com.justmarriage.app

fun main() {
    checkSignupReferral()
    checkWaliExchange()
    check(!AccountRemoval.enabled("", ""))
    check(AccountRemoval.prepare("demo", "else", "owner", true) == null)
    check(AccountRemoval.prepare("demo", "demo", "owner", false) == null)
    val intent = checkNotNull(AccountRemoval.prepare("demo", "demo", "owner", true))
    check(!intent.allows("demo", "other"))
    check(!intent.allows("else", "owner"))
    check(intent.allows("demo", "owner"))
    check(AccountRemoval.removed("identitytoolkit#DeleteAccountResponse"))
    check(!AccountRemoval.removed("unexpected"))
    val name = checkNotNull(AccountName.from(" First ", " Last "))
    check(name.displayName == "First Last" && name.firstName == "First" && name.lastName == "Last")
    check(AccountName.from("  ", "Last") == null)
    check(AccountName.from("First", "😀".repeat(41)) == null)
    val safeLink = "https://verify.stripe.com/start/test"
    check(IdentityStep.verificationLink(safeLink) == safeLink)
    for (invalid in listOf("http://verify.stripe.com/start", "https://verify.stripe.com.evil.test/start",
        "https://verify.stripe.com@evil.test/start", "https://verify.stripe.com:444/start",
        "https://verify.stripe.com/")) {
        check(IdentityStep.verificationLink(invalid) == null)
    }
    for (step in listOf("verify_contact", "underage", "processing", "verified")) {
        check(!IdentityStep.parse(step).canStart)
    }
    for (step in listOf("start", "expired", "requires_input", "canceled", "redacted", "incomplete")) {
        check(IdentityStep.parse(step).canStart)
    }
    check(runCatching { IdentityStep.parse("unknown") }.isFailure)
    val row = InterviewAnswer("Q1", "Fictional question", "Old answer", "legacy")
    val review = AnswerReview.edit(row, 100)
    check(review.confirm(" ", 101) == null)
    check(review.confirm("a".repeat(2001), 101) == null)
    check(review.confirm("😀".repeat(1001), 101) == null)
    val payload = checkNotNull(review.confirm("  Edited  ", 102))
    check(payload.fields == mapOf("expectedRevision" to "legacy", "source" to "profile",
        "answer" to "Edited", "confirmed" to true, "questionId" to "Q1", "requestId" to payload.requestId))
    check(review.confirm("Edited", 103) == null)
    check(!review.finish(false, null))
    check(review.confirm("Changed", 104) == null)
    check(review.confirm("Edited", 105) == payload)
    check(!review.finish(true, "other"))
    check(review.confirm("Edited", 106) == payload)
    check(review.finish(true, payload.requestId))
    check(review.confirm("Edited", 107) == null)
    val proposal = VoiceProposal("session", "request", "family")
    fun voice() = AnswerReview.voice("Fictional question", "Q2", null, proposal, 0)
    val discard = voice()
    discard.discard()
    check(discard.confirm("spoken yes", 1) == null)
    val timeout = voice()
    check(timeout.confirm("Edited", 120_000) == null)
    check(timeout.confirm("Edited", 1) == null)
    val last = voice()
    val input = checkNotNull(last.confirm("إجابة", 119_999))
    check(input.fields == mapOf("source" to "voice", "expectedRevision" to null,
        "confirmed" to true, "questionId" to "Q2", "question" to "Fictional question",
        "section" to "family", "requestId" to "request", "sessionId" to "session", "answer" to "إجابة"))
    last.discard()
    check(!last.finish(true, input.requestId))
    val initial = Participation(false, null)
    check(initial.change() == mapOf("enabled" to true, "consentVersion" to "unified-network-v1",
        "expectedRevision" to null))
    val participating = Participation(true, java.util.UUID.randomUUID().toString())
    check(initial.accepts(participating))
    check(participating.change() == mapOf("enabled" to false))
    check(!participating.accepts(initial) && !participating.accepts(participating))
    check(!participating.accepts(Participation(false, participating.revision)))
    val withdrawn = Participation(false, java.util.UUID.randomUUID().toString())
    check(participating.accepts(withdrawn) && withdrawn.change()["expectedRevision"] == withdrawn.revision)
    voiceAccess()
    preferences()
    introductionChecks()
    println("Kotlin account, review, voice, participation, preferences, wali exchange, introductions and messages passed")
}

private fun voiceAccess() {
    val request = "48eb7b9c-0488-4daf-b4a4-ab51c9ca5e1d"
    val room = "jm-interview-$request"
    val host = "voice.example.org"
    fun ticket(url: String) = InterviewTicket(url, "synthetic", room, request)
    check(ticket("wss://$host/").valid(host))
    for (url in listOf("ws://$host", "wss://$host/path", "wss://$host@other.example", "wss://$host.example"))
        check(!ticket(url).valid(host))
    check(!ticket("wss://").valid(""))
    val gate = VoiceAccess("owner", room)
    val fields = mapOf("requestId" to request, "section" to "family", "questionId" to "Q1",
        "question" to "Fictional question", "answer" to "إجابة")
    check(gate.take(fields) == null)
    fun allowed(caller: String = "agent", local: String = "owner", name: String = room,
                sid: String = "A", kind: Boolean = true) =
        gate.allows(caller, name, local, "agent", sid, kind)
    check(!allowed(caller = "stranger") && !allowed(local = "other") && !allowed(name = "other"))
    check(!allowed(kind = false) && !allowed(sid = "") && !gate.bound)
    check(allowed() && !allowed(sid = "B") && !allowed(kind = false))
    check(!gate.allows("other", room, "owner", "other", "A", true))
    for (invalid in listOf("answer" to " ", "answer" to "😀".repeat(1001), "question" to "a".repeat(501),
        "section" to "a".repeat(81), "questionId" to "__proto__", "requestId" to "invalid", "sessionId" to "injected"))
        check(gate.take(fields + invalid) == null)
    val draft = checkNotNull(gate.take(fields))
    check(gate.take(fields) == null)
    val row = InterviewAnswer("Q1", "Fictional question", "Old", "legacy", "family")
    check(draft.open(emptyList(), request, 0) == null)
    check(draft.open(listOf(row.copy(section = "other")), request, 0) == null)
    check(draft.open(listOf(row.copy(question = "changed")), request, 0) == null)
    val review = checkNotNull(draft.open(listOf(row), "session", 42))
    val confirmed = checkNotNull(review.confirm("Edited", 44))
    check(confirmed.requestId == request && confirmed.fields["expectedRevision"] == "legacy")
    check(confirmed.fields["sessionId"] == "session" && confirmed.fields["answer"] == "Edited")
    gate.close()
    check(!allowed() && gate.take(fields + ("requestId" to java.util.UUID.randomUUID().toString())) == null)
}

private fun preferences() {
    var current = PreferenceDraft(youngest = "١٨", oldest = "119", distance = "٠")
    check(current.prepare() == null)
    current = current.select(PilotCity.stockholm).copy(relocate = true, incoming = true)
    val first = checkNotNull(current.prepare())
    check(first.expectedRevision == null && first.ageRange == mapOf("min" to 18, "max" to 119))
    check(first.geography == mapOf("home" to "stockholm", "maxDistanceKm" to 0,
        "relocateTo" to listOf("uppsala"), "acceptIncoming" to true))
    check(current.select(PilotCity.stockholm) == current)
    val moved = current.select(PilotCity.uppsala).copy(revision = first.requestId, distance = "1000")
    check(!moved.incoming && !moved.relocate)
    val next = checkNotNull(moved.prepare())
    check(next.expectedRevision == first.requestId && next.requestId != first.requestId)
    check(next.geography["relocateTo"] == emptyList<String>())
    for (distance in listOf("", "-1", "1.5", "1001", "+1", " 28")) {
        check(current.copy(distance = distance).prepare() == null)
    }
    check(current.copy(youngest = "17").prepare() == null)
    check(current.copy(oldest = "120").prepare() == null)
    check(current.copy(youngest = "29", oldest = "28").prepare() == null)
}

private fun introductionChecks() {
    val revision = "a".repeat(64)
    val first = Introduction("peer", null, revision, 89.5, false, false)
    check(first.valid("owner", false) && !first.valid("owner", true) && !first.valid("peer", false))
    val yes = checkNotNull(first.request(IntentChoice.Accept))
    check(yes.method == "acceptMatch" && yes.data == mapOf("matchedUserId" to "peer", "revision" to revision))
    check(yes.accepts("accepted", null, null, null) && !yes.accepts("declined", null, null, null))
    val no = checkNotNull(first.request(IntentChoice.End))
    check(no.method == "declineMatch" && no.accepts("declined", null, "peer", null))
    check(!no.accepts("declined", null, "different", null))
    val block = checkNotNull(first.request(IntentChoice.Block))
    check(block.data == mapOf("targetUserId" to "peer") && block.accepts("blocked", null, null, "peer"))
    val accepted = Introduction("peer", null, revision, null, true, false)
    check(accepted.valid("owner", false) && accepted.request(IntentChoice.Accept) == null)
    check(accepted.request(IntentChoice.End)?.method == "unmatch")
    val review = Introduction("peer", "owner", revision, null, false, false)
    check(review.valid("wali", true) && !review.valid("owner", true) && !review.valid("wali", false))
    check(review.request(IntentChoice.Block) == null)
    check(first.conversation == null && review.conversation == null && accepted.conversation == null)
    val member = checkNotNull(Introduction("peer", null, revision, null, true, true).conversation)
    val guardian = checkNotNull(Introduction("peer", "owner", revision, null, true, true).conversation)
    check(guardian.fields == mapOf("userId" to "owner", "matchedUserId" to "peer", "revision" to revision))
    check(guardian.readOnly && guardian.prepare("text") == null)
    check(member.prepare("  ") == null && member.prepare("😀".repeat(1001)) == null)
    val sending = checkNotNull(member.prepare(" Hi "))
    val key = sending.fields.getValue("idempotencyKey")
    check(sending.fields == member.fields + mapOf("message" to "Hi", "idempotencyKey" to key))
    check(member.prepare("Hi")?.fields?.get("idempotencyKey") != key)
    val chatId = "marriage_chat_$revision"
    check(sending.accepts("sent", chatId, revision))
    check(!sending.accepts("sent", "other", revision))
    val entry = ConversationPage.Entry("message", "Text", true)
    check(member.accepts(ConversationPage(chatId, listOf(entry))))
    check(!member.accepts(ConversationPage("other", listOf(entry))))
    check(!member.accepts(ConversationPage(chatId, listOf(entry, entry))))
    val approval = checkNotNull(review.request(IntentChoice.Accept))
    check(approval.method == "reviewIntroduction" && approval.accepts(null, true, null, null))
    check(approval.data == yes.data + mapOf("userId" to "owner", "approve" to true))
    check(review.request(IntentChoice.End)?.data?.get("approve") == false)
    check(!Introduction("peer", null, revision, 80.0, false, true).valid("owner", false))
    check(!Introduction("peer", null, revision, 101.0, false, false).valid("owner", false))
    check(!Introductions(2, listOf(first, first)).valid("owner", false))
    check(!Introductions(0, listOf(review)).valid("wali", true))
}

private fun checkWaliExchange() {
    val ref = "a".repeat(64)
    val code = "aB_1-0".repeat(4)
    val fresh = WaliExchange(false, false, true, emptyList())
    check(fresh.begin(WaliRelation.uncle, "") == null && fresh.begin(WaliRelation.uncle, code + "x") == null)
    check(fresh.begin(WaliRelation.uncle, code)?.data == mapOf("action" to "claim", "relationship" to "uncle",
        "code" to code, "waliOnly" to true))
    val owner = WaliExchange(false, true, false, emptyList())
    val invite = checkNotNull(owner.begin(WaliRelation.brother, ""))
    check(invite.data == mapOf("action" to "invite", "relationship" to "brother"))
    check(invite.accepts(code) && !invite.accepts(null) && !invite.accepts("wrong"))
    check(owner.begin(WaliRelation.brother, code) == null)
    val row = WaliAssignment(ref, WaliRelation.uncle, WaliStage.answered)
    val pending = WaliExchange(false, true, false, listOf(row))
    check(pending.act(row) == null && owner.act(row, remove = true) == null)
    check(pending.act(row, code)?.data == mapOf("action" to "confirm", "reference" to ref, "code" to code,
        "confirmRelationship" to true))
    val expired = WaliExchange(true, false, true, listOf(row))
    check(expired.act(row) == null && !expired.claim && !expired.review)
    check(expired.act(row, remove = true)?.data == mapOf("action" to "remove", "reference" to ref))
    val wali = WaliExchange(true, true, true, listOf(row))
    check(wali.act(row)?.data == mapOf("action" to "attest", "reference" to ref, "confirmRelationship" to true))
    check(!wali.review && wali.act(row, code) == null)
    val active = WaliAssignment(ref, WaliRelation.uncle, WaliStage.linked)
    val linked = WaliExchange(true, true, true, listOf(active))
    check(linked.review && linked.act(active) == null && linked.act(active, remove = true) != null)
    check(!WaliExchange(true, true, true, listOf(row, row)).valid)
    check(!WaliExchange(false, true, true, emptyList()).valid)
}
