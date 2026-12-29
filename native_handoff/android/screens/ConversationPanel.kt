package com.justmarriage.app

import android.os.SystemClock
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun ConversationPanel(
    copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount,
    address: ConversationAddress, onClose: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf<ConversationPage?>(null) }
    var pending by remember { mutableStateOf<OutgoingMessage?>(null) }
    var busy by remember { mutableStateOf(false) }
    var draft by remember { mutableStateOf("") }
    var failed by remember { mutableStateOf(false) }
    var deadline by remember { mutableLongStateOf(0) }

    fun load(sending: Boolean = false) {
        if (busy) return
        if (sending) {
            if (address.readOnly || SystemClock.elapsedRealtime() >= deadline) return
            if (pending == null && page == null) return
            pending = pending ?: address.prepare(draft) ?: return
        }
        val request = if (sending) pending else null
        busy = true
        page = null
        failed = false
        scope.launch {
            try {
                if (request != null) {
                    client.send(account.token, request)
                    pending = null
                    draft = ""
                }
                val latest = client.conversation(account.token, address)
                deadline = SystemClock.elapsedRealtime() + 60_000
                page = latest
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failed = true
                draft = ""
            }
            busy = false
        }
    }

    LaunchedEffect(account, address) { load() }
    LaunchedEffect(deadline) {
        if (deadline == 0L) return@LaunchedEffect
        delay((deadline - SystemClock.elapsedRealtime()).coerceAtLeast(0))
        page = null
        deadline = 0
    }
    Text(if (address.readOnly) copy.chatReadOnly else copy.chatNote)
    if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
    if (!busy && pending != null) Text(copy.chatUncertain)
    else if (failed) Text(copy.chatError)
    page?.let { current ->
        if (current.messages.isEmpty()) Text(copy.chatEmpty)
        if (current.messages.size == 50) Text(copy.chatLatest)
        current.messages.forEach { entry ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                val label = when {
                    !entry.fromParticipant -> copy.chatOther
                    address.readOnly -> copy.chatMember
                    else -> copy.chatYou
                }
                Text(label, fontWeight = FontWeight.Bold)
                Text(entry.body)
            }
        }
        if (!address.readOnly && pending == null) {
            OutlinedTextField(draft, { if (it.length <= 2000) draft = it }, label = { Text(copy.chatInput) },
                keyboardOptions = KeyboardOptions(autoCorrectEnabled = false), modifier = Modifier.fillMaxWidth(),
                minLines = 2, maxLines = 5)
        }
    }
    if (!address.readOnly && deadline > 0 && (pending != null || page != null)) {
        Button(onClick = { load(true) }, enabled = !busy && (pending != null || draft.isNotBlank()),
            modifier = Modifier.fillMaxWidth(), shape = JMShapes.md,
            colors = ButtonDefaults.buttonColors(containerColor = JMColors.ink)) {
            Text(if (pending == null) copy.chatSend else copy.chatRetry)
        }
    }
    TextButton(onClick = { load() }, enabled = !busy) { Text(copy.chatRefresh) }
    TextButton(onClick = onClose) { Text(copy.chatClose) }
}
