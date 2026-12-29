package com.justmarriage.app

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.justmarriage.design.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun WaliExchangePanel(copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount) {
    val scope = rememberCoroutineScope()
    var state by remember { mutableStateOf<WaliExchange?>(null) }
    var receipt by remember { mutableStateOf<String?>(null) }
    var invitation by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }

    fun load(request: WaliRequest? = null) {
        if (busy) return
        busy = true
        state = null
        receipt = null
        failed = false
        scope.launch {
            try {
                if (request != null) {
                    invitation = request.action == "invite"
                    receipt = client.exchange(account.token, request)
                }
                state = client.relationships(account.token)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                failed = true
            }
            busy = false
        }
    }

    LaunchedEffect(account) { load() }
    LaunchedEffect(receipt) {
        if (receipt == null) return@LaunchedEffect
        delay(120_000)
        receipt = null
    }
    receipt?.let {
        Text(if (invitation) copy.waliShare else copy.waliReply)
        CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
            Text(it, fontFamily = FontFamily.Monospace, fontSize = 16.sp)
        }
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (failed) Text(copy.waliError)
    state?.let { exchange ->
        if (exchange.assignments.isEmpty() && !exchange.verified && !exchange.claim) {
            Text(copy.waliContact)
            Text(copy.waliVerify)
        }
        exchange.assignments.forEach { row ->
            key(exchange, row.reference) {
                WaliAssignmentCard(copy, exchange, row) { load(it) }
            }
        }
        if (exchange.invite || exchange.claim) {
            key(exchange) { WaliStart(copy, exchange) { load(it) } }
        }
    }
    TextButton(onClick = { load() }, enabled = !busy) { Text(copy.waliReload) }
    if (state?.review == true) {
        Text(copy.proposalReview, fontSize = 22.sp, fontWeight = FontWeight.Bold)
        Text(copy.proposalReviewNote)
        IntroductionPanel(copy, client, account, true)
    }
}

@Composable
private fun WaliStart(copy: ReviewLanguage, state: WaliExchange, send: (WaliRequest) -> Unit) {
    var choice by remember { mutableStateOf<WaliRelation?>(null) }
    var code by remember { mutableStateOf("") }
    var expanded by remember { mutableStateOf(false) }
    Text(copy.waliPurpose)
    if (state.claim) {
        Text(copy.waliRole)
        WaliCode(copy.waliInvitation, code) { code = it }
    }
    Text(copy.waliRelationship, fontWeight = FontWeight.Bold)
    Box {
        OutlinedButton(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth(), shape = JMShapes.md) {
            Text(choice?.let { copy.nameOf(it) } ?: "—")
        }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            WaliRelation.entries.forEach { kind ->
                DropdownMenuItem(text = { Text(copy.nameOf(kind)) }, onClick = {
                    choice = kind
                    expanded = false
                })
            }
        }
    }
    val request = choice?.let { state.begin(it, code) }
    Button(onClick = { request?.let(send) }, enabled = request != null, modifier = Modifier.fillMaxWidth(),
        shape = JMShapes.md, colors = ButtonDefaults.buttonColors(containerColor = JMColors.ink)) {
        Text(if (state.claim) copy.waliClaim else copy.waliInvite)
    }
}

@Composable
private fun WaliAssignmentCard(
    copy: ReviewLanguage, state: WaliExchange, row: WaliAssignment, send: (WaliRequest) -> Unit,
) {
    var removing by remember { mutableStateOf(false) }
    var code by remember { mutableStateOf("") }
    val linked = row.stage == WaliStage.linked
    val end = if (linked) copy.waliRemove else copy.waliCancel
    JMCard(modifier = Modifier.fillMaxWidth()) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            row.relationship?.let { Text(copy.nameOf(it), fontSize = 19.sp, fontWeight = FontWeight.Bold) }
            if (state.assignments.size > 1) {
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    Text("#" + row.reference.take(8).uppercase(), fontFamily = FontFamily.Monospace)
                }
            }
            Text(when (row.stage) {
                WaliStage.invited -> copy.waliInvited
                WaliStage.claimed -> copy.waliClaimed
                WaliStage.answered -> copy.waliAnswered
                WaliStage.linked -> copy.waliLinked
            })
            if (removing) {
                if (linked) Text(copy.waliWarning)
                TextButton(onClick = { state.act(row, remove = true)?.let(send) }) {
                    Text(end, fontWeight = FontWeight.Bold)
                }
                TextButton(onClick = { removing = false }) { Text(copy.proposalCancel) }
            } else {
                if (!linked && !state.verified) Text(copy.waliVerify)
                state.act(row)?.let { request ->
                    TextButton(onClick = { send(request) }) {
                        Text(if (row.stage == WaliStage.answered) copy.waliAgain else copy.waliAttest)
                    }
                }
                if (state.verified && !state.wali && row.stage == WaliStage.answered && row.relationship != null) {
                    WaliCode(copy.waliResponse, code) { code = it }
                    val request = state.act(row, code)
                    TextButton(onClick = { request?.let(send) }, enabled = request != null) { Text(copy.waliConfirm) }
                }
                TextButton(onClick = { code = ""; removing = true }) { Text(end) }
            }
        }
    }
}

@Composable
private fun WaliCode(label: String, value: String, change: (String) -> Unit) {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
        OutlinedTextField(value, { if (it.length <= 24) change(it) }, singleLine = true,
            label = { Text(label) }, modifier = Modifier.fillMaxWidth(), visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
    }
}

private fun ReviewLanguage.nameOf(kind: WaliRelation) = when (kind) {
    WaliRelation.father -> waliFather
    WaliRelation.brother -> waliBrother
    WaliRelation.uncle -> waliUncle
    WaliRelation.other -> waliOther
}
