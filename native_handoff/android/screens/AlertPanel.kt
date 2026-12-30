package com.justmarriage.app

import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

@Composable
fun AlertPanel(copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount) {
    val scope = rememberCoroutineScope()
    var state by remember { mutableStateOf<ReviewAlerts?>(null) }
    var failed by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }

    fun request(disable: ReviewAlerts? = null) {
        if (busy) return
        busy = true
        state = null
        failed = false
        scope.launch {
            try {
                state = client.reviewAlerts(account.token, disable)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                failed = true
            } finally {
                busy = false
            }
        }
    }

    Text(copy.alertsHeading, fontSize = 20.sp, fontWeight = FontWeight.Bold)
    if (failed) Text(copy.alertsError)
    state?.let { current ->
        Text(if (current.enabled) copy.alertsOn else copy.alertsOff)
        if (current.enabled) TextButton(onClick = { request(current) }) { Text(copy.alertsDisable) }
    }
    TextButton(onClick = { request() }, enabled = !busy) { Text(copy.alertsCheck) }
    if (busy) CircularProgressIndicator()
}
