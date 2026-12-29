package com.justmarriage.app

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.findViewTreeLifecycleOwner
import com.justmarriage.R
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private enum class EntryAction { Enter, Finish, Send, Refresh, Verify }
private enum class AccountNotice { Failure, Incomplete, Sent, External, Removed, RemovalUnknown }

@Composable
fun AccountScreen(
    modifier: Modifier, copy: ReviewLanguage, choose: (ReviewLanguage) -> Unit, referral: SignupReferral?,
) {
    val context = LocalContext.current
    val client = remember {
        InterviewClient(context.getString(R.string.jm_sandbox_project), context.getString(R.string.jm_sandbox_web_key))
    }
    val scope = rememberCoroutineScope()
    val deletionProject = context.getString(R.string.jm_deletion_sandbox_project)
    var removing by remember { mutableStateOf(false) }
    var creating by remember { mutableStateOf(referral?.available == true) }
    var countSignup by remember { mutableStateOf(false) }
    var first by remember { mutableStateOf("") }
    var last by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var account by remember { mutableStateOf<InterviewAccount?>(null) }
    var setup by remember { mutableStateOf<AccountName?>(null) }
    var status by remember { mutableStateOf<IdentityStep?>(null) }
    var notice by remember { mutableStateOf<AccountNotice?>(null) }
    var work by remember { mutableStateOf<Job?>(null) }

    fun close() {
        work?.cancel()
        work = null
        creating = false
        removing = false
        referral?.discard()
        countSignup = false
        first = ""
        last = ""
        email = ""
        password = ""
        account = null
        setup = null
        status = null
        notice = null
    }

    val lifecycle = LocalView.current.findViewTreeLifecycleOwner()?.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_STOP) close() }
        lifecycle?.addObserver(observer)
        onDispose { lifecycle?.removeObserver(observer); close() }
    }

    LaunchedEffect(status) {
        if (status == null || status == IdentityStep.VerifyContact) return@LaunchedEffect
        delay(60_000)
        status = null
    }

    fun request(action: EntryAction) {
        if (work != null || lifecycle?.currentState != Lifecycle.State.RESUMED) return
        val secret = password
        password = ""
        status = null
        notice = null
        work = scope.launch {
            try {
                if (action == EntryAction.Enter) {
                    if (creating) {
                        val name = checkNotNull(AccountName.from(first, last))
                        account = client.signUp(email, secret)
                        setup = name
                    } else account = client.signIn(email, secret)
                    if (!creating) referral?.discard()
                    email = ""
                    first = ""
                    last = ""
                }
                val token = checkNotNull(account).token
                val name = setup
                if (name != null || action == EntryAction.Send) {
                    if (name != null) client.setup(token, name)
                    setup = null
                    status = IdentityStep.VerifyContact
                    client.sendVerification(token, copy.languageCode)
                    notice = AccountNotice.Sent
                    val choice = referral?.consume(newAccount = creating, consent = countSignup)
                    countSignup = false
                    if (choice != null) client.countSignup(token, choice)
                } else {
                    val link = if (action == EntryAction.Verify) client.startVerification(token) else null
                    if (link == null) status = client.identity(token)
                    else {
                        check(lifecycle.currentState == Lifecycle.State.RESUMED)
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(link)).addCategory(Intent.CATEGORY_BROWSABLE))
                    }
                }
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                notice = when {
                    setup != null -> AccountNotice.Incomplete
                    action == EntryAction.Verify -> AccountNotice.External
                    else -> AccountNotice.Failure
                }
            }
            work = null
        }
    }

    val ready = work == null
    Box(modifier.fillMaxSize().imePadding(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 520.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(22.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically) {
                Text("Just Married", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                ReviewLanguageMenu(copy, JMColors.ink, choose)
            }
            val owner = account
            if (removing && owner != null) {
                RemovalPanel(copy, client, owner, deletionProject,
                    isOwner = { removing && account === owner }, onCancel = { removing = false }) { removed ->
                    close()
                    notice = if (removed) AccountNotice.Removed else AccountNotice.RemovalUnknown
                }
                return@Column
            }
            when (notice) {
                AccountNotice.Removed -> Text(copy.removalDone)
                AccountNotice.RemovalUnknown -> Text(copy.removalFailed)
                AccountNotice.Failure -> Text(copy.signupError)
                AccountNotice.Incomplete -> Text(copy.signupPending)
                AccountNotice.External -> Text(copy.proofFailed)
                AccountNotice.Sent -> Text(copy.signupSent)
                null -> Unit
            }
            when {
                !client.configured -> Text(copy.proofDisabled)
                account == null -> PhonePanel(copy, client, ready, referral,
                    clearEmail = { email = ""; password = ""; first = ""; last = ""; countSignup = false; notice = null },
                    enter = { account = it; creating = false; request(EntryAction.Refresh) }) {
                    Text(if (creating) copy.signupTitle else copy.signIn, fontSize = 26.sp, fontWeight = FontWeight.Bold)
                    Text(copy.signupIntro)
                    if (creating) {
                        OutlinedTextField(first, { first = it }, label = { Text(copy.signupFirst) },
                            modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = ready)
                        OutlinedTextField(last, { last = it }, label = { Text(copy.signupLast) },
                            modifier = Modifier.fillMaxWidth(), singleLine = true, enabled = ready)
                    }
                    OutlinedTextField(email, { email = it }, label = { Text(copy.email) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                        enabled = ready, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(password, { password = it }, label = { Text(copy.password) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        visualTransformation = PasswordVisualTransformation(), enabled = ready,
                        modifier = Modifier.fillMaxWidth())
                    if (creating) {
                        Text(copy.signupMinimum)
                        Text(copy.signupTerms)
                        if (referral?.available == true) {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Checkbox(countSignup, { countSignup = it }, enabled = ready)
                                Text(copy.signupCount)
                            }
                        }
                    }
                    val valid = !creating || password.length >= 6 && AccountName.from(first, last) != null
                    JMButton(if (creating) copy.signupCreate else copy.signIn, { request(EntryAction.Enter) },
                        enabled = ready && valid && email.isNotBlank() && password.isNotEmpty(), fullWidth = true)
                    TextButton(onClick = {
                        val next = !creating
                        close()
                        creating = next
                    }, enabled = ready) { Text(if (creating) copy.signIn else copy.signupTitle) }
                }
                else -> {
                    if (setup != null) {
                        JMButton(copy.signupRetry, { request(EntryAction.Finish) }, enabled = ready, fullWidth = true)
                    } else {
                        status?.let { step ->
                            Text(copy.titleFor(step), fontSize = 22.sp, fontWeight = FontWeight.Bold)
                            if (step == IdentityStep.VerifyContact) {
                                TextButton(onClick = { request(EntryAction.Send) }, enabled = ready) { Text(copy.proofSend) }
                            } else if (step.canStart) {
                                if (step == IdentityStep.Start) Text(copy.waliFirst)
                                Text(copy.proofIntro)
                                Text(copy.proofPrivacy)
                                JMButton(if (step == IdentityStep.RequiresInput) copy.proofResume else copy.proofAction,
                                    { request(EntryAction.Verify) }, enabled = ready, fullWidth = true)
                            }
                        }
                        TextButton(onClick = { request(EntryAction.Refresh) }, enabled = ready) { Text(copy.proofReload) }
                    }
                    TextButton(onClick = ::close) { Text(copy.signOut) }
                    if (client.removalEnabled(deletionProject)) {
                        TextButton(onClick = { removing = true }, enabled = ready) { Text(copy.removalOpen) }
                    }
                }
            }
            if (!ready) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
        }
    }
}

private fun ReviewLanguage.titleFor(step: IdentityStep) = when (step) {
    IdentityStep.Start -> proofStart
    IdentityStep.VerifyContact -> proofEmail
    IdentityStep.Processing -> proofProcessing
    IdentityStep.RequiresInput -> proofRequiresInput
    IdentityStep.Underage -> proofUnderage
    IdentityStep.Incomplete -> proofIncomplete
    IdentityStep.Verified -> proofVerified
    IdentityStep.Redacted -> proofRedacted
    IdentityStep.Expired -> proofExpired
    IdentityStep.Canceled -> proofCanceled
}
