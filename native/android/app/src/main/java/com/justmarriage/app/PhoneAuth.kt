package com.justmarriage.app

import android.app.Activity
import android.content.Context
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseException
import com.google.firebase.FirebaseOptions
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.PhoneAuthCredential
import com.google.firebase.auth.PhoneAuthOptions
import com.google.firebase.auth.PhoneAuthProvider
import com.justmarriage.R
import kotlinx.coroutines.suspendCancellableCoroutine
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume

class PhoneLogin(val account: InterviewAccount, val newAccount: Boolean)

object PhoneAuth {
    private const val name = "JustMarriedPhone"
    private var confirming = false

    fun configuration(context: Context) = PhonePolicy.configure(
        context.getString(R.string.jm_sandbox_project), context.getString(R.string.jm_phone_sandbox_project),
        context.getString(R.string.jm_phone_app_id), context.getString(R.string.jm_sandbox_web_key),
    )

    private fun auth(context: Context, policy: PhonePolicy): FirebaseAuth {
        val app = FirebaseApp.getApps(context).singleOrNull { it.name == name } ?: FirebaseApp.initializeApp(
            context.applicationContext, FirebaseOptions.Builder().setProjectId(policy.project)
                .setApplicationId(policy.appId).setApiKey(policy.key).setGcmSenderId(policy.sender).build(), name,
        )
        check(app.options.projectId == policy.project && app.options.applicationId == policy.appId)
        return FirebaseAuth.getInstance(app)
    }

    fun request(
        activity: Activity, policy: PhonePolicy, phone: String, language: String,
        sent: (String) -> Unit, verified: (PhoneAuthCredential) -> Unit, failed: () -> Unit,
    ) {
        try {
            check(!confirming && PhonePolicy.number(phone) == phone)
            val service = auth(activity, policy)
            service.signOut()
            service.setLanguageCode(language)
            val callbacks = object : PhoneAuthProvider.OnVerificationStateChangedCallbacks() {
                override fun onCodeSent(id: String, token: PhoneAuthProvider.ForceResendingToken) = sent(id)
                override fun onVerificationCompleted(credential: PhoneAuthCredential) = verified(credential)
                override fun onVerificationFailed(exception: FirebaseException) = failed()
            }
            PhoneAuthProvider.verifyPhoneNumber(
                PhoneAuthOptions.newBuilder(service).setActivity(activity).setPhoneNumber(phone)
                    .setCallbacks(callbacks).setTimeout(60L, TimeUnit.SECONDS).build(),
            )
        } catch (_: Exception) {
            failed()
        }
    }

    // Complete cleanup even if the requesting screen was dismissed during sign-in.
    suspend fun confirm(context: Context, policy: PhonePolicy, credential: PhoneAuthCredential): PhoneLogin? {
        check(!confirming)
        val service = auth(context, policy)
        return suspendCancellableCoroutine { reply ->
            confirming = true
            fun finish(result: PhoneLogin?) {
                service.signOut()
                confirming = false
                if (reply.isActive) reply.resume(result)
            }
            try {
                service.signInWithCredential(credential).addOnCompleteListener { task ->
                    val result = if (task.isSuccessful) task.result else null
                    val user = result?.user
                    if (!reply.isActive || user == null || user.uid.isBlank() || user.phoneNumber.isNullOrBlank()) {
                        finish(null)
                        return@addOnCompleteListener
                    }
                    user.getIdToken(false).addOnCompleteListener { token ->
                        val id = if (token.isSuccessful) token.result?.token else null
                        if (id.isNullOrBlank() || service.currentUser?.uid != user.uid) finish(null)
                        else finish(PhoneLogin(InterviewAccount(id, user.uid), result.additionalUserInfo?.isNewUser == true))
                    }
                }
            } catch (_: Exception) {
                finish(null)
            }
        }
    }
}
