package app.sentinel

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.os.Looper
import android.os.Process
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationCompat
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.sentinel.capture.CaptureListener
import app.sentinel.capture.InboxScanner
import app.sentinel.core.guide.Guide
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Source
import app.sentinel.notify.ReminderWorker
import app.sentinel.data.CaptureOutcome
import app.sentinel.widget.LeftWidget
import androidx.work.testing.TestListenableWorkerBuilder
import app.sentinel.notify.ActionReceiver
import app.sentinel.notify.Notifier
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

/**
 * End to end on simulated Android: an SMS-app notification arrives -> SENTINEL's listener reads it
 * -> "You spent ₹300 at Hotel Geetham, right?" with Yes / No / Edit -> Yes confirms and shows what's left.
 */
@RunWith(AndroidJUnit4::class)
@Config(application = TestApp::class, sdk = [34])
class CaptureFlowTest {
    private lateinit var app: TestApp
    private lateinit var nm: NotificationManager

    @Before fun setUp() {
        app = ApplicationProvider.getApplicationContext()
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        nm = app.getSystemService(NotificationManager::class.java)
        runBlocking { app.repo.resetAll() }
        app.profiles.save(Profile(name = "Test", monthlyLimit = r(3000), zone = TestApp.IST))
        app.profiles.setOnboarded(true)
    }

