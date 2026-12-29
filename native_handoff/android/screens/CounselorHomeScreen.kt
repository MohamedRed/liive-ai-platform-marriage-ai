// CounselorHomeScreen.kt — voice-first home with a Talk / Type toggle (Compose).
package com.justmarriage.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.justmarriage.design.*

enum class CounselorMode { Voice, Text }

@Composable
fun CounselorHomeScreen(
    modifier: Modifier = Modifier,
    initialMode: CounselorMode = CounselorMode.Voice,
    initialConnected: Boolean = false,
    preview: Boolean = false,
    language: ReviewLanguage,
    choose: (ReviewLanguage) -> Unit,
    onTab: (AppTab) -> Unit,
) {
    var mode by remember { mutableStateOf(initialMode) }
    var connected by remember { mutableStateOf(initialConnected) }
    var boundaryNotice by remember { mutableStateOf<String?>(null) }

    Column(
        modifier.fillMaxSize().background(JMColors.ink).padding(JMSpace.x5),
        verticalArrangement = Arrangement.spacedBy(JMSpace.x4),
    ) {
        if (preview) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Text("JUST", fontFamily = JMFontFamily.Display, fontSize = 22.sp, color = JMPalette.White)
                    Spacer(Modifier.width(5.dp))
                    Text("MARRIAGE", fontFamily = JMFontFamily.Display, fontSize = 18.sp, color = JMColors.primary,
                        modifier = Modifier.clip(JMShapes.xs).background(JMColors.secondary).padding(horizontal = 6.dp, vertical = 1.dp))
                }
                Spacer(Modifier.weight(1f))
                Icon(
                    Icons.Filled.Notifications,
                    contentDescription = "Notifications",
                    tint = JMPalette.White.copy(alpha = 0.8f),
                    modifier = Modifier.clickable {
                        boundaryNotice = PreviewJustMarriageServices.current.notifications.openNotifications().message()
                    },
                )
            }

            boundaryNotice?.let {
                Text(
                    it,
                    color = JMPalette.White.copy(alpha = 0.72f),
                    fontFamily = JMFontFamily.Sans,
                    fontSize = 12.sp,
                    modifier = Modifier.align(Alignment.End),
                )
            }
        } else {
            Text("Just Married", fontFamily = JMFontFamily.Sans, fontSize = 20.sp,
                fontWeight = FontWeight.Bold, color = JMPalette.White)
        }

        // Toggle
        Row(
            Modifier.align(Alignment.CenterHorizontally).clip(CircleShape)
                .background(JMPalette.White.copy(alpha = 0.1f)).padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            toggleChip(language.talk, Icons.Filled.Mic, mode == CounselorMode.Voice) { mode = CounselorMode.Voice }
            toggleChip(language.review, Icons.Filled.ChatBubble, mode == CounselorMode.Text) { mode = CounselorMode.Text }
        }

        if (mode == CounselorMode.Voice && preview) {
            VoiceBody(connected, onToggleConnect = { connected = !connected }, onTab = onTab)
        } else {
            ReviewLanguageMenu(language, choose = choose)
            AnswerReviewPanel(Modifier.weight(1f), language, mode == CounselorMode.Voice)
        }
    }
}

@Composable
private fun toggleChip(label: String, icon: androidx.compose.ui.graphics.vector.ImageVector, on: Boolean, onClick: () -> Unit) {
    Row(
        Modifier.clip(CircleShape).background(if (on) JMPalette.White else Color.Transparent)
            .clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Icon(icon, contentDescription = null, tint = if (on) JMColors.ink else JMPalette.White.copy(alpha = 0.75f),
            modifier = Modifier.size(16.dp))
        Text(label, color = if (on) JMColors.ink else JMPalette.White.copy(alpha = 0.75f),
            fontFamily = JMFontFamily.Sans, fontWeight = FontWeight.Bold, fontSize = 13.sp)
    }
}

