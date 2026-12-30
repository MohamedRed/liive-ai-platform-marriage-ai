package com.justmarriage.app

import java.io.ByteArrayOutputStream
import java.net.URL
import java.net.URLStreamHandler
import java.security.cert.Certificate
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.runBlocking
import org.json.JSONObject

private val input = System.`in`.bufferedReader()

internal fun relay(payload: JSONObject): JSONObject {
    println(payload)
    return JSONObject(checkNotNull(input.readLine()))
}

private class LocalConnection(url: URL) : HttpsURLConnection(url) {
    private val body = ByteArrayOutputStream()
    private val reply by lazy {
        check(!instanceFollowRedirects && !useCaches && requestMethod == "POST")
        check(getRequestProperty("Content-Type") == "application/json")
        relay(JSONObject().put("url", url.toString()).put("auth", getRequestProperty("Authorization") ?: "")
            .put("body", JSONObject(body.toString("UTF-8"))))
    }
    override fun getOutputStream() = body
    override fun getResponseCode() = reply.getInt("status")
    override fun getInputStream() = reply.getJSONObject("body").toString().byteInputStream()
    override fun disconnect() {}
    override fun connect() = error("Offline")
    override fun usingProxy() = false
    override fun getCipherSuite(): String = error("Offline")
    override fun getLocalCertificates(): Array<Certificate> = error("Offline")
    override fun getServerCertificates(): Array<Certificate> = error("Offline")
}

internal fun step(name: String) = check(relay(JSONObject().put("step", name)).getBoolean("ok"))

internal suspend fun denied(block: suspend () -> Unit) {
    try { block() } catch (_: IllegalStateException) { return }
    error("Server accepted invalid edit")
}

private suspend fun InterviewClient.openDraft(owner: InterviewAccount, ticket: InterviewTicket): AnswerReview {
    val rows = answers(owner.token, ticket.sessionId)
    val access = VoiceAccess(owner.uid, ticket.room)
    check(access.allows("agent", ticket.room, owner.uid, "agent", "test-connection", true))
    val fields = mapOf("requestId" to java.util.UUID.randomUUID().toString(), "questionId" to "weekend",
        "section" to "Family", "question" to rows.single().question, "answer" to "Unconfirmed speech")
    val proposal = checkNotNull(access.take(fields))
    return checkNotNull(proposal.open(rows, ticket.sessionId, 0))
}

private suspend fun InterviewClient.saveTwice(token: String, draft: AnswerReview, value: String) {
    val update = checkNotNull(draft.confirm(value, 1))
    val revision = save(token, update)
    check(!draft.finish(false, null))
    val retry = checkNotNull(draft.confirm(value, 2))
    check(retry == update && save(token, retry) == revision && draft.finish(true, revision))
}

private suspend fun InterviewClient.exercise(first: Boolean) {
    val owner = signIn(checkNotNull(input.readLine()), checkNotNull(input.readLine()))
    val token = owner.token
    check(identity(token) == IdentityStep.Verified)
    val row = answers(token).single()
    val initial = participation(token)
    val empty = preferences(token)
    check(!empty.valid && !initial.enabled && row.revision == "legacy")
    val edit = checkNotNull(empty.copy(youngest = "٢٣", oldest = "35", home = PilotCity.uppsala,
        incoming = true, relocate = true, distance = "64").prepare())
    var previous: Pair<String, Confirmation>? = null
    step("opened")
    if (first) {
        savePreferences(token, edit)
        savePreferences(token, edit)
        val ticket = start(token, "sv")
        check(ticket.valid("room.example.invalid") && checkInterviewIdentity(token, ticket.sessionId))
        val draft = openDraft(owner, ticket)
        check(history(token, ticket.sessionId) == "[]")
        saveTwice(token, draft, "En promenad vid sjön.")
        previous = ticket.sessionId to checkNotNull(openDraft(owner, ticket).confirm("Replaced session", 1))
        val joined = participation(token, initial)
        check(joined.enabled && !participation(token, joined).enabled)
    }
    step("written")
    if (!first) {
        val stale = checkNotNull(AnswerReview.edit(row, 0).confirm("Obsolete", 1))
        denied { save(token, stale) }
        denied { savePreferences(token, edit) }
        denied { participation(token, initial) }
        val current = answers(token).single()
        val fresh = preferences(token)
        check(fresh.valid && fresh.incoming && fresh.relocate && fresh.youngest == "23")
        check(current.answer == "En promenad vid sjön.")
        savePreferences(token, checkNotNull(fresh.select(PilotCity.stockholm).prepare()))
        val ticket = start(token, "ar")
        check(ticket.valid("room.example.invalid") && checkInterviewIdentity(token, ticket.sessionId))
        val confirmed = history(token, ticket.sessionId)
        check("En promenad vid sjön." in confirmed && "Unconfirmed speech" !in confirmed)
        saveTwice(token, AnswerReview.edit(current, 0), "زيارة المكتبة.")
    }
    step("updated")
    previous?.let { (session, update) ->
        denied { checkInterviewIdentity(token, session) }
        denied { history(token, session) }
        denied { save(token, update) }
    }
    val final = answers(token).single()
    val saved = preferences(token)
    check(saved.home == PilotCity.stockholm && !saved.incoming && !saved.relocate)
    check(!participation(token).enabled && final.answer == "زيارة المكتبة.")
    check(!reviewAlerts(token).enabled)
    check(relationships(token).verified)
    val pending = checkNotNull(AnswerReview.edit(final, 0).confirm("Late edit", 1))
    step("revoke")
    check(identity(token) != IdentityStep.Verified)
    denied { answers(token) }
    denied { save(token, pending) }
    step("done")
}

fun main(args: Array<String>) = runBlocking {
    URL.setURLStreamHandlerFactory { scheme ->
        if (scheme == "file" || scheme == "jar" || scheme == "jrt") return@setURLStreamHandlerFactory null
        object : URLStreamHandler() {
            override fun openConnection(url: URL): HttpsURLConnection {
                check(scheme == "https")
                return LocalConnection(url)
            }
        }
    }
    val client = InterviewClient("demo-just-married", "offline-test-public-key")
    when (val role = args.single()) {
        "first", "second" -> client.exercise(role == "first")
        else -> client.introductionCheck(role, client.signIn(checkNotNull(input.readLine()), checkNotNull(input.readLine())))
    }
}
