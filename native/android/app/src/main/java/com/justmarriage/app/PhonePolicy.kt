package com.justmarriage.app

class PhonePolicy private constructor(val project: String, val appId: String, val key: String) {
    val sender get() = appId.split(":")[1]

    companion object {
        fun configure(project: String, enabled: String, appId: String, key: String): PhonePolicy? {
            if (project != enabled || !project.matches(Regex("[a-z][a-z0-9-]{4,28}[a-z0-9]")) ||
                !appId.matches(Regex("1:[0-9]{1,20}:android:[a-f0-9]{16,64}")) ||
                !key.matches(Regex("[A-Za-z0-9_-]{20,128}"))) return null
            return PhonePolicy(project, appId, key)
        }

        fun number(input: String) = input.replace(Regex("[\\s()-]"), "")
            .takeIf { it.matches(Regex("\\+[1-9][0-9]{7,14}")) }

        fun validCode(input: String) = input.matches(Regex("[0-9]{6}"))
    }
}
