package com.justmarriage.app

import java.util.UUID

data class InterviewAnswer(val questionId: String, val question: String, val answer: String, val revision: String, val section: String? = null)
data class VoiceProposal(val sessionId: String, val requestId: String, val section: String)
data class Confirmation(val requestId: String, val fields: Map<String, Any?>)

class AnswerReview private constructor(
    val question: String,
    private val questionId: String,
    private val revision: String?,
    private val voice: VoiceProposal?,
    private val started: Long,
) {
    private var closed = false
    private var pending: Confirmation? = null
    private var submitting = false

    fun discard() {
        closed = true
        pending = null
    }

    fun confirm(text: String, now: Long): Confirmation? {
        if (closed || submitting) return null
        if (now < started || now - started >= 120_000) {
            discard()
            return null
        }
        val answer = text.trim()
        if (answer.length !in 1..2000) return null
        pending?.let {
            if (it.fields["answer"] != answer) return null
            submitting = true
            return it
        }
        val requestId = voice?.requestId ?: UUID.randomUUID().toString()
        val fields = mutableMapOf<String, Any?>(
            "source" to if (voice == null) "profile" else "voice", "confirmed" to true,
            "questionId" to questionId, "expectedRevision" to revision,
            "requestId" to requestId, "answer" to answer,
        )
        if (voice != null) {
            fields["sessionId"] = voice.sessionId
            fields["section"] = voice.section
            fields["question"] = question
        }
        submitting = true
        return Confirmation(requestId, fields.toMap()).also { pending = it }
    }

    fun finish(success: Boolean, receipt: String?): Boolean {
        if (closed || !submitting) return false
        submitting = false
        if (!success || receipt == null || receipt != pending?.requestId) return false
        discard()
        return true
    }

    companion object {
        fun edit(row: InterviewAnswer, now: Long) =
            AnswerReview(row.question, row.questionId, row.revision, null, now)

        fun voice(question: String, questionId: String, revision: String?, proposal: VoiceProposal, now: Long) =
            AnswerReview(question, questionId, revision, proposal, now)
    }
}
