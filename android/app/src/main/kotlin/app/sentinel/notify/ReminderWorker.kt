package app.sentinel.notify

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import app.sentinel.capture.InboxScanner
import app.sentinel.core.guide.Guide
import app.sentinel.sentinel
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

/**
 * Runs a few times a day. First it checks the SMS inbox for missed bank messages (if allowed).
 * Then, for each friend with an open balance whose "remind every N days" has
 * passed, shows "You still owe Rahul ₹200." (or "Rahul still owes you ₹150."). Quiet at night.
 */
class ReminderWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext.sentinel
        if (!app.profiles.onboarded.value || !Notifier.canPost(applicationContext)) return Result.success()

        // Catch-up: bank SMS the live listener missed (phone stopped SENTINEL, etc.).
        runCatching { InboxScanner.scan(app) }.getOrDefault(emptyList())
            .filter { !it.confirmed }
            .forEach { Notifier.ask(applicationContext, it, Guide.question(it)) }

        val now = app.now()
        val hour = ZonedDateTime.ofInstant(now, app.profiles.profile.value.zone).hour
        if (hour !in 9..21) return Result.success()

        val s = app.repo.stateNow()
        val (due, _) = Guide.reminders(s.balances, s.people, now)
        for (r in due) {
            Notifier.reminder(applicationContext, r)
            app.repo.markReminded(r.person.id)
        }
        return Result.success()
    }

    companion object {
        fun schedule(ctx: Context) {
            val req = PeriodicWorkRequestBuilder<ReminderWorker>(4, TimeUnit.HOURS).build()
            WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("friend-reminders", ExistingPeriodicWorkPolicy.KEEP, req)
        }
    }
}
