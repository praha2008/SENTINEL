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
import app.sentinel.widget.LeftWidget
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

/**
 * Runs every hour:
 * 1. checks the SMS inbox for missed bank messages (if allowed) and asks about them,
 * 2. refreshes the home-screen widget (so it resets on the 1st without opening the app),
 * 3. in the daytime (8 am to 10 pm), posts the hourly "₹2,140 left to spend" update,
 * 4. reminds about friends whose "remind every N days" has passed.
 */
class ReminderWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        val app = applicationContext.sentinel
        if (!app.profiles.onboarded.value) return Result.success()

        // Catch-up: bank SMS the live listener missed (phone stopped SENTINEL, etc.).
        runCatching { InboxScanner.scan(app) }.getOrDefault(emptyList())
            .filter { !it.confirmed }
            .forEach { Notifier.ask(applicationContext, it, Guide.question(it)) }

        val now = app.now()
        val s = app.repo.stateNow()
        LeftWidget.refresh(applicationContext, s)

        val hour = ZonedDateTime.ofInstant(now, app.profiles.profile.value.zone).hour
        if (!isDaytime(hour)) return Result.success()

        // WorkManager can run a little early or twice; keep it to about once an hour.
        if (app.profiles.hourly.value && now.toEpochMilli() - app.profiles.lastHourlyAt >= 50 * 60_000L) {
            val (title, body) = Guide.hourly(s.sts, s.balances, s.peopleById, s.unconfirmed.size)
            Notifier.hourly(applicationContext, title, body)
            app.profiles.lastHourlyAt = now.toEpochMilli()
        }

        val (due, _) = Guide.reminders(s.balances, s.people, now)
        for (r in due) {
            Notifier.reminder(applicationContext, r)
            app.repo.markReminded(r.person.id)
        }
        return Result.success()
    }

    companion object {
        fun isDaytime(hour: Int) = hour in 8..21

        fun schedule(ctx: Context) {
            val req = PeriodicWorkRequestBuilder<ReminderWorker>(1, TimeUnit.HOURS).build()
            // UPDATE so phones that had the old 4-hour schedule switch to hourly.
            WorkManager.getInstance(ctx).enqueueUniquePeriodicWork("friend-reminders", ExistingPeriodicWorkPolicy.UPDATE, req)
        }
    }
}
