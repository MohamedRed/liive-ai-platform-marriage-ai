package com.justmarriage.app

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.findViewTreeLifecycleOwner
import com.google.firebase.auth.PhoneAuthCredential
import com.google.firebase.auth.PhoneAuthProvider
import com.justmarriage.design.JMButton
import kotlinx.coroutines.*

private tailrec fun findActivity(context: Context): Activity? = when (context) {
    is Activity -> context
    is ContextWrapper -> findActivity(context.baseContext)
    else -> null
}

@Composable
fun PhonePanel(
    copy: ReviewLanguage, client: InterviewClient, available: Boolean, referral: SignupReferral? = null,
    clearEmail: () -> Unit, enter: (InterviewAccount) -> Unit, emailEntry: @Composable () -> Unit,
) {
    val context = LocalContext.current
    val policy = remember { PhoneAuth.configuration(context) }
    val activity = findActivity(context)
    val lifecycle = LocalView.current.findViewTreeLifecycleOwner()?.lifecycle
    var phone by remember { mutableStateOf(false) }
    if (!phone || policy == null || activity == null || lifecycle == null) {
        emailEntry()
        if (policy != null && activity != null && lifecycle != null) {
            TextButton(enabled = available, onClick = { clearEmail(); phone = true }) { Text(copy.phoneTitle) }
        }
        return
    }
    val scope = rememberCoroutineScope()
    var number by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var identifier by remember { mutableStateOf<String?>(null) }
    var automatic by remember { mutableStateOf<PhoneAuthCredential?>(null) }
    var sending by remember { mutableStateOf(false) }
    var work by remember { mutableStateOf<Job?>(null) }
    var count by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var generation by remember { mutableIntStateOf(0) }
    val received = identifier != null || automatic != null

    fun clear() {
        generation++
        work?.cancel()
        work = null
        sending = false
        number = ""
        code = ""
        identifier = null
        automatic = null
        count = false
        failed = false
    }

    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP && !sending) clear()
        }
        lifecycle.addObserver(observer)
        onDispose { lifecycle.removeObserver(observer); clear() }
    }
    LaunchedEffect(generation) {
        if (sending || received) { delay(300_000); clear(); failed = true }
    }

    fun submit() {
        if (!available || sending || work != null || lifecycle.currentState != Lifecycle.State.RESUMED) return
        failed = false
        if (!received) {
            val normalized = PhonePolicy.number(number) ?: run { failed = true; return }
            number = ""
            sending = true
            val attempt = ++generation
            fun current() = attempt == generation && work == null && scope.isActive
            PhoneAuth.request(activity, policy, normalized, copy.languageCode,
                sent = { if (current() && automatic == null) { identifier = it; sending = false } },
                verified = { if (current()) { automatic = it; code = ""; sending = false } },
                failed = { if (current()) { clear(); failed = true } })
            return
        }
        val credential = automatic ?: identifier?.takeIf { PhonePolicy.validCode(code) }?.let {
            PhoneAuthProvider.getCredential(it, code)
        } ?: run { failed = true; return }
        code = ""
        val consent = count
        work = scope.launch {
            try {
                val login = checkNotNull(PhoneAuth.confirm(context.applicationContext, policy, credential))
                ensureActive()
                val choice = referral?.consume(login.newAccount, consent)
                if (choice != null) client.countSignup(login.account.token, choice)
                ensureActive()
                if (lifecycle.currentState == Lifecycle.State.RESUMED) enter(login.account)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failed = true
            }
            work = null
        }
    }

    Text(copy.phoneTitle)
    val ready = work == null && !sending && available
    if (!received) {
        Text(copy.phoneNotice)
        Text(copy.signupTerms)
        OutlinedTextField(number, { number = it }, label = { Text(copy.phoneNumber) },
            modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = ready,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone))
    } else if (automatic != null) Text(copy.phoneAutomatic)
    else OutlinedTextField(code, { code = it }, label = { Text(copy.phoneCode) },
        modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = ready,
        visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
    if (referral?.available == true) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(count, { count = it }, enabled = ready)
            Text(copy.signupCount)
        }
    }
    if (failed) Text(if (received) copy.phoneInvalid else copy.phoneError)
    JMButton(if (received) copy.phoneVerify else copy.phoneRequest, ::submit, fullWidth = true, enabled = ready)
    if (sending || work != null) CircularProgressIndicator()
    if (received || sending) TextButton(enabled = work == null, onClick = ::clear) { Text(copy.phoneChange) }
    TextButton(enabled = work == null, onClick = { clear(); phone = false }) { Text(copy.phoneEmail) }
}
