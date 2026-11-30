package app.sentinel.notify

import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import app.sentinel.R
import app.sentinel.core.guide.Note
import app.sentinel.core.guide.Reminder
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Money
import app.sentinel.ui.MainActivity

/** Every notification SENTINEL shows. All text comes from the core's fixed templates. */
object Notifier {
    const val CH_ASK = "ask"
    const val CH_GUIDE = "guide"
    const val CH_REMIND = "reminders"
    const val CH_HOURLY = "hourly"
    const val HOURLY_ID = 3_000_001

    const val EXTRA_TXN = "txnId"
    const val EXTRA_TAB = "tab"
    const val EXTRA_PERSON = "personId"

    fun createChannels(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannels(listOf(
            NotificationChannel(CH_ASK, "Spend questions", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "\"You spent ₹300 at Geetham, right?\" with Yes / No buttons"
            },
            NotificationChannel(CH_GUIDE, "Money tips", NotificationManager.IMPORTANCE_LOW).apply {
                description = "How much is left after you confirm a spend"
            },
            NotificationChannel(CH_REMIND, "Friend reminders", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Money you owe friends, or they owe you"
            },
            // Shows in the status bar every hour, but without sound or vibration.
            NotificationChannel(CH_HOURLY, "Hourly update", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "\"₹2,140 left to spend\" once an hour, 8 am to 10 pm"
                setSound(null, null)
                enableVibration(false)
            },
        ))
    }

    fun canPost(ctx: Context) = NotificationManagerCompat.from(ctx).areNotificationsEnabled() &&
        (android.os.Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.POST_NOTIFICATIONS) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED)

    fun askId(txnId: Long) = 10_000 + (txnId % 1_000_000).toInt()
    private fun remindId(personId: Long) = 2_000_000 + (personId % 1_000_000).toInt()

    private fun openApp(ctx: Context, requestCode: Int, fill: Intent.() -> Unit): PendingIntent =
        PendingIntent.getActivity(ctx, requestCode,
            Intent(ctx, MainActivity::class.java).apply { flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP; fill() },
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun action(ctx: Context, action: String, txnId: Long, requestCode: Int): PendingIntent =
        PendingIntent.getBroadcast(ctx, requestCode,
            Intent(ctx, ActionReceiver::class.java).setAction(action).putExtra(EXTRA_TXN, txnId),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    @SuppressLint("MissingPermission")
    private fun post(ctx: Context, id: Int, n: android.app.Notification) {
        if (canPost(ctx)) NotificationManagerCompat.from(ctx).notify(id, n)
    }

    /** "You spent ₹300 at Geetham, right?"  [Yes] [No] [Edit] */
    fun ask(ctx: Context, t: Txn, question: String) {
        val id = askId(t.id)
        val n = NotificationCompat.Builder(ctx, CH_ASK)
            .setSmallIcon(R.drawable.ic_notify)
            .setColor(0xFFE3242B.toInt())
            .setContentTitle(question)
            .setContentText("Tap Yes to add it to today's spending.")
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setWhen(t.occurredAt.toEpochMilli())
            .setContentIntent(openApp(ctx, id) { putExtra(EXTRA_TXN, t.id) })
            .addAction(0, "Yes", action(ctx, ActionReceiver.YES, t.id, id * 4))
            .addAction(0, "No", action(ctx, ActionReceiver.NO, t.id, id * 4 + 1))
            .addAction(0, "Edit", openApp(ctx, id * 4 + 2) { putExtra(EXTRA_TXN, t.id) })
            .setAutoCancel(false)
            .build()
        post(ctx, id, n)
    }

    /** After "Yes": "Added ₹300 at Geetham." plus where the month stands. Replaces the question. */
    fun afterConfirm(ctx: Context, t: Txn, notes: List<Note>) {
        val id = askId(t.id)
        val body = notes.joinToString("\n") { it.text }
        val n = NotificationCompat.Builder(ctx, CH_GUIDE)
            .setSmallIcon(R.drawable.ic_notify)
            .setColor(0xFFE3242B.toInt())
            .setContentTitle("Added ${Money.format(t.amount)}${t.counterparty?.let { " · $it" } ?: ""}")
            .setContentText(notes.firstOrNull()?.text ?: "Saved.")
            .setStyle(NotificationCompat.BigTextStyle().bigText(body.ifEmpty { "Saved." }))
            .setContentIntent(openApp(ctx, id) { putExtra(EXTRA_TAB, "home") })
            .setAutoCancel(true)
            .setTimeoutAfter(10 * 60 * 1000L)
            .build()
        post(ctx, id, n)
    }

    fun reminder(ctx: Context, r: Reminder) {
        val id = remindId(r.person.id)
        val n = NotificationCompat.Builder(ctx, CH_REMIND)
            .setSmallIcon(R.drawable.ic_notify)
            .setColor(0xFFE3242B.toInt())
            .setContentTitle(r.text())
            .setContentText(if (r.iOwe) "Tap to pay them back or mark it settled." else "Tap to send them a friendly reminder.")
            .setContentIntent(openApp(ctx, id) { putExtra(EXTRA_TAB, "friends"); putExtra(EXTRA_PERSON, r.person.id) })
            .setAutoCancel(true)
            .build()
        post(ctx, id, n)
    }

    /** "₹2,140 left to spend" · "₹95 a day for 13 days · you owe Rahul ₹200". Replaces the last one. */
    fun hourly(ctx: Context, title: String, body: String) {
        val n = NotificationCompat.Builder(ctx, CH_HOURLY)
            .setSmallIcon(R.drawable.ic_notify)
            .setColor(0xFFE3242B.toInt())
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setSilent(true)
            .setContentIntent(openApp(ctx, HOURLY_ID) { putExtra(EXTRA_TAB, "home") })
            .setAutoCancel(true)
            .setTimeoutAfter(60 * 60 * 1000L)
            .build()
        post(ctx, HOURLY_ID, n)
    }

    fun cancel(ctx: Context, id: Int) = NotificationManagerCompat.from(ctx).cancel(id)
}
