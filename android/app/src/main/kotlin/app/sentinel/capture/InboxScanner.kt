package app.sentinel.capture

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.provider.Telephony
import androidx.core.content.ContextCompat
import app.sentinel.SentinelApp
import app.sentinel.core.CapturePolicy
import app.sentinel.core.model.Source
import app.sentinel.core.model.Txn
import app.sentinel.data.CaptureOutcome
import app.sentinel.notify.Notifier
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.time.Duration
import java.time.Instant

/**
 * The catch-up path (opt-in, needs READ_SMS): reads recent bank SMS from the inbox and runs each
 * through exactly the same capture as a live notification. Runs when the app opens and every hour
 * from WorkManager, so payments are found even if the phone stopped SENTINEL in the background.
 *
 * It only looks at the last [LOOK_BACK] and never before the app was installed. Every message it
 * has handled is remembered by fingerprint (whether you said Yes or No), so it is never asked
 * about twice. Message text is never stored.
 */
object InboxScanner {
    private val lock = Mutex()
    val LOOK_BACK: Duration = Duration.ofDays(3)

    fun hasPermission(ctx: Context) =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.READ_SMS) == PackageManager.PERMISSION_GRANTED

    /** Returns the payments it newly recorded (unconfirmed ones still need a Yes / No). */
    suspend fun scan(app: SentinelApp): List<Txn> = lock.withLock {
        if (!app.profiles.inboxScan.value || !app.profiles.onboarded.value || !hasPermission(app)) return emptyList()
        withContext(Dispatchers.IO) {
            val now = app.now()
            // Never before install, never more than 3 days back. After the first run, start a day
            // before the last message seen, since some SMS arrive late (fingerprints stop repeats).
            val floor = maxOf(app.installedAt(), now.minus(LOOK_BACK))
            trimOldFinds(app, floor)
            val last = app.profiles.inboxScannedUpTo
            val since = if (last == 0L) floor else maxOf(floor, Instant.ofEpochMilli(last).minus(Duration.ofDays(1)))
            val found = mutableListOf<Txn>()
            var newest = last
            app.contentResolver.query(
                Telephony.Sms.Inbox.CONTENT_URI,
                arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.BODY, Telephony.Sms.DATE),
                "${Telephony.Sms.DATE} >= ?", arrayOf(since.toEpochMilli().toString()),
                "${Telephony.Sms.DATE} ASC",
            )?.use { c ->
                while (c.moveToNext()) {
                    val sender = c.getString(0) ?: continue
                    val body = c.getString(1) ?: continue
                    val at = c.getLong(2)
                    newest = maxOf(newest, at)
                    if (!CapturePolicy.isBankSender(sender)) continue
                    if (CapturePolicy.classifyText(body) != CapturePolicy.Verdict.CANDIDATE) continue
                    val out = app.repo.capture(body, sender, Source.SMS, Instant.ofEpochMilli(at))
                    if (out is CaptureOutcome.Recorded) found += out.txn
                }
            }
            if (newest > last) app.profiles.inboxScannedUpTo = newest
            found
        }
    }

    /**
     * 2.1.0 looked back a whole month, which flooded new installs with old payments. Once, remove
     * the unanswered ones from before [floor]. Their fingerprints stay, so they never come back.
     */
    private suspend fun trimOldFinds(app: SentinelApp, floor: Instant) {
        if (app.profiles.trimmedOldInbox) return
        app.repo.stateNow().unconfirmed
            .filter { it.source == Source.SMS && it.occurredAt < floor }
            .forEach { app.repo.deleteTxn(it.id); Notifier.cancel(app, Notifier.askId(it.id)) }
        app.profiles.trimmedOldInbox = true
    }
}
