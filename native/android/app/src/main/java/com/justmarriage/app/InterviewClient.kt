package com.justmarriage.app

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.URL
import javax.net.ssl.HttpsURLConnection

class InterviewClient(private val project: String, private val webKey: String) {
    val configured = project.matches(Regex("[a-z][a-z0-9-]{4,28}[a-z0-9]")) &&
        webKey.matches(Regex("[A-Za-z0-9_-]{20,128}"))

    private suspend fun post(url: String, body: JSONObject, token: String? = null) = withContext(Dispatchers.IO) {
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
                if (token != null) setRequestProperty("Authorization", "Bearer $token")
            }
            connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            check(connection.responseCode == 200)
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }

    private suspend fun call(token: String, method: String, data: JSONObject) =
        post("https://us-central1-$project.cloudfunctions.net/marriageFunctions-$method",
            JSONObject().put("data", data), token).getJSONObject("result")

    suspend fun signIn(email: String, password: String): String {
        val input = JSONObject().put("email", email.trim()).put("password", password).put("returnSecureToken", true)
        val response = post("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=$webKey", input)
        return response.getString("idToken").also { check(it.isNotBlank()) }
    }

    suspend fun answers(token: String): List<InterviewAnswer> {
        val rows = call(token, "getReviewableAnswers", JSONObject()).getJSONArray("answers")
        return List(rows.length()) { index ->
            val row = rows.getJSONObject(index)
            InterviewAnswer(row.getString("questionId"), row.getString("question"),
                row.getString("answer"), row.getString("revision"))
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