@Composable
private fun ColumnScope.VoiceBody(connected: Boolean, onToggleConnect: () -> Unit, onTab: (AppTab) -> Unit) {
    Spacer(Modifier.weight(1f))
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(JMSpace.x6)) {
        JMBadge("AI MARRIAGE COUNSELOR", tone = JMBadgeTone.Cyan)
        VoiceOrb(connected)
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                if (connected) "Listening..." else "Tap to start your session",
                color = JMPalette.White,
                fontFamily = JMFontFamily.Sans,
                fontWeight = FontWeight.ExtraBold,
                fontSize = 22.sp,
                textAlign = TextAlign.Center,
            )
            if (connected) Text(
                "“What matters most to you in a spouse?”",
                color = JMPalette.White.copy(alpha = 0.72f),
                fontFamily = JMFontFamily.Sans,
                fontSize = 16.sp,
                textAlign = TextAlign.Center,
                modifier = Modifier.widthIn(max = 300.dp),
            )
        }
        if (connected) {
            Row(
                Modifier.clip(CircleShape).border(1.5.dp, JMPalette.White.copy(alpha = 0.45f), CircleShape)
                    .clickable(onClick = onToggleConnect).padding(horizontal = 22.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Icon(Icons.Filled.MicOff, null, tint = JMPalette.White, modifier = Modifier.size(18.dp))
                Text("End session", color = JMPalette.White, fontFamily = JMFontFamily.Sans, fontWeight = FontWeight.Bold, fontSize = 14.sp)
            }
        } else {
            JMButton("Start talking", onClick = onToggleConnect, variant = JMButtonVariant.Primary, size = JMButtonSize.Lg, pill = true)
        }
    }
    Spacer(Modifier.weight(1f))
    Row(horizontalArrangement = Arrangement.spacedBy(JMSpace.x3)) {
        shortcut(Modifier.weight(1f), Icons.Filled.Favorite, "Matches", "1 new") { onTab(AppTab.Matches) }
        shortcut(Modifier.weight(1f), Icons.Filled.Person, "Profile", "62%") { onTab(AppTab.Profile) }
    }
}

@Composable
private fun VoiceOrb(connected: Boolean) {
    Box(Modifier.size(190.dp), contentAlignment = Alignment.Center) {
        Box(
            Modifier.size(174.dp).clip(CircleShape).background(
                Brush.radialGradient(
                    listOf(JMColors.secondary.copy(alpha = if (connected) 0.18f else 0.08f), Color.Transparent),
                ),
            ),
        )
        Box(
            Modifier.size(132.dp).clip(CircleShape).background(
                Brush.radialGradient(
                    listOf(JMColors.primary.copy(alpha = if (connected) 0.32f else 0.14f), Color.Transparent),
                ),
            ),
        )
        Box(
            Modifier.size(116.dp).clip(CircleShape).background(JMPalette.White.copy(alpha = 0.08f))
                .border(1.dp, JMPalette.White.copy(alpha = 0.12f), CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            JMVoiceBars(active = connected, tint = JMColors.primary, height = if (connected) 66.dp else 48.dp)
        }
    }
}

@Composable
private fun shortcut(modifier: Modifier, icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, sub: String, onClick: () -> Unit) {
    Row(
        modifier.clip(JMShapes.lg).background(JMPalette.White.copy(alpha = 0.08f)).clickable(onClick = onClick).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(icon, null, tint = JMColors.secondary, modifier = Modifier.size(22.dp))
        Column {
            Text(label, color = JMPalette.White, fontFamily = JMFontFamily.Sans, fontWeight = FontWeight.Bold, fontSize = 15.sp)
            Text(sub, color = JMPalette.White.copy(alpha = 0.7f), fontFamily = JMFontFamily.Sans, fontSize = 12.sp)
        }
    }
}

// Voice bar visualizer.
@Composable
fun JMVoiceBars(active: Boolean, tint: Color, height: Dp, barCount: Int = 7) {
    val transition = rememberInfiniteTransition(label = "bars")
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
        repeat(barCount) { i ->
            val scale by transition.animateFloat(
                initialValue = 0.25f, targetValue = 1f,
                animationSpec = infiniteRepeatable(
                    tween(900, delayMillis = (i % 4) * 120, easing = JMMotion.EaseOut), RepeatMode.Reverse),
                label = "bar$i",
            )
            val barHeight = if (active) height * scale else height * idleBarScale(i)
            val barTint = if (active) tint else tint.copy(alpha = 0.82f)
            Box(Modifier.width(8.dp).height(barHeight).clip(JMShapes.pill).background(barTint))
        }
    }
}

private fun idleBarScale(index: Int): Float {
    return IdleBarScales[index % IdleBarScales.size]
}

private val IdleBarScales = listOf(0.32f, 0.44f, 0.36f, 0.52f, 0.36f, 0.44f, 0.32f)
