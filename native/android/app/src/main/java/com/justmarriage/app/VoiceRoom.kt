package com.justmarriage.app

import android.content.Context
import android.os.SystemClock
import io.livekit.android.LiveKit
import io.livekit.android.events.RoomEvent
import io.livekit.android.events.collect
import io.livekit.android.room.Room
import io.livekit.android.room.participant.Participant
import kotlinx.coroutines.*
import org.json.JSONObject

class VoiceRoom(
    private val client: InterviewClient,
    private val account: InterviewAccount,
    private val onListening: () -> Unit,
    private val onReview: (AnswerReview, String) -> Unit,
    private val onEnded: () -> Unit,
) {
    private var job: Job? = null
    private var room: Room? = null
    private var access: VoiceAccess? = null
    private var pending: CompletableDeferred<String>? = null
    private var reading = false
    private var closed = false
    private var live = false

    fun start(context: Context, scope: CoroutineScope, language: String, host: String) {
        check(job == null && !closed && InterviewTicket.configured(host))
        job = scope.launch {
            try {
                val ticket = client.start(account.token, language)
                check(ticket.valid(host) && !closed)
                access = VoiceAccess(account.uid, ticket.room)
                val channel = LiveKit.create(context.applicationContext)
                room = channel
                channel.registerRpcMethod("verify_identity") { call ->
                    withContext(Dispatchers.Main.immediate) {
                        if (call.payload != "{}") "false" else verify(call.callerIdentity.value, ticket.sessionId)
                    }
                }
                channel.registerRpcMethod("interview_profile") { call ->
                    withContext(Dispatchers.Main.immediate) {
                        history(call.callerIdentity.value, ticket.sessionId)
                    }
                }
                channel.registerRpcMethod("review_interview_answer") { call ->
                    withContext(Dispatchers.Main.immediate) {
                        if (call.responseTimeout.inWholeSeconds < 140) "unavailable"
                        else propose(call.callerIdentity.value, call.payload, ticket.sessionId)
                    }
                }
                val events = launch(start = CoroutineStart.UNDISPATCHED) {
                    channel.events.collect { event ->
                        when (event) {
                            is RoomEvent.Disconnected, is RoomEvent.Reconnecting,
                            is RoomEvent.ParticipantDisconnected -> end()
                            is RoomEvent.ParticipantConnected -> if (live && !allowed()) end()
                            else -> Unit
                        }
                    }
                }
                withTimeout(45_000) {
                    channel.connect(ticket.url, ticket.accessToken)
                    while (channel.remoteParticipants.isEmpty()) delay(100)
                    check(allowed())
                    check(channel.localParticipant.setMicrophoneEnabled(true))
                    check(allowed())
                }
                live = true
                onListening()
                withTimeout(3_480_000) {
                    while (allowed()) delay(250)
                }
                events.cancel()
            } catch (_: Exception) {
                // Room and transport errors can contain credentials.
            } finally {
                end()
            }
        }
    }

    private fun allowed(caller: String? = null): Boolean {
        val channel = room ?: return false
        val peer = channel.remoteParticipants.values.singleOrNull() ?: return false
        val identity = peer.identity?.value
        return !closed && channel.state == Room.State.CONNECTED &&
            access?.allows(caller ?: identity, channel.name, channel.localParticipant.identity?.value,
                identity, peer.sid.value, peer.kind == Participant.Kind.AGENT) == true
    }

    fun canSubmit() = live && pending?.isActive == true && allowed()

    private suspend fun verify(caller: String, session: String): String {
        if (!live || !allowed(caller)) return "false"
        return try {
            val verified = client.checkInterviewIdentity(account.token, session)
            (verified && allowed(caller)).toString()
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (_: Exception) {
            "false"
        }
    }

    private suspend fun history(caller: String, session: String): String {
        if (!allowed(caller)) return "unavailable"
        return try {
            val history = client.history(account.token, session)
            if (allowed(caller) && history.toByteArray().size <= 14000) history else "unavailable"
        } catch (_: Exception) { "unavailable" }
    }

    private suspend fun propose(caller: String, payload: String, session: String): String {
        if (!live || reading || pending != null || !allowed(caller) || payload.toByteArray().size > 14000)
            return "unavailable"
        reading = true
        try {
            val json = JSONObject(payload)
            val fields = json.keys().asSequence().associateWith { json.get(it) as String }
            val draft = access?.take(fields) ?: return "unavailable"
            val rows = withTimeout(15_000) { client.answers(account.token, session) }
            if (!allowed(caller)) return "unavailable"
            val review = draft.open(rows, session, SystemClock.elapsedRealtime()) ?: return "unavailable"
            val result = CompletableDeferred<String>()
            pending = result
            onReview(review, draft.text)
            return result.await()
        } catch (_: Exception) {
            if (pending != null) end()
            return "unavailable"
        } finally {
            reading = false
        }
    }

    fun finish(result: String) {
        val reply = pending ?: return
        pending = null
        reply.complete(if (allowed()) result else "discarded")
    }

    private fun end() {
        if (closed) return
        close()
        onEnded()
    }

    fun close() {
        if (closed) return
        closed = true
        access?.close()
        finish("discarded")
        job?.cancel()
        room?.let {
            it.unregisterRpcMethod("verify_identity")
            it.unregisterRpcMethod("interview_profile")
            it.unregisterRpcMethod("review_interview_answer")
            it.disconnect()
            it.release()
        }
        room = null
    }
}
