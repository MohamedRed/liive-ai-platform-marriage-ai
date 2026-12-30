package com.justmarriage.app

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.findViewTreeLifecycleOwner
import androidx.lifecycle.withResumed
import io.livekit.android.renderer.TextureViewRenderer
import kotlinx.coroutines.launch

private enum class CallStatus { Ready, Waiting, Live, Failed, Ended }

@Composable
fun VideoPanel(
    copy: ReviewLanguage, client: InterviewClient, account: InterviewAccount,
    address: ConversationAddress, host: String, back: () -> Unit,
) {
    val view = LocalView.current
    val lifecycle = view.findViewTreeLifecycleOwner()?.lifecycle
    val scope = rememberCoroutineScope()
    var status by remember { mutableStateOf(CallStatus.Ready) }
    var grid by remember { mutableStateOf<VideoGrid?>(null) }
    var active by remember { mutableStateOf<SupervisedRoom?>(null) }

    fun clear() {
        active?.close()
        active = null
        grid = null
    }

    val permissions = listOf(Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO)
    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->
        if (status != CallStatus.Waiting) return@rememberLauncherForActivityResult
        if (lifecycle == null || !permissions.all { result[it] == true }) {
            status = CallStatus.Failed
            return@rememberLauncherForActivityResult
        }
        scope.launch {
            lifecycle.withResumed {
                if (status == CallStatus.Waiting && active == null) {
                    active = SupervisedRoom(client, account, address, show = {
                        grid = it
                        status = CallStatus.Live
                    }, ended = {
                        status = if (status == CallStatus.Live) CallStatus.Ended else CallStatus.Failed
                        clear()
                    }).also { it.start(view.context, scope, host) }
                }
            }
        }
    }
    DisposableEffect(lifecycle, account, address) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP || (event == Lifecycle.Event.ON_PAUSE && active != null)) {
                status = CallStatus.Ended
                clear()
            }
        }
        lifecycle?.addObserver(observer)
        onDispose { lifecycle?.removeObserver(observer); clear() }
    }
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(copy.videoTitle, style = MaterialTheme.typography.titleLarge)
        Text(when (status) {
            CallStatus.Ready -> copy.videoNote
            CallStatus.Waiting -> copy.videoWaiting
            CallStatus.Live -> copy.videoActive
            CallStatus.Failed -> copy.videoFailed
            CallStatus.Ended -> copy.videoEnded
        })
        if (status == CallStatus.Ready) {
            Button(onClick = {
                if (lifecycle?.currentState == Lifecycle.State.RESUMED && status == CallStatus.Ready) {
                    status = CallStatus.Waiting
                    request.launch(permissions.toTypedArray())
                }
            }) { Text(copy.videoJoin) }
        }
        TextButton(onClick = { status = CallStatus.Ended; clear(); back() }) {
            Text(if (status == CallStatus.Live || status == CallStatus.Waiting) copy.videoLeave else copy.videoClose)
        }
        grid?.let { VideoTiles(copy, it) }
    }
}

@Composable
private fun VideoTiles(copy: ReviewLanguage, grid: VideoGrid) {
    for (start in listOf(0, 2)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (slot in start..start + 1) {
                val seat = "seat-$slot"
                val track = grid.cameras.getValue(seat)
                Column(Modifier.weight(1f)) {
                    Text(when {
                        grid.local == seat -> copy.videoYou
                        slot < 2 -> copy.videoParticipant
                        else -> copy.videoWali
                    })
                    AndroidView(
                        modifier = Modifier.fillMaxWidth().aspectRatio(1f),
                        factory = { context ->
                            TextureViewRenderer(context).also {
                                grid.room.initVideoRenderer(it)
                                track.addRenderer(it)
                            }
                        },
                        onRelease = { track.removeRenderer(it); it.release() },
                    )
                }
            }
        }
    }
}
