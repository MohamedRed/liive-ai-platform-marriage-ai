package com.justmarriage.app

import java.net.URI

class AccountName private constructor(val firstName: String, val lastName: String) {
    val displayName get() = "$firstName $lastName"

    companion object {
        fun from(first: String, last: String): AccountName? {
            val name = AccountName(first.trim(), last.trim())
            return name.takeIf { it.firstName.length in 1..80 && it.lastName.length in 1..80 }
        }
    }
}

enum class IdentityStep(val code: String, val canStart: Boolean = false) {
    VerifyContact("verify_contact"), Start("start", true), RequiresInput("requires_input", true),
    Processing("processing"), Underage("underage"), Incomplete("incomplete", true),
    Redacted("redacted", true), Canceled("canceled", true), Expired("expired", true), Verified("verified");

    companion object {
        fun parse(value: String) = entries.single { it.code == value }

        fun verificationLink(value: String): String? {
            if (!value.startsWith("https://verify.stripe.com/")) return null
            val url = runCatching { URI(value) }.getOrNull() ?: return null
            return value.takeIf { url.scheme == "https" && url.host == "verify.stripe.com" &&
                url.userInfo == null && url.port == -1 && url.path.length > 1 }
        }
    }
}
