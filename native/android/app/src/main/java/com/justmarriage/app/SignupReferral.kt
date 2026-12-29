package com.justmarriage.app

class SignupReferral private constructor(private var code: String?) {
    val available get() = code != null

    fun discard() { code = null }

    fun consume(newAccount: Boolean, consent: Boolean): Map<String, Any>? {
        val value = code
        discard()
        if (!newAccount || !consent || value == null) return null
        return mapOf("code" to value, "consent" to true)
    }

    companion object {
        fun parse(link: String?, host: String): SignupReferral? {
            if (link == null || host.length > 253 ||
                !host.matches(Regex("([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}"))) return null
            val prefix = "https://$host/auth/firebase/sign-up#ref="
            if (!link.startsWith(prefix)) return null
            val value = link.substring(prefix.length)
            return if (value.matches(Regex("[a-f0-9]{48}"))) SignupReferral(value) else null
        }
    }
}
