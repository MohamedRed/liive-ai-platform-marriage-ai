package com.justmarriage.app

import android.content.Context
import io.livekit.android.ConnectOptions
import io.livekit.android.LiveKit
import io.livekit.android.events.RoomEvent
import io.livekit.android.events.collect
import io.livekit.android.room.Room
import io.livekit.android.room.participant.Participant
import io.livekit.android.room.participant.RemoteParticipant
import io.livekit.android.room.track.RemoteTrackPublication
import io.livekit.android.room.track.Track
import io.livekit.android.room.track.VideoTrack
import kotlinx.coroutines.*

class VideoGrid(val room: Room, val local: String, val cameras: Map<String, VideoTrack>)

class SupervisedRoom(
    private val client: InterviewClient,
    private val account: InterviewAccount,
    private val address: ConversationAddress,
    private val show: (VideoGrid) -> Unit,
    private val ended: () -> Unit,
) {
    private var session: Job? = null
    private var room: Room? = null
    private var gate: VideoAccess? = null
    private var closed = false

    fun start(context: Context, scope: CoroutineScope, host: String) {
        check(!closed && session == null && InterviewTicket.configured(host))
        session = scope.launch {
            try {
                withTimeout(120_000) {
                    val ticket = client.video(account.token, address.revision)
                    check(!closed && ticket.valid(host, address.revision, address.readOnly))
                    val channel = LiveKit.create(context.applicationContext)
                    room = channel
                    gate = VideoAccess(ticket)
                    this@launch.launch(start = CoroutineStart.UNDISPATCHED) {
                        channel.events.collect { event ->
                            when (event) {
                                is RoomEvent.Reconnecting, is RoomEvent.Disconnected,
                                is RoomEvent.ParticipantDisconnected, is RoomEvent.TrackSubscriptionFailed,
                                is RoomEvent.TrackMuted, is RoomEvent.TrackUnpublished,
                                is RoomEvent.TrackUnsubscribed -> end()
                                is RoomEvent.ParticipantConnected -> if (channel.remoteParticipants.size > 1) end()
                                else -> Unit
                            }
                        }
                    }
                    channel.connect(ticket.url, ticket.accessToken, ConnectOptions(autoSubscribe = false))
                    while (channel.remoteParticipants.isEmpty()) delay(100)
                    relay(channel)
                    check(channel.localParticipant.setCameraEnabled(true))
                    relay(channel)
                    check(channel.localParticipant.setMicrophoneEnabled(true))
                    val publications = awaitPublications(channel)
                    publications.values.forEach { it.setSubscribed(true) }
                    while (publications.values.any { it.track == null }) {
                        verify(channel, publications)
                        delay(100)
                    }
                    verify(channel, publications)
                    val local = channel.localParticipant.getTrackPublication(Track.Source.CAMERA)?.track as VideoTrack
                    val cameras = publications.values.filter { it.source == Track.Source.CAMERA }
                        .associate { it.name.removeSuffix("-camera") to (it.track as VideoTrack) }
                    show(VideoGrid(channel, ticket.seat, cameras + (ticket.seat to local)))
                    publications
                }.let { active ->
                    withTimeout(900_000) {
                        while (isActive) {
                            val channel = checkNotNull(room)
                            verify(channel, active)
                            check(active.values.all { it.track != null })
                            delay(150)
                        }
                    }
                }
            } catch (_: Exception) {
                // Transport errors may contain credentials.
            } finally {
                end()
            }
        }
    }

    private fun relay(channel: Room): RemoteParticipant {
        val peer = channel.remoteParticipants.values.single()
        check(!closed && channel.state == Room.State.CONNECTED &&
            gate?.verify(channel.name, channel.localParticipant.identity?.value, peer.identity?.value,
                peer.sid.value, peer.kind == Participant.Kind.AGENT) == true)
        return peer
    }

    private suspend fun awaitPublications(channel: Room): Map<String, RemoteTrackPublication> {
        val access = checkNotNull(gate)
        while (true) {
            val tracks = relay(channel).trackPublications.values.map { it as RemoteTrackPublication }
            check(tracks.distinctBy { it.name }.size == tracks.size)
            for (track in tracks) {
                val camera = track.source == Track.Source.CAMERA && track.kind == Track.Kind.VIDEO
                val mic = track.source == Track.Source.MICROPHONE && track.kind == Track.Kind.AUDIO
                check(!track.muted && (camera || mic) && access.permits(track.name, camera))
            }
            if (tracks.size == access.expected.size) return tracks.associateBy { it.sid }
            delay(100)
        }
    }

    private fun verify(channel: Room, active: Map<String, RemoteTrackPublication>) {
        val tracks = relay(channel).trackPublications
        check(tracks.size == active.size && active.all { (id, pub) -> tracks[id] === pub && !pub.muted })
    }

    private fun end() {
        if (closed) return
        close()
        ended()
    }

    fun close() {
        if (closed) return
        closed = true
        gate?.close()
        session?.cancel()
        room?.let {
            it.disconnect()
            it.release()
        }
        room = null
    }
}
