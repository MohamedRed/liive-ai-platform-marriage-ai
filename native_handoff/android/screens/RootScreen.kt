package com.justmarriage.app

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.graphics.vector.ImageVector
import com.justmarriage.design.*

@Composable
fun RootScreen(visualScreenKey: String? = null, referral: SignupReferral? = null) {
    val visualScreen = remember(visualScreenKey) { VisualParityScreen.from(visualScreenKey) }

    JustMarriageTheme {
        if (visualScreen == VisualParityScreen.Onboarding) {
            OnboardingScreen {}
            return@JustMarriageTheme
        }
        if (visualScreen == VisualParityScreen.Verification) {
            VerifyScreen()
            return@JustMarriageTheme
        }
        if (visualScreen == VisualParityScreen.Chat) {
            ChatScreen()
            return@JustMarriageTheme
        }
        if (visualScreen == VisualParityScreen.Membership) {
            MembershipScreen(onClose = {}, onGuarantee = {})
            return@JustMarriageTheme
        }
        if (visualScreen == VisualParityScreen.Guarantee) {
            GuaranteeScreen(onClose = {}, onSeeMembership = {})
            return@JustMarriageTheme
        }

        var tab by remember { mutableStateOf(visualScreen?.tab ?: AppTab.Profile) }
        var language by remember { mutableStateOf(ReviewLanguage.English) }
        val choose: (ReviewLanguage) -> Unit = { language = it }
        val direction = if (language == ReviewLanguage.Arabic) LayoutDirection.Rtl else LayoutDirection.Ltr

        CompositionLocalProvider(LocalLayoutDirection provides direction) {
            Scaffold(
                containerColor = JMColors.surfacePage,
                bottomBar = {
                    NavigationBar(containerColor = JMColors.surfaceCard) {
                        navItem(tab, AppTab.Talk, language.talk, Icons.Filled.Mic) { tab = it }
                        navItem(tab, AppTab.Matches, language.accountMatches, Icons.Filled.Favorite) { tab = it }
                        navItem(tab, AppTab.Profile, language.accountProfile, Icons.Filled.Person) { tab = it }
                        navItem(tab, AppTab.Wali, language.accountWali, Icons.Filled.Shield) { tab = it }
                        navItem(tab, AppTab.Settings, language.accountSettings, Icons.Filled.Settings) { tab = it }
                    }
                }
            ) { pad ->
                val mod = Modifier.padding(pad)
                when (tab) {
                    AppTab.Talk -> CounselorHomeScreen(
                        mod,
                        language = language,
                        choose = choose,
                        preview = visualScreen != null,
                        initialMode = if (visualScreen == null || visualScreen == VisualParityScreen.TalkType) CounselorMode.Text else CounselorMode.Voice,
                        initialConnected = visualScreen != VisualParityScreen.TalkIdle,
                    ) { tab = it }
                    AppTab.Matches -> if (visualScreen == null) ParticipationScreen(mod, language, choose, AppTab.Matches)
                        else MatchmakingScreen(mod, initialDetail = visualScreen == VisualParityScreen.MatchDetail)
                    AppTab.Profile -> if (visualScreen == null) AccountScreen(mod, language, choose, referral)
                        else ProfileQuestionnaireScreen(mod)
                    AppTab.Wali -> if (visualScreen == null) ParticipationScreen(mod, language, choose, AppTab.Wali) else WaliScreen(mod)
                    AppTab.Settings -> if (visualScreen == null) ParticipationScreen(mod, language, choose) else SettingsScreen(mod)
                }
            }
        }
    }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.navItem(
    current: AppTab, tab: AppTab, label: String, icon: ImageVector, onSelect: (AppTab) -> Unit,
) {
    NavigationBarItem(
        selected = current == tab,
        onClick = { onSelect(tab) },
        icon = { Icon(icon, contentDescription = label) },
        label = { Text(label) },
        colors = NavigationBarItemDefaults.colors(
            selectedIconColor = JMColors.primary,
            selectedTextColor = JMColors.primary,
            indicatorColor = JMColors.primarySoft,
            unselectedIconColor = JMPalette.Ink400,
            unselectedTextColor = JMPalette.Ink400,
        ),
    )
}
