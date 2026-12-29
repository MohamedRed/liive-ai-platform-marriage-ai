package com.justmarriage.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

@Composable
fun PreferencePanel(copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount) {
    var draft by remember { mutableStateOf(PreferenceDraft()) }
    var original by remember { mutableStateOf<PreferenceDraft?>(null) }
    var pending by remember { mutableStateOf<PreferenceChange?>(null) }
    var busy by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var saved by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun request(change: PreferenceChange?) {
        if (busy) return
        pending = change
        busy = true
        failed = false
        saved = false
        if (change == null) original = null
        scope.launch {
            try {
                draft = if (change == null) client.preferences(account.token) else {
                    client.savePreferences(account.token, change)
                    draft.copy(revision = change.requestId)
                }
                original = draft
                pending = null
                saved = change != null
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failed = true
            }
            busy = false
        }
    }

    LaunchedEffect(account) { request(null) }
    Text(copy.prefHeading, fontSize = 22.sp, fontWeight = FontWeight.Bold)
    Text(copy.prefDetail)
    if (original != null) {
        val enabled = !busy && pending == null
        Text(copy.prefBounds)
        PreferenceNumber(copy.prefYoungest, draft.youngest, enabled) { draft = draft.copy(youngest = it) }
        PreferenceNumber(copy.prefOldest, draft.oldest, enabled) { draft = draft.copy(oldest = it) }
        Text(copy.prefCity, fontWeight = FontWeight.SemiBold)
        var expanded by remember { mutableStateOf(false) }
        val cities = mapOf(PilotCity.uppsala to copy.prefUppsala, PilotCity.stockholm to copy.prefStockholm)
        Box {
            OutlinedButton(onClick = { expanded = true }, enabled = enabled) {
                Text(cities[draft.home] ?: copy.prefChoose)
            }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                cities.forEach { (city, label) ->
                    DropdownMenuItem(text = { Text(label) }, enabled = enabled, onClick = {
                        draft = draft.select(city)
                        expanded = false
                    })
                }
            }
        }
        PreferenceNumber(copy.prefDistance, draft.distance, enabled) { draft = draft.copy(distance = it) }
        Text(copy.prefRadius)
        draft.home?.let { home ->
            Text(copy.prefMoves)
            PreferenceToggle(copy.prefMove + " " + cities.getValue(home.other), draft.relocate, enabled) {
                draft = draft.copy(relocate = it)
            }
            PreferenceToggle(copy.prefIncoming, draft.incoming, enabled) { draft = draft.copy(incoming = it) }
        }
        Button(onClick = { (pending ?: draft.prepare())?.let { request(it) } },
            enabled = !busy && draft.valid && draft != original, modifier = Modifier.fillMaxWidth(),
            shape = JMShapes.md, colors = ButtonDefaults.buttonColors(containerColor = JMColors.ink)) {
            Text(copy.prefSave)
        }
        if (saved && draft == original) Text(copy.prefSaved)
    }
    if (busy) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
    if (failed) Text(if (pending == null) copy.networkUnavailable else copy.networkFailure)
    TextButton(onClick = { request(null) }, enabled = !busy) { Text(copy.prefReload) }
}

@Composable
private fun PreferenceNumber(label: String, value: String, enabled: Boolean, change: (String) -> Unit) {
    OutlinedTextField(value, change, label = { Text(label) }, modifier = Modifier.fillMaxWidth(),
        singleLine = true, enabled = enabled, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
}

@Composable
private fun PreferenceToggle(label: String, checked: Boolean, enabled: Boolean, change: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(checked, enabled, Role.Checkbox, change),
        horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Checkbox(checked, onCheckedChange = null, enabled = enabled)
        Text(label)
    }
}
