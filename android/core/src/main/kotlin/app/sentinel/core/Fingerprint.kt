package app.sentinel.core

import java.security.MessageDigest

/**
 * Stable fingerprint of a message, used to ignore the same SMS / notification when Android
 * re-posts it (updates, reboots). Only this hash is stored, never the message text.
 */
object Fingerprint {
    fun normalize(text: String): String = text.trim().lowercase().replace(Regex("""\s+"""), " ")

    fun of(text: String): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(normalize(text).toByteArray(Charsets.UTF_8))
        return digest.joinToString("") { "%02x".format(it) }
    }
}
