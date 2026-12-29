package com.justmarriage.app

import java.util.UUID

class ConversationAddress(
    private val matchedUserId: String,
    val revision: String,
    private val userId: String?,
) {
    val readOnly get() = userId != null
    val fields = buildMap {
        put("matchedUserId", matchedUserId)
        put("revision", revision)
        if (userId != null) put("userId", userId)
    }

    fun prepare(draft: String): OutgoingMessage? {
        val message = draft.trim()
        if (readOnly || message.length !in 1..2000) return null
        return OutgoingMessage(matchedUserId, revision, message)
    }

    fun accepts(page: ConversationPage) = page.chatId == "marriage_chat_$revision" && page.messages.size <= 50 &&
        page.messages.distinctBy { it.id }.size == page.messages.size && page.messages.all {
            it.id.isNotBlank() && it.body.isNotBlank() && it.body.length <= 2000
        }
}

class OutgoingMessage(matchedUserId: String, private val revision: String, message: String) {
    val fields = mapOf("matchedUserId" to matchedUserId, "revision" to revision, "message" to message,
        "idempotencyKey" to UUID.randomUUID().toString())

    fun accepts(status: String, chatId: String, messageId: String) =
        status == "sent" && chatId == "marriage_chat_$revision" && messageId.matches(Regex("[0-9a-f]{64}"))
}

class ConversationPage(val chatId: String, val messages: List<Entry>) {
    class Entry(val id: String, val body: String, val fromParticipant: Boolean)
}
