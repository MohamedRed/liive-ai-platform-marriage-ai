package com.justmarriage.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class InterviewClient(private val project: String, private val webKey: String) {
    val configured = project.matches(Regex("[a-z][a-z0-9-]{4,28}[a-z0-9]")) &&
        webKey.matches(Regex("[A-Za-z0-9_-]{20,128}"))

    private suspend fun post(url: String, body: JSONObject, token: String? = null, language: String? = null) = withContext(Dispatchers.IO) {
        check(configured)
        val connection = URL(url).openConnection() as HttpsURLConnection
        try {
            connection.apply {
                requestMethod = "POST"
                instanceFollowRedirects = false
                connectTimeout = 12_000
                readTimeout = 20_000
                useCaches = false
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                if (language != null) setRequestProperty("X-Firebase-Locale", language)
                if (token != null) setRequestProperty("Authorization", "Bearer $token")
            }
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            check(connection.responseCode == 200)
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }

    private suspend fun invoke(token: String, method: String, data: JSONObject, group: String) =
        post("https://us-central1-$project.cloudfunctions.net/$group-$method",
            JSONObject().put("data", data), token)

    private suspend fun call(token: String, method: String, data: JSONObject, group: String = "marriageFunctions") =
        invoke(token, method, data, group).getJSONObject("result")

    suspend fun reviewAlerts(token: String, disable: ReviewAlerts? = null): ReviewAlerts {
        if (disable != null) {
            val result = call(token, "setReviewAlerts", JSONObject(disable.optOut()))
            require(result.get("enabled") == false)
        }
        val current = call(token, "getReviewAlerts", JSONObject())
        return ReviewAlerts(current.get("enabled") as Boolean, current.get("revision") as String)
    }

    suspend fun video(token: String, revision: String): VideoAdmission {
        val payload = JSONObject().put("data", JSONObject().put("revision", revision))
        val data = post("https://us-central1-$project.cloudfunctions.net/livekitToken", payload, token)
            .getJSONObject("result")
        return VideoAdmission(data.get("url") as String, data.get("accessToken") as String,
            data.get("room") as String, data.get("seat") as String, data.get("revision") as String)
    }

    suspend fun relationships(token: String): WaliExchange {
        val reply = call(token, "manageWali", JSONObject().put("action", "list"))
        val rows = reply.getJSONArray("assignments")
        val assignments = List(rows.length()) { index ->
            val row = rows.getJSONObject(index)
            val kind = if (row.get("relationship") == JSONObject.NULL) null
                else WaliRelation.valueOf(row.get("relationship") as String)
            WaliAssignment(row.get("reference") as String, kind, WaliStage.valueOf(row.get("stage") as String))
        }
        return WaliExchange(reply.get("wali") as Boolean, reply.get("verified") as Boolean,
            reply.get("canClaim") as Boolean, assignments).also { check(it.valid) }
    }

    suspend fun exchange(token: String, request: WaliRequest): String? {
        val reply = call(token, "manageWali", JSONObject(request.data))
        val code = if (reply.has("code")) reply.get("code") as String else null
        check(request.accepts(code))
        return code
    }

    suspend fun introductions(account: InterviewAccount, review: Boolean): Introductions {
        val answered = if (review) null else call(account.token, "getMatchSummary", JSONObject()).getInt("answered")
        val method = if (review) "getWaliReviews" else "getMatchOverview"
        val rows = invoke(account.token, method, JSONObject(), "marriageFunctions").getJSONArray("result")
        val result = Introductions(answered, List(rows.length()) { index ->
            val row = rows.getJSONObject(index)
            check(review == row.has("userId") && review != row.has("id") &&
                review == row.has("approved") && review != row.has("accepted") && review == row.has("matchedUserId"))
            Introduction(row.get(if (review) "matchedUserId" else "id") as String,
                if (review) row.get("userId") as String else null, row.get("revision") as String,
                if (row.isNull("compatibility")) null else (row.get("compatibility") as Number).toDouble(),
                row.get(if (review) "approved" else "accepted") as Boolean, row.get("introduced") as Boolean)
        })
        check(result.valid(account.uid, review))
        return result
    }

    suspend fun conversation(token: String, address: ConversationAddress): ConversationPage {
        val data = call(token, "getSupervisedChatMessages", JSONObject(address.fields))
        val rows = data.getJSONArray("messages")
        val page = ConversationPage(data.get("chatId") as String, List(rows.length()) { index ->
            val item = rows.getJSONObject(index)
            ConversationPage.Entry(item.get("id") as String, item.get("body") as String, item.get("fromParticipant") as Boolean)
        })
        check(address.accepts(page))
        return page
    }

    suspend fun send(token: String, request: OutgoingMessage) {
        val data = call(token, "sendSupervisedChatMessage", JSONObject(request.fields))
        check(request.accepts(data.get("status") as String, data.get("chatId") as String, data.get("messageId") as String))
    }

    suspend fun decide(account: InterviewAccount, request: DecisionRequest) {
        val reply = call(account.token, request.method, JSONObject(request.data))
        check(request.accepts(reply.opt("status") as? String, reply.opt("recorded") as? Boolean,
            reply.opt("matchedUserId") as? String, reply.opt("targetUserId") as? String))
    }

    suspend fun signIn(email: String, password: String) = authenticate("signInWithPassword", email, password)

    suspend fun signUp(email: String, password: String) = authenticate("signUp", email, password)

    private suspend fun authenticate(operation: String, email: String, password: String): InterviewAccount {
        val input = JSONObject().put("email", email.trim()).put("password", password).put("returnSecureToken", true)
        val response = post("https://identitytoolkit.googleapis.com/v1/accounts:$operation?key=$webKey", input)
        return InterviewAccount(response.getString("idToken"), response.getString("localId")).also {
            check(it.token.isNotBlank() && it.uid.isNotBlank())
        }
    }

    suspend fun countSignup(token: String, choice: Map<String, Any>) {
        try {
            kotlinx.coroutines.withTimeoutOrNull(5_000) {
                call(token, "recordReferral", JSONObject(choice), "userFunctions")
            }
        } catch (cancel: kotlinx.coroutines.CancellationException) {
            throw cancel
        } catch (_: Exception) {
            // An unavailable counter must not change registration or trigger an automatic retry.
        }
    }

    suspend fun setup(token: String, name: AccountName) {
        val fields = JSONObject().put("firstName", name.firstName).put("lastName", name.lastName)
        val profile = JSONObject().put("name", fields).put("displayName", name.displayName)
        check(call(token, "updateUserProfile", profile, "userFunctions").getBoolean("success"))
    }

    suspend fun sendVerification(token: String, language: String) {
        val input = JSONObject().put("requestType", "VERIFY_EMAIL").put("idToken", token)
        val response = post("https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key=$webKey",
            input, language = language)
        check((response.opt("email") as? String)?.isNotBlank() == true)
    }

    suspend fun identity(token: String): IdentityStep {
        val data = call(token, "getIdentityStatus", JSONObject(), "identityVerificationFunctions")
        return IdentityStep.parse(data.getString("status"))
    }

    suspend fun startVerification(token: String): String? {
        val data = call(token, "createIdentityVerificationSession", JSONObject(), "identityVerificationFunctions")
        if (IdentityStep.parse(data.getString("status")) != IdentityStep.RequiresInput) return null
        return checkNotNull(IdentityStep.verificationLink(data.getString("url")))
    }

    fun removalEnabled(configuredProject: String) =
        configured && AccountRemoval.enabled(project, configuredProject)

    fun removalIntent(account: InterviewAccount, configuredProject: String, confirmed: Boolean): AccountRemoval? =
        if (configured) AccountRemoval.prepare(project, configuredProject, account.uid, confirmed) else null

    suspend fun checkRemoval(account: InterviewAccount): String =
        call(account.token, "checkAccountRemoval", JSONObject(), "userFunctions").get("projectId") as String

    suspend fun remove(account: InterviewAccount, intent: AccountRemoval, projectId: String) {
        check(project == projectId && intent.allows(projectId, account.uid))
        val address = "https://identitytoolkit.googleapis.com/v1/accounts:delete?key=$webKey"
        val receipt = post(address, JSONObject().put("idToken", account.token))
        check(AccountRemoval.removed(receipt.get("kind") as String))
    }

    suspend fun participation(token: String, change: Participation? = null): Participation {
        val data = JSONObject()
        change?.change()?.forEach { (key, value) -> data.put(key, value ?: JSONObject.NULL) }
        val method = if (change == null) "getNetworkParticipation" else "setNetworkParticipation"
        val result = call(token, method, data, "userFunctions")
        val revision = result.get("revision")
        val current = Participation(result.get("enabled") as Boolean,
            if (revision == JSONObject.NULL) null else revision as String)
        check(change == null || change.accepts(current))
        return current
    }

    suspend fun preferences(token: String): PreferenceDraft {
        val response = call(token, "getPartnerPreferences", JSONObject(), "userFunctions")
        if (response.get("preferences") == JSONObject.NULL) return PreferenceDraft()
        val saved = response.getJSONObject("preferences")
        val ages = saved.getJSONObject("ageRange")
        val area = saved.getJSONObject("geography")
        val home = PilotCity.valueOf(area.getString("home"))
        val moves = area.getJSONArray("relocateTo")
        check(moves.length() == 0 || moves.length() == 1 && moves.getString(0) == home.other.name)
        return PreferenceDraft(saved.getString("revision"), ages.getInt("min").toString(),
            ages.getInt("max").toString(), area.getInt("maxDistanceKm").toString(), home,
            moves.length() == 1, area.getBoolean("acceptIncoming")).also { check(it.valid) }
    }

    suspend fun savePreferences(token: String, change: PreferenceChange) {
        val data = JSONObject().put("requestId", change.requestId)
            .put("expectedRevision", change.expectedRevision ?: JSONObject.NULL)
            .put("ageRange", JSONObject(change.ageRange))
            .put("geography", JSONObject(change.geography))
        val result = call(token, "setPartnerPreferences", data, "userFunctions")
        check(result.getString("revision") == change.requestId)
    }

    suspend fun start(token: String, language: String): InterviewTicket {
        val reply = call(token, "startVoiceInterview", JSONObject().put("language", language))
        return InterviewTicket(reply.getString("url"), reply.getString("accessToken"),
            reply.getString("room"), reply.getString("sessionId"))
    }

    suspend fun checkInterviewIdentity(token: String, sessionId: String): Boolean =
        call(token, "checkInterviewIdentity", JSONObject().put("sessionId", sessionId)).get("verified") as Boolean

    suspend fun history(token: String, sessionId: String): String =
        call(token, "getReviewableAnswers", JSONObject().put("sessionId", sessionId)).getString("profile")

    suspend fun answers(token: String, sessionId: String? = null): List<InterviewAnswer> {
        val rows = call(token, "getReviewableAnswers", JSONObject().put("sessionId", sessionId)).getJSONArray("answers")
        return List(rows.length()) { index ->
            val row = rows.getJSONObject(index)
            InterviewAnswer(row.getString("questionId"), row.getString("question"),
                row.getString("answer"), row.getString("revision"), row.opt("section") as? String)
        }
    }

    suspend fun save(token: String, confirmation: Confirmation): String {
        val data = JSONObject()
        confirmation.fields.forEach { (key, value) -> data.put(key, value ?: JSONObject.NULL) }
        val result = call(token, "updateUserAnswers", data)
        check(result.getBoolean("success"))
        return result.getString("revision")
    }
}
