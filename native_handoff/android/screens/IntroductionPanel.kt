package com.justmarriage.app

import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalContext
import com.justmarriage.R
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.NumberFormat
import java.util.Locale

@Composable
fun IntroductionPanel(copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount, review: Boolean) {
    val scope = rememberCoroutineScope()
    val videoHost = LocalContext.current.getString(R.string.jm_video_sandbox_host)
    var video by remember { mutableStateOf<ConversationAddress?>(null) }
    var selected by remember { mutableStateOf<ConversationAddress?>(null) }
    var current by remember { mutableStateOf<Introductions?>(null) }
    var busy by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var deadline by remember { mutableLongStateOf(0) }

    fun refresh(request: DecisionRequest? = null) {
        if (busy) return
        busy = true
        current = null
        failed = false
        scope.launch {
            try {
                if (request != null) client.decide(account, request)
                val latest = client.introductions(account, review)
                deadline = SystemClock.elapsedRealtime() + 60_000
                current = latest
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failed = true
            }
            busy = false
        }
    }

    LaunchedEffect(account, review) { refresh() }
    LaunchedEffect(current) {
        val loaded = current ?: return@LaunchedEffect
        delay(60_000)
        if (loaded === current) current = null
    }

    video?.let { address ->
        VideoPanel(copy, client, account, address, videoHost) {
            video = null
            refresh()
        }
        return
    }
    selected?.let { address ->
        ConversationPanel(copy, client, account, address) {
            selected = null
            refresh()
        }
        return
    }
    current?.let { loaded ->
        loaded.answered?.let { Text(copy.proposalAnswered + " " + it) }
        if (loaded.rows.isEmpty()) Text(copy.proposalEmpty)
        loaded.rows.forEach { row ->
            key(row.revision) {
                IntroductionDecision(copy, row, video = if (InterviewTicket.configured(videoHost)) ({
                    if (current === loaded && SystemClock.elapsedRealtime() < deadline) {
                        video = row.conversation
                        current = null
                    }
                }) else null, open = {
                    if (current === loaded && SystemClock.elapsedRealtime() < deadline) {
                        selected = row.conversation
                        current = null
                    }
                }) { choice ->
                    if (current === loaded && SystemClock.elapsedRealtime() < deadline) {
                        row.request(choice)?.let { refresh(it) }
                    }
                }
            }
        }
    }
    if (failed) Text(copy.proposalError)
    if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
    TextButton(onClick = { refresh() }, enabled = !busy) { Text(copy.proposalRetry) }
}

@Composable
private fun IntroductionDecision(copy: ReviewLanguage, row: Introduction, video: (() -> Unit)?,
                                 open: () -> Unit, act: (IntentChoice) -> Unit) {
    var pending by remember { mutableStateOf<IntentChoice?>(null) }
    val score = row.compatibility
    val title = when {
        row.wali -> copy.proposalReview
        score == null -> copy.proposalTitle
        else -> copy.proposalEstimate + " " + NumberFormat.getPercentInstance(Locale.forLanguageTag(copy.languageCode))
            .apply { maximumFractionDigits = 1 }.format(score / 100)
    }
    val end = if (row.recorded) copy.proposalWithdraw else copy.proposalDecline
    JMCard(modifier = Modifier.fillMaxWidth()) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, fontSize = 19.sp, fontWeight = FontWeight.Bold)
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                Text("#" + row.revision.take(8).uppercase(), fontSize = 14.sp)
            }
            if (row.recorded) Text(when {
                row.introduced -> copy.proposalIntroduced
                row.wali -> copy.proposalApproved
                else -> copy.proposalAccepted
            })
            val selected = pending
            if (selected != null) {
                Text(if (selected == IntentChoice.Block) copy.proposalBlockNote else copy.proposalConfirm)
                TextButton(onClick = { act(selected) }) {
                    Text(if (selected == IntentChoice.Block) copy.proposalBlock else end, fontWeight = FontWeight.Bold)
                }
                if (selected == IntentChoice.Block) {
                    TextButton(onClick = { act(IntentChoice.BlockAndReport) }) { Text(copy.proposalReport) }
                }
                TextButton(onClick = { pending = null }) { Text(copy.proposalCancel) }
            } else {
                if (row.conversation != null) {
                    TextButton(onClick = open) { Text(copy.chatOpen, fontWeight = FontWeight.Bold) }
                    if (video != null) TextButton(onClick = video) { Text(copy.videoTitle) }
                }
                if (!row.recorded) {
                    Button(onClick = { act(IntentChoice.Accept) }, shape = JMShapes.md,
                        colors = ButtonDefaults.buttonColors(containerColor = JMColors.ink)) {
                        Text(if (row.wali) copy.proposalApprove else copy.proposalAccept)
                    }
                }
                TextButton(onClick = { pending = IntentChoice.End }) { Text(end) }
                if (!row.wali) TextButton(onClick = { pending = IntentChoice.Block }) { Text(copy.proposalBlock) }
            }
        }
    }
}
