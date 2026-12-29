package com.justmarriage.app

import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.LayoutDirection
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

@Composable
fun ReviewLanguageMenu(copy: ReviewLanguage, choose: (ReviewLanguage) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick = { expanded = true }) { Text(copy.label, color = JMPalette.White) }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            ReviewLanguage.entries.forEach { lang ->
                DropdownMenuItem(text = { Text(lang.label) }, onClick = { choose(lang); expanded = false })
            }
        }
    }
}

@Composable
fun AnswerReviewPanel(modifier: Modifier, copy: ReviewLanguage) {
    val context = LocalContext.current
    val client = remember {
        InterviewClient(context.getString(R.string.jm_sandbox_project), context.getString(R.string.jm_sandbox_web_key))
    }
    val scope = rememberCoroutineScope()
    var job by remember { mutableStateOf<Job?>(null) }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var token by remember { mutableStateOf("") }
    var rows by remember { mutableStateOf(listOf<InterviewAnswer>()) }
    var review by remember { mutableStateOf<AnswerReview?>(null) }
    var draft by remember { mutableStateOf("") }
    var pending by remember { mutableStateOf(false) }
    var uncertain by remember { mutableStateOf(false) }
    var deadlinePassed by remember { mutableStateOf(false) }
    var notice by remember { mutableStateOf("") }

    fun clearReview() {
        review?.discard()
        review = null
        draft = ""
        uncertain = false
        deadlinePassed = false
        notice = ""
    }

    fun close() {
        job?.cancel()
        pending = false
        email = ""
        password = ""
        token = ""
        rows = emptyList()
        clearReview()
    }

    val lifecycle = LocalView.current.findViewTreeLifecycleOwner()?.lifecycle
    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event -> if (event == Lifecycle.Event.ON_STOP) close() }
        lifecycle?.addObserver(observer)
        onDispose { lifecycle?.removeObserver(observer); close() }
    }

    fun load() {
        if (pending) return
        clearReview()
        pending = true
        val secret = password
        password = ""
        job = scope.launch {
            try {
                val auth = token.ifEmpty { client.signIn(email, secret) }
                rows = client.answers(auth)
                token = auth
                email = ""
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                close()
                notice = copy.failed
            } finally {
                pending = false
            }
        }
    }

    fun save() {
        val active = review ?: return
        val payload = active.confirm(draft, SystemClock.elapsedRealtime()) ?: return
        pending = true
        job = scope.launch {
            try {
                val receipt = client.save(token, payload)
                if (!active.finish(true, receipt)) error("Missing receipt")
                rows = rows.map { row ->
                    if (row.questionId == payload.fields["questionId"]) row.copy(answer = draft.trim(), revision = receipt)
                    else row
                }
                clearReview()
                notice = copy.saved
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                active.finish(false, null)
                if (deadlinePassed) clearReview() else uncertain = true
                notice = copy.uncertain
            } finally {
                pending = false
            }
        }
    }

    LaunchedEffect(review) {
        val open = review ?: return@LaunchedEffect
        delay(120_000)
        if (review === open && pending) deadlinePassed = true
        if (review === open && !pending) {
            clearReview()
            notice = copy.expired
        }
    }

    val direction = if (copy == ReviewLanguage.Arabic) LayoutDirection.Rtl else LayoutDirection.Ltr
    CompositionLocalProvider(LocalLayoutDirection provides direction, LocalContentColor provides JMPalette.White) {
        Column(modifier.fillMaxWidth().imePadding().verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(JMSpace.x3)) {
            Text(copy.title, fontFamily = JMFontFamily.Sans, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            if (notice.isNotEmpty()) Text(notice, modifier = Modifier.fillMaxWidth())
            val active = review
            when {
                !client.configured -> Text(copy.unavailable)
                token.isEmpty() -> {
                    TextField(email, { email = it }, label = { Text(copy.email) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                        enabled = !pending, modifier = Modifier.fillMaxWidth())
                    TextField(password, { password = it }, label = { Text(copy.password) }, singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                        visualTransformation = PasswordVisualTransformation(), enabled = !pending,
                        modifier = Modifier.fillMaxWidth())
                    JMButton(copy.signIn, ::load, fullWidth = true,
                        enabled = !pending && email.isNotBlank() && password.isNotEmpty())
                }
                active == null -> {
                    if (rows.isEmpty() && !pending) Text(copy.empty)
                    rows.forEach { row ->
                        TextButton(enabled = !pending, onClick = {
                            notice = ""
                            draft = row.answer
                            review = AnswerReview.edit(row, SystemClock.elapsedRealtime())
                        }) { Text(row.question, color = JMPalette.White, modifier = Modifier.fillMaxWidth()) }
                    }
                    JMButton(copy.reload, ::load, enabled = !pending, fullWidth = true)
                    TextButton(onClick = ::close) { Text(copy.signOut, color = JMPalette.White) }
                }
                else -> {
                    Text(active.question)
                    Text(copy.note)
                    TextField(draft, { draft = it }, enabled = !pending && !uncertain, minLines = 3, maxLines = 8,
                        label = { Text(copy.answer) }, modifier = Modifier.fillMaxWidth())
                    JMButton(copy.confirm, ::save, fullWidth = true,
                        enabled = !pending && draft.trim().length in 1..2000)
                    if (uncertain) TextButton(onClick = ::load, enabled = !pending) {
                        Text(copy.reload, color = JMPalette.White)
                    }
                    TextButton(onClick = ::clearReview, enabled = !pending) { Text(copy.discard, color = JMPalette.White) }
                }
            }
        }
    }
}
