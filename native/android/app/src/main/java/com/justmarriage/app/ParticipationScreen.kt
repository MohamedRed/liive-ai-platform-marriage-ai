package com.justmarriage.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.findViewTreeLifecycleOwner
import com.justmarriage.R
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

private enum class Failure { SignIn, Load, Change }

@Composable
fun ParticipationScreen(
    modifier: Modifier,
    copy: ReviewLanguage,
    choose: (ReviewLanguage) -> Unit,
    tab: AppTab = AppTab.Settings,
) {
    val settings = tab == AppTab.Settings
    val review = tab == AppTab.Wali
    val context = LocalContext.current
    val client = remember {
        InterviewClient(context.getString(R.string.jm_sandbox_project), context.getString(R.string.jm_sandbox_web_key))
    }
    val scope = rememberCoroutineScope()
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var account by remember { mutableStateOf<InterviewAccount?>(null) }
    var choice by remember { mutableStateOf<Participation?>(null) }
    var work by remember { mutableStateOf<Job?>(null) }
    var failure by remember { mutableStateOf<Failure?>(null) }

    fun close() {
        work?.cancel()
        work = null
        account = null
        choice = null
        email = ""
        password = ""
        failure = null
    }

    val lifecycle = LocalView.current.findViewTreeLifecycleOwner()?.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_STOP) close() }
        lifecycle?.addObserver(observer)
        onDispose { lifecycle?.removeObserver(observer); close() }
    }

    fun request(change: Participation? = null) {
        if (work != null || lifecycle?.currentState != Lifecycle.State.RESUMED) return
        val secret = password
        password = ""
        failure = null
        choice = null
        work = scope.launch {
            try {
                val auth = account ?: client.signIn(email, secret)
                account = auth
                email = ""
                if (settings) choice = client.participation(auth.token, change)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failure = when {
                    account == null -> Failure.SignIn
                    change == null -> Failure.Load
                    else -> Failure.Change
                }
            }
            work = null
        }
    }

    val available = work == null
    val direction = if (copy == ReviewLanguage.Arabic) LayoutDirection.Rtl else LayoutDirection.Ltr
    CompositionLocalProvider(LocalLayoutDirection provides direction) {
        Box(modifier.fillMaxSize().imePadding(), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 520.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(22.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                Box(Modifier.align(Alignment.End)) {
                    ReviewLanguageMenu(copy, JMColors.ink, choose)
                }
                val heading = when {
                    settings -> copy.networkHeading
                    review -> copy.waliTitle
                    else -> copy.proposalTitle
                }
                Text(heading, fontSize = 26.sp, fontWeight = FontWeight.Bold)
                if (settings) {
                    Text(copy.networkIntro)
                    Text(copy.networkDetail)
                } else if (!review) Text(copy.proposalNote)
                when (failure) {
                    Failure.SignIn -> Text(copy.networkLoginFailure)
                    Failure.Load -> Text(copy.networkUnavailable)
                    Failure.Change -> Text(copy.networkFailure)
                    null -> Unit
                }
                when {
                    !client.configured -> Text(if (settings) copy.networkBuild else copy.proposalBuild)
                    account == null -> PhonePanel(copy, client, available,
                        clearEmail = { email = ""; password = ""; failure = null },
                        enter = { account = it; request() }) {
                        TextField(email, { email = it }, label = { Text(copy.email) }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                            enabled = available, modifier = Modifier.fillMaxWidth())
                        TextField(password, { password = it }, label = { Text(copy.password) }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                            visualTransformation = PasswordVisualTransformation(), enabled = available,
                            modifier = Modifier.fillMaxWidth())
                        JMButton(copy.signIn, { request() }, fullWidth = true,
                            enabled = available && email.isNotBlank() && password.isNotEmpty())
                    }
                    !settings -> {
                        account?.let { auth ->
                            key(auth.uid, review) {
                                if (review) WaliExchangePanel(copy, client, auth)
                                else IntroductionPanel(copy, client, auth, false)
                            }
                        }
                        TextButton(onClick = ::close) { Text(copy.signOut) }
                    }
                    else -> {
                        choice?.let { current ->
                            Text(if (current.enabled) copy.networkEnabled else copy.networkDisabled,
                                fontSize = 19.sp, fontWeight = FontWeight.Bold)
                            if (current.enabled) Text(copy.networkEffect)
                            Button(onClick = { request(current) }, enabled = available,
                                modifier = Modifier.fillMaxWidth(), shape = JMShapes.md,
                                colors = ButtonDefaults.buttonColors(containerColor = JMColors.ink)) {
                                Text(if (current.enabled) copy.networkLeave else copy.networkJoin,
                                    color = JMPalette.White, textAlign = TextAlign.Center)
                            }
                        }
                        TextButton(onClick = { request() }, enabled = available) { Text(copy.networkReload) }
                        TextButton(onClick = ::close) { Text(copy.signOut) }
                        account?.let { auth ->
                            key(auth.uid) {
                                PreferencePanel(copy, client, auth)
                                AlertPanel(copy, client, auth)
                            }
                        }
                    }
                }
                if (!available) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }
        }
    }
}
