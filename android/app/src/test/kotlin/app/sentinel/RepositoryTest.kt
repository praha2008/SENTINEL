package app.sentinel

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.sentinel.core.backup.Backup
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Source
import app.sentinel.data.CaptureOutcome
import app.sentinel.data.ProfileStore
import app.sentinel.data.Repository
import app.sentinel.data.SentinelDb
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config

/** The phone's database + capture path, on a real (in-memory) Room database. */
@RunWith(AndroidJUnit4::class)
@Config(application = TestApp::class, sdk = [34])
class RepositoryTest {
    private lateinit var ctx: Context
    private lateinit var db: SentinelDb
    private lateinit var repo: Repository

    private val sms = "A/c *1234 debited Rs. 300.00 on 18-11-26 to HOTEL GEETHAM. UPI:619600000194. Not you? - Indian Bank"
    private val bank = "JD-INDBNK-S"

    @Before fun setUp() {
        ctx = ApplicationProvider.getApplicationContext()
        db = Room.inMemoryDatabaseBuilder(ctx, SentinelDb::class.java).build()
        val profiles = ProfileStore(ctx).apply { clear(); save(Profile(monthlyLimit = r(3000), zone = TestApp.IST)); setOnboarded(true) }
        repo = Repository(db, profiles) { TestApp.NOW }
    }

    @After fun tearDown() = db.close()

    @Test fun `a bank SMS becomes a question, counts at once, and is never handled twice`() = runBlocking {
        val out = repo.capture(sms, bank, Source.SMS, TestApp.NOW)
        out as CaptureOutcome.Recorded
        assertEquals("You spent ₹300 at Hotel Geetham, right?", out.question)
        assertFalse(out.txn.confirmed)
        assertEquals(r(300), repo.stateNow().sts.spent) // unanswered payments still count, so the budget stays honest
        assertEquals(1, repo.stateNow().unconfirmed.size)

        // Android re-posts the same notification (reboot, app update): ignored.
        assertEquals(CaptureOutcome.Nothing, repo.capture(sms, bank, Source.SMS, TestApp.NOW))
        // GPay's own alert for the same payment: recognised as the same payment.
        assertEquals(CaptureOutcome.Nothing, repo.capture("You paid ₹300.00 to HOTEL GEETHAM", null, Source.NOTIFICATION, TestApp.NOW.plusSeconds(40)))
        assertEquals(1, repo.stateNow().txns.size)

        repo.confirm(out.txn.id)
        assertTrue(repo.stateNow().unconfirmed.isEmpty())
    }

    @Test fun `renaming a payee once is used for later payments and earlier records`() = runBlocking {
        val first = (repo.capture(sms, bank, Source.SMS, TestApp.NOW) as CaptureOutcome.Recorded).txn
        repo.saveTxn(first.copy(counterparty = "Geetham"), original = first, rememberName = true)

        val next = sms.replace("300.00", "120.00").replace("619600000194", "619600000999")
        val out = repo.capture(next, bank, Source.SMS, TestApp.NOW.plusSeconds(7200)) as CaptureOutcome.Recorded
        assertEquals("Geetham", out.txn.counterparty)
        assertEquals("You spent ₹120 at Geetham, right?", out.question)
        assertEquals(listOf("Geetham", "Geetham"), repo.stateNow().txns.map { it.counterparty })
    }

    @Test fun `answering No removes the record`() = runBlocking {
        val t = (repo.capture(sms, bank, Source.SMS, TestApp.NOW) as CaptureOutcome.Recorded).txn
        repo.deleteTxn(t.id)
        assertTrue(repo.stateNow().txns.isEmpty())
    }

    @Test fun `friends, splits and settling up`() = runBlocking {
        seedSampleMonth(repo)
        val s = repo.stateNow()
        val rahul = s.people.first { it.name == "Rahul" }
        val asha = s.people.first { it.name == "Asha" }
        assertEquals(-r(200), s.balances[rahul.id]) // Rahul paid ₹200 for my movie
        assertEquals(r(150), s.balances[asha.id])   // Asha's half of dinner
        assertEquals(r(200), s.sts.owedToPeople)
        // My spending: 60 + 299 + 40 + 180 + 150 (my half) + 200 (movie) + 45
        assertEquals(r(874), s.sts.spent) // 60+299+40+180+150 (my half)+200 (movie)+45, minus ₹100 received

        repo.settleUp(rahul, r(200), theyPaidMe = false)
        assertEquals(null, repo.stateNow().balances[rahul.id])
        assertEquals(r(874), repo.stateNow().sts.spent) // paying back is not spending
        assertFalse(repo.canDeletePerson(rahul.id))      // records mention Rahul
        val newId = repo.savePerson(Person(name = "Karthik"))
        assertTrue(repo.deletePerson(newId))
    }

    @Test fun `backup restores exactly, and reset deletes everything`() = runBlocking {
        seedSampleMonth(repo)
        val before = repo.stateNow()
        val json = Backup.write(repo.snapshot())

        repo.resetAll()
        assertTrue(repo.stateNow().txns.isEmpty())
        assertTrue(repo.peopleNow().isEmpty())
        assertFalse(repo.profiles.onboarded.value)

        repo.restore(Backup.read(json))
        val after = repo.stateNow()
        assertEquals(before.txns, after.txns)
        assertEquals(before.people, after.people)
        assertEquals(before.sts, after.sts)
        assertTrue(repo.profiles.onboarded.value)
    }

    @Test fun `money received adds back to the month, a friend who owed me is paying back`() = runBlocking {
        val asha = repo.savePerson(Person(name = "Asha K", upiId = "asha@oksbi"))
        repo.capture(sms.replace("300.00", "30.00"), bank, Source.SMS, TestApp.NOW)
        val credit = "Your A/c *1234 is credited with Rs.20.00 on 18-11-26 by RAHUL. RRN 977500000611. - Indian Bank"
        val got = repo.capture(credit, bank, Source.SMS, TestApp.NOW) as CaptureOutcome.Recorded
        assertEquals(Nature.RECEIVED, got.txn.nature)
        assertEquals("You received ₹20 from Rahul, right?", got.question)
        assertEquals(r(2990), repo.stateNow().sts.leftNow) // give ₹30, get ₹20: ₹2,990 of ₹3,000 left

        // Allowance-sized credits don't add to the limit (the limit already plans for them).
        val allowance = credit.replace("20.00", "3000.00").replace("RAHUL", "APPA").replace("977500000611", "977500000699")
        assertEquals(Nature.INCOME, (repo.capture(allowance, bank, Source.SMS, TestApp.NOW) as CaptureOutcome.Recorded).txn.nature)
        assertEquals(r(2990), repo.stateNow().sts.leftNow)

        // Asha owes me ₹150, so ₹150 from her is her paying me back.
        repo.saveTxn(app.sentinel.core.model.Txn(amount = r(150), nature = Nature.LOAN_GIVEN, occurredAt = TestApp.NOW, personId = asha))
        val fromAsha = credit.replace("20.00", "150.00").replace("RAHUL", "ASHA K").replace("977500000611", "977500000612")
        val back = repo.capture(fromAsha, bank, Source.SMS, TestApp.NOW) as CaptureOutcome.Recorded
        assertEquals(Nature.REIMBURSEMENT, back.txn.nature)
        assertEquals(asha, back.txn.personId)
    }
}
