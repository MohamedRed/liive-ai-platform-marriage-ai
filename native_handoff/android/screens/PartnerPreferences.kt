package com.justmarriage.app

import java.util.UUID

enum class PilotCity {
    uppsala, stockholm;
    val other get() = if (this == uppsala) stockholm else uppsala
}

data class PreferenceDraft(
    val revision: String? = null,
    val youngest: String = "",
    val oldest: String = "",
    val distance: String = "",
    val home: PilotCity? = null,
    val relocate: Boolean = false,
    val incoming: Boolean = false,
) {
    fun select(city: PilotCity) =
        if (city == home) this else copy(home = city, relocate = false, incoming = false)

    private fun number(text: String): Int? =
        if (text.length in 1..4 && text.all { it.isDigit() }) text.toIntOrNull() else null

    val valid: Boolean get() {
        val min = number(youngest) ?: return false
        val max = number(oldest) ?: return false
        val km = number(distance) ?: return false
        return home != null && min in 18..119 && max in min..119 && km in 0..1000
    }

    fun prepare(): PreferenceChange? {
        if (home == null || !valid) return null
        return PreferenceChange(UUID.randomUUID().toString(), revision,
            mapOf("min" to youngest.toInt(), "max" to oldest.toInt()),
            mapOf("home" to home.name, "maxDistanceKm" to distance.toInt(),
                "relocateTo" to if (relocate) listOf(home.other.name) else emptyList<String>(),
                "acceptIncoming" to incoming))
    }
}

class PreferenceChange(
    val requestId: String,
    val expectedRevision: String?,
    val ageRange: Map<String, Int>,
    val geography: Map<String, Any>,
)