    private fun smsNotification(sender: String, text: String, pkg: String = "com.google.android.apps.messaging"): StatusBarNotification {
        val n = NotificationCompat.Builder(app, "x").setSmallIcon(android.R.drawable.sym_def_app_icon)
            .setContentTitle(sender).setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text)).build()
        @Suppress("DEPRECATION")
        return StatusBarNotification(pkg, pkg, 1, null, Process.myUid(), 0, 0, n, Process.myUserHandle(), TestApp.NOW.toEpochMilli())
    }

    private fun waitFor(what: String, check: () -> Boolean) {
        repeat(100) {
            shadowOf(Looper.getMainLooper()).idle()
            if (check()) return
            Thread.sleep(50)
        }
        throw AssertionError("Timed out waiting for $what")
    }

    private fun posted(): List<Notification> = shadowOf(nm).allNotifications

    @Test fun `bank SMS, question with Yes No Edit, Yes confirms and shows what is left`() {
        val listener = Robolectric.buildService(CaptureListener::class.java).create().get()
        listener.onNotificationPosted(smsNotification("JD-INDBNK-S",
            "A/c *1234 debited Rs. 300.00 on 18-11-26 to HOTEL GEETHAM. UPI:619600000194. Not you? - Indian Bank"))

        waitFor("the question") { posted().isNotEmpty() }
        val q = posted().single()
        assertEquals("You spent ₹300 at Hotel Geetham, right?", q.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
        assertEquals(listOf("Yes", "No", "Edit"), q.actions.map { it.title.toString() })
        assertEquals(Notifier.CH_ASK, q.channelId)

        val txn = runBlocking { app.repo.stateNow().txns.single() }
        app.sendBroadcast(Intent(app, ActionReceiver::class.java).setAction(ActionReceiver.YES).putExtra(Notifier.EXTRA_TXN, txn.id))
        waitFor("the confirmation") { runBlocking { app.repo.txn(txn.id)?.confirmed == true } && posted().any { it.channelId == Notifier.CH_GUIDE } }

        val after = posted().single { it.channelId == Notifier.CH_GUIDE }
        assertEquals("Added ₹300 · Hotel Geetham", after.extras.getCharSequence(Notification.EXTRA_TITLE).toString())
        val body = after.extras.getCharSequence(Notification.EXTRA_BIG_TEXT).toString()
        assertTrue(body, body.startsWith("₹2,700 left of ₹3,000"))
    }

    @Test fun `No deletes the payment`() {
        val listener = Robolectric.buildService(CaptureListener::class.java).create().get()
        listener.onNotificationPosted(smsNotification("AD-INDBNK",
            "A/c *1234 debited Rs. 20.00 on 18-11-26 to ANNAI STORES. UPI:619600000194. - Indian Bank"))
        waitFor("the question") { posted().isNotEmpty() }
        val id = runBlocking { app.repo.stateNow().txns.single().id }
        app.sendBroadcast(Intent(app, ActionReceiver::class.java).setAction(ActionReceiver.NO).putExtra(Notifier.EXTRA_TXN, id))
        waitFor("the delete") { runBlocking { app.repo.stateNow().txns.isEmpty() } && posted().isEmpty() }
    }

    @Test fun `chats, OTPs and unknown apps are ignored`() {
        val listener = Robolectric.buildService(CaptureListener::class.java).create().get()
        listener.onNotificationPosted(smsNotification("Rahul", "Paid Rs. 200 to you for the movie"))
        listener.onNotificationPosted(smsNotification("AD-HDFCBK", "123456 is your OTP for a transaction of Rs. 500. Do not share."))
        listener.onNotificationPosted(smsNotification("AD-INDBNK", "debited Rs. 50.00 to X", pkg = "com.whatsapp"))
        Thread.sleep(500)
        shadowOf(Looper.getMainLooper()).idle()
        assertTrue(posted().isEmpty())
        assertTrue(runBlocking { app.repo.stateNow().txns.isEmpty() })
    }

    @Test fun `friend reminders are posted for debts that are due`() {
        runBlocking { seedSampleMonth(app.repo) }
        val ctx: Context = app
        val worker = TestListenableWorkerBuilder<ReminderWorker>(ctx).build()
        runBlocking { worker.doWork() }
        val titles = posted().filter { it.channelId == Notifier.CH_REMIND }.map { it.extras.getCharSequence(Notification.EXTRA_TITLE).toString() }
        assertEquals(listOf("You still owe Rahul ₹200.", "Asha still owes you ₹150."), titles.sorted().reversed())
        // Shown once, then not again until each friend's interval passes.
        nm.cancelAll()
        runBlocking { worker.doWork() }
        assertTrue(posted().isEmpty())
    }

    @Test fun `GPay "paid you" alert asks about money received`() {
        val listener = Robolectric.buildService(CaptureListener::class.java).create().get()
        val n = NotificationCompat.Builder(app, "x").setSmallIcon(android.R.drawable.sym_def_app_icon)
            .setContentTitle("Rahul K paid you ₹20.00").setContentText("Tap to view").build()
        val pkg = "com.google.android.apps.nbu.paisa.user"
        @Suppress("DEPRECATION")
        listener.onNotificationPosted(StatusBarNotification(pkg, pkg, 2, null, Process.myUid(), 0, 0, n, Process.myUserHandle(), TestApp.NOW.toEpochMilli()))
        waitFor("the question") { posted().isNotEmpty() }
        assertEquals("You received ₹20 from Rahul K, right?", posted().single().extras.getCharSequence(Notification.EXTRA_TITLE).toString())
    }

    @Test fun `inbox check finds bank SMS the listener missed, once`() {
        val sms = org.robolectric.Robolectric.setupContentProvider(FakeSmsProvider::class.java, "sms")
        FakeSmsProvider.rows = listOf(
            Triple("JD-INDBNK-S", "A/c *1234 debited Rs. 45.00 on 18-11-26 to CHAI POINT. UPI:619600000321. - Indian Bank", TestApp.NOW.toEpochMilli() - 3_600_000),
            Triple("AD-INDBNK", "Your A/c *1234 is credited with Rs.20.00 on 18-11-26 by RAHUL. RRN 977500000611. - Indian Bank", TestApp.NOW.toEpochMilli() - 1_800_000),
            Triple("Rahul", "Paid you Rs. 20 for chai", TestApp.NOW.toEpochMilli()),
            Triple("AD-HDFCBK", "123456 is your OTP for Rs. 500. Do not share.", TestApp.NOW.toEpochMilli()),
        )
        shadowOf(app).grantPermissions(Manifest.permission.READ_SMS)
        app.profiles.setInboxScan(true)
        val found = runBlocking { InboxScanner.scan(app) }
        assertEquals(listOf("Chai Point", "Rahul"), found.map { it.counterparty })
        assertTrue(found.none { it.confirmed })
        // Opening the app again doesn't ask twice.
        assertTrue(runBlocking { InboxScanner.scan(app) }.isEmpty())
        assertEquals(sms.javaClass, FakeSmsProvider::class.java)
    }

    @Test fun `inbox check reads only 3 days, never before install, and never asks twice`() {
        org.robolectric.Robolectric.setupContentProvider(FakeSmsProvider::class.java, "sms")
        val hour = 3_600_000L
        val now = TestApp.NOW.toEpochMilli()
        FakeSmsProvider.rows = listOf(
            Triple("JD-INDBNK-S", "A/c *1234 debited Rs. 90.00 on 10-11-26 to OLD SHOP. UPI:619600000901. - Indian Bank", now - 8 * 24 * hour),
            Triple("JD-INDBNK-S", "A/c *1234 debited Rs. 60.00 on 16-11-26 to BEFORE INSTALL. UPI:619600000902. - Indian Bank", now - 50 * hour),
            Triple("JD-INDBNK-S", "A/c *1234 debited Rs. 45.00 on 18-11-26 to CHAI POINT. UPI:619600000903. - Indian Bank", now - 2 * hour),
            Triple("JD-INDBNK-S", "A/c *1234 debited Rs. 30.00 on 18-11-26 to JUICE BAR. UPI:619600000904. - Indian Bank", now - hour),
        )
        app.installed = TestApp.NOW.minusSeconds(24 * 3600)   // installed yesterday
        shadowOf(app).grantPermissions(Manifest.permission.READ_SMS)
        app.profiles.setInboxScan(true)

        val found = runBlocking { InboxScanner.scan(app) }
        assertEquals(listOf("Chai Point", "Juice Bar"), found.map { it.counterparty })

        // "Yes" to one, "No" to the other: neither comes back, even after a fresh start of the scan.
        runBlocking { app.repo.confirm(found[0].id); app.repo.deleteTxn(found[1].id) }
        app.profiles.inboxScannedUpTo = 0
        assertTrue(runBlocking { InboxScanner.scan(app) }.isEmpty())
        // Reset all doesn't bring them back either.
        runBlocking { app.repo.resetAll() }
        app.profiles.save(Profile(name = "Test", monthlyLimit = r(3000), zone = TestApp.IST))
        app.profiles.setOnboarded(true); app.profiles.setInboxScan(true)
        assertTrue(runBlocking { InboxScanner.scan(app) }.isEmpty())
    }

    @Test fun `old unanswered inbox finds from 2_1_0 are cleared once`() {
        org.robolectric.Robolectric.setupContentProvider(FakeSmsProvider::class.java, "sms")
        FakeSmsProvider.rows = emptyList()
        // What 2.1.0's month-long look-back left behind: a payment from the 2nd, never answered.
        val old = runBlocking {
            (app.repo.capture("A/c *1234 debited Rs. 500.00 on 02-11-26 to OLD SHOP. UPI:619600000950. - Indian Bank",
                "JD-INDBNK-S", Source.SMS, TestApp.at(2, 10)) as CaptureOutcome.Recorded).txn.id
        }
        app.profiles.trimmedOldInbox = false
        shadowOf(app).grantPermissions(Manifest.permission.READ_SMS)
        app.profiles.setInboxScan(true)
        runBlocking { InboxScanner.scan(app) }
        assertEquals(null, runBlocking { app.repo.txn(old) })
    }

    @Test fun `hourly update in the day, silent at night, and the widget text`() {
        runBlocking { seedSampleMonth(app.repo) }
        val s = runBlocking { app.repo.stateNow() }
        val (title, body) = Guide.hourly(s.sts, s.balances, s.peopleById, s.unconfirmed.size)
        assertTrue(title, title.endsWith("left to spend"))
        assertTrue(body, body.contains("a day for 13 days"))

        val work = TestListenableWorkerBuilder<ReminderWorker>(app).build()
        runBlocking { work.doWork() }
        val hourly = shadowOf(nm).allNotifications.filter { it.channelId == Notifier.CH_HOURLY }
        assertEquals(title, hourly.single().extras.getCharSequence(Notification.EXTRA_TITLE).toString())
        // Within the hour: no second one.
        nm.cancelAll()
        runBlocking { work.doWork() }
        assertTrue(shadowOf(nm).allNotifications.none { it.channelId == Notifier.CH_HOURLY })
        assertTrue(ReminderWorker.isDaytime(8) && ReminderWorker.isDaytime(21))
        assertTrue(!ReminderWorker.isDaytime(22) && !ReminderWorker.isDaytime(3))

        val v = LeftWidget.views(app, s)
        val root = v.apply(app, android.widget.FrameLayout(app))
        val amount = root.findViewById<android.widget.TextView>(R.id.w_amount).text.toString()
        assertEquals(title.substringBefore(' '), amount)
        assertEquals("Can spend in November", root.findViewById<android.widget.TextView>(R.id.w_label).text.toString())
    }
}

/** Stands in for the phone's SMS inbox. */
class FakeSmsProvider : android.content.ContentProvider() {
    companion object { var rows: List<Triple<String, String, Long>> = emptyList() }
    override fun onCreate() = true
    override fun query(uri: android.net.Uri, projection: Array<out String>?, selection: String?, args: Array<out String>?, sort: String?): android.database.Cursor {
        val since = args?.firstOrNull()?.toLong() ?: 0
        val c = android.database.MatrixCursor(arrayOf("address", "body", "date"))
        rows.filter { it.third >= since }.sortedBy { it.third }.forEach { c.addRow(arrayOf(it.first, it.second, it.third)) }
        return c
    }
    override fun getType(uri: android.net.Uri): String? = null
    override fun insert(uri: android.net.Uri, values: android.content.ContentValues?): android.net.Uri? = null
    override fun delete(uri: android.net.Uri, selection: String?, args: Array<out String>?) = 0
    override fun update(uri: android.net.Uri, values: android.content.ContentValues?, selection: String?, args: Array<out String>?) = 0
}
