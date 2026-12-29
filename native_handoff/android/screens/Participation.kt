package com.justmarriage.app

import java.util.UUID

class Participation(val enabled: Boolean, val revision: String?) {
    init {
        require(revision == null || UUID.fromString(revision).toString() == revision)
    }

    fun change(): Map<String, Any?> = if (enabled) mapOf("enabled" to false)
        else mapOf("enabled" to true, "consentVersion" to "unified-network-v1", "expectedRevision" to revision)

    fun accepts(receipt: Participation): Boolean =
        receipt.enabled != enabled && receipt.revision != null && receipt.revision != revision
}
