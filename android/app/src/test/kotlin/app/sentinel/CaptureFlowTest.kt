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
import app.sentinel.core.model.Profile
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
        val worker = androidx.work.testing.TestListenableWorkerBuilder<app.sentinel.notify.ReminderWorker>(ctx).build()
        runBlocking { worker.doWork() }
        val titles = posted().map { it.extras.getCharSequence(Notification.EXTRA_TITLE).toString() }
        assertEquals(listOf("You still owe Rahul ₹200.", "Asha still owes you ₹150."), titles.sorted().reversed())
        // Shown once, then not again until each friend's interval passes.
        nm.cancelAll()
        runBlocking { worker.doWork() }
        assertTrue(posted().isEmpty())
    }
}
