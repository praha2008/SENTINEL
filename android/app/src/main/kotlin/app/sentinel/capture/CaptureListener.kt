package app.sentinel.capture

import android.app.Notification
import android.os.Bundle
import android.os.Parcelable
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import app.sentinel.core.CapturePolicy
import app.sentinel.core.model.Source
import app.sentinel.data.CaptureOutcome
import app.sentinel.notify.Notifier
import app.sentinel.sentinel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.time.Instant

/**
 * Reads payment notifications: bank SMS shown by your SMS app, and GPay / Navi / PhonePe alerts.
 *
 * The system only connects this service after you turn on Notification Access for SENTINEL.
 * [CapturePolicy] drops everything that isn't from a payment app or a bank-style SMS sender
 * (chats, OTPs, offers) before any parsing. Message text is never stored.
 */
class CaptureListener : NotificationListenerService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex() // one message at a time, so an SMS and a GPay alert for the same payment dedupe

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        if (sbn.packageName == packageName) return
        val n = sbn.notification ?: return
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        val extras = n.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()

        for (m in messages(extras, title, sbn.postTime)) {
            val decision = CapturePolicy.decide(sbn.packageName, m.sender, m.text)
            if (!decision.shouldQueue) continue
            val source = if (decision.channel == "sms") Source.SMS else Source.NOTIFICATION
            scope.launch { handle(m, source) }
        }
    }

    private suspend fun handle(m: Msg, source: Source) = lock.withLock {
        val app = applicationContext.sentinel
        if (!app.profiles.onboarded.value) return@withLock
        when (val out = app.repo.capture(m.text, m.sender, source, Instant.ofEpochMilli(m.at))) {
            is CaptureOutcome.Recorded ->
                if (!out.txn.confirmed) Notifier.ask(this, out.txn, out.question)
                else Notifier.afterConfirm(this, out.txn, emptyList())
            CaptureOutcome.Nothing -> Unit
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    private data class Msg(val text: String, val sender: String?, val at: Long)

    /**
     * SMS apps use "messaging style" notifications holding the latest few messages of a
     * conversation; others have one text. Already-handled messages are skipped by fingerprint.
     */
    private fun messages(extras: Bundle, title: String?, postedAt: Long): List<Msg> {
        @Suppress("DEPRECATION")
        val bundles: Array<Parcelable>? = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
        val conv = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
        val fromStyle = bundles.orEmpty().takeLast(5).mapNotNull { p ->
            val b = p as? Bundle ?: return@mapNotNull null
            val text = b.getCharSequence("text")?.toString()?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            val sender = b.getCharSequence("sender")?.toString() ?: conv ?: title
            Msg(text, sender, b.getLong("time", postedAt).takeIf { it > 0 } ?: postedAt)
        }
        if (fromStyle.isNotEmpty()) return fromStyle
        val text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: extras.getCharSequence(Notification.EXTRA_TEXT))
            ?.toString()?.takeIf { it.isNotBlank() } ?: return emptyList()
        return listOf(Msg(text, title, postedAt))
    }
}
