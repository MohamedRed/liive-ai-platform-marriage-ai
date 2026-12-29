package com.justmarriage.app

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.findViewTreeLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

@Composable
fun RemovalPanel(
    copy: ReviewLanguage,
    client: InterviewClient,
    account: InterviewAccount,
    configuredProject: String,
    isOwner: () -> Boolean,
    onCancel: () -> Unit,
    onComplete: (Boolean) -> Unit,
) {
    var accepted by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val lifecycle = LocalView.current.findViewTreeLifecycleOwner()?.lifecycle
    fun active() = isOwner() && lifecycle?.currentState == Lifecycle.State.RESUMED

    fun submit() {
        if (busy || !active()) return
        val intent = client.removalIntent(account, configuredProject, accepted) ?: return
        busy = true
        accepted = false
        scope.launch {
            try {
                val project = client.checkRemoval(account)
                if (active()) {
                    client.remove(account, intent, project)
                    onComplete(true)
                }
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                if (isOwner()) onComplete(false)
            } finally {
                busy = false
            }
        }
    }

    Text(copy.removalTitle, fontSize = 24.sp, fontWeight = FontWeight.Bold)
    Text(copy.removalEffect)
    Text(copy.removalRetained)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked = accepted, onCheckedChange = { accepted = it }, enabled = !busy)
        Text(copy.removalAcknowledge)
    }
    TextButton(onClick = onCancel, enabled = !busy) { Text(copy.removalCancel, fontWeight = FontWeight.Bold) }
    TextButton(onClick = ::submit, enabled = accepted && !busy,
        colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)) {
        Text(copy.removalConfirm)
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
}
