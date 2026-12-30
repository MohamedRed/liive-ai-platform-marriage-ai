package com.justmarriage.app

import android.content.Intent
import android.os.Bundle
import com.justmarriage.BuildConfig
import com.justmarriage.R
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val data = intent?.data
        val visualScreen = when {
            !BuildConfig.VISUAL_PREVIEW -> null
            data == null -> intent?.getStringExtra("visual_screen")
            data.scheme == "justmarriage" && data.host == "visual" -> data.getQueryParameter("screen")
            else -> null
        }
        val referral = if (intent?.action == Intent.ACTION_VIEW && savedInstanceState == null) {
            SignupReferral.parse(intent.dataString, getString(R.string.jm_referral_host))
        } else null
        if (data?.scheme == "https") intent.data = null
        setContent {
            RootScreen(visualScreenKey = visualScreen, referral = referral)
        }
    }
}
