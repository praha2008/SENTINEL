package app.sentinel.capture

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.provider.Telephony
import androidx.core.content.ContextCompat
import app.sentinel.SentinelApp
import app.sentinel.core.CapturePolicy
import app.sentinel.core.budget.Periods
import app.sentinel.core.model.Source
import app.sentinel.core.model.Txn
import app.sentinel.data.CaptureOutcome
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.time.Duration
import java.time.Instant

/**
 * The catch-up path (opt-in, needs READ_SMS): reads recent bank SMS from the inbox and runs each
 * through exactly the same capture as a live notification. Runs when the app opens and every few
 * hours from WorkManager, so payments are found even if the phone stopped SENTINEL in the
 * background. Already-handled messages are skipped by fingerprint; message text is never stored.
 */
object InboxScanner {
    private val lock = Mutex()

    fun hasPermission(ctx: Context) =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.READ_SMS) == PackageManager.PERMISSION_GRANTED

    /** Returns the payments it newly recorded (unconfirmed ones still need a Yes / No). */
    suspend fun scan(app: SentinelApp): List<Txn> = lock.withLock {
        if (!app.profiles.inboxScan.value || !app.profiles.onboarded.value || !hasPermission(app)) return emptyList()
        withContext(Dispatchers.IO) {
            val now = app.now()
            val profile = app.profiles.profile.value
            // First run: from the start of this budget month. Later: a day of overlap, since some
            // SMS arrive late. Never more than 45 days back.
            val monthStart = Periods.monthly(now.atZone(profile.zone).toLocalDate(), profile.cycleStartDay).start
                .atStartOfDay(profile.zone).toInstant()
            val last = app.profiles.inboxScannedUpTo
            val since = maxOf(
                if (last == 0L) monthStart else Instant.ofEpochMilli(last).minus(Duration.ofDays(1)),
                now.minus(Duration.ofDays(45)),
            )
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
}
