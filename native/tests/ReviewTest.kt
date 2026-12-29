package com.justmarriage.app

fun main() {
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
    println("Kotlin answer review passed")
}
