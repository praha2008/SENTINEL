package app.sentinel.core

import app.sentinel.core.backup.Backup
import app.sentinel.core.budget.BudgetEngine
import app.sentinel.core.budget.Pace
import app.sentinel.core.budget.Period
import app.sentinel.core.budget.Periods
import app.sentinel.core.capture.Capture
import app.sentinel.core.capture.CaptureResult
import app.sentinel.core.capture.Categorizer
import app.sentinel.core.capture.LearnedRule
import app.sentinel.core.capture.PayeeKey
import app.sentinel.core.capture.PayeeNames
import app.sentinel.core.guide.Guide
import app.sentinel.core.guide.Verdict
import app.sentinel.core.ledger.Ledger
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.sms.SmsParser
import app.sentinel.core.upi.Upi
import app.sentinel.core.upi.UpiTarget
import java.time.Instant
import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertIs
import kotlin.test.assertNull
import kotlin.test.assertTrue

class CoreLogicTest {
    private fun r(n: Long) = Paise.rupees(n)
    private val now = Instant.parse("2026-11-20T06:30:00Z")
    private val rahul = Person(1, "Rahul", upiId = "rahul@okaxis")
    private val asha = Person(2, "Asha")
    private val people = mapOf(1L to rahul, 2L to asha)

    private fun spend(n: Long, edit: Txn.() -> Txn = { this }) =
        Txn(amount = r(n), nature = Nature.EXPENSE, occurredAt = now, counterparty = "Shop").edit()

    // ------------------------------------------------------------------ ledger
    @Test fun `only my share of a split bill is my spending, and friends owe the rest`() {
        val bill = spend(600) { copy(myShare = r(300), splits = listOf(Split(1, r(300))), purpose = Purpose.FRIENDS) }
        assertEquals(r(300), Ledger.netSpending(listOf(bill)))
        assertEquals(mapOf(1L to r(300)), Ledger.personBalances(listOf(bill)))
        assertEquals(-r(600), Ledger.cashEffect(bill))
    }

    @Test fun `a bill a friend paid for me is my spending but not my cash, and I owe them`() {
        val t = spend(200) { copy(paidByPersonId = 1) }
        assertEquals(r(200), Ledger.netSpending(listOf(t)))
        assertEquals(Paise.ZERO, Ledger.cashEffect(t))
        assertEquals(mapOf(1L to -r(200)), Ledger.personBalances(listOf(t)))
    }

    @Test fun `paybacks, loans and borrowing are never spending or income`() {
        val txns = listOf(
            Txn(amount = r(500), nature = Nature.LOAN_GIVEN, occurredAt = now, personId = 2),
            Txn(amount = r(200), nature = Nature.REIMBURSEMENT, occurredAt = now, personId = 2),
            Txn(amount = r(1000), nature = Nature.BORROWED, occurredAt = now, personId = 1),
            Txn(amount = r(400), nature = Nature.REPAYMENT, occurredAt = now, personId = 1),
            Txn(amount = r(3000), nature = Nature.INCOME, occurredAt = now),
        )
        assertEquals(Paise.ZERO, Ledger.netSpending(txns))
        assertEquals(r(3000), Ledger.income(txns))
        assertEquals(mapOf(2L to r(300), 1L to -r(600)), Ledger.personBalances(txns))
        assertEquals(r(300) to r(600), Ledger.outstanding(txns))
    }

    @Test fun `refunds reduce spending`() {
        val txns = listOf(spend(799) { copy(category = Category.SHOPPING) },
            Txn(amount = r(799), nature = Nature.REFUND, occurredAt = now, category = Category.SHOPPING))
        assertEquals(Paise.ZERO, Ledger.netSpending(txns))
        assertTrue(Ledger.byCategory(txns).isEmpty())
    }

    // ------------------------------------------------------------------ budget
    @Test fun `budget periods follow the cycle start day and real month lengths`() {
        assertEquals(Period(LocalDate.of(2026, 11, 1), LocalDate.of(2026, 11, 30)), Periods.monthly(LocalDate.of(2026, 11, 20)))
        assertEquals(Period(LocalDate.of(2026, 10, 25), LocalDate.of(2026, 11, 24)), Periods.monthly(LocalDate.of(2026, 11, 20), 25))
        assertEquals(Period(LocalDate.of(2026, 2, 5), LocalDate.of(2026, 3, 4)), Periods.monthly(LocalDate.of(2026, 3, 4), 5))
        assertEquals(Period(LocalDate.of(2027, 1, 28), LocalDate.of(2027, 2, 27)), Periods.monthly(LocalDate.of(2027, 2, 1), 28))
        assertFailsWith<IllegalArgumentException> { Periods.monthly(LocalDate.of(2026, 1, 1), 31) }
        assertEquals(1, Periods.daysRemaining(LocalDate.of(2026, 11, 30), LocalDate.of(2026, 11, 30)))
        assertEquals(0, Periods.daysRemaining(LocalDate.of(2026, 12, 1), LocalDate.of(2026, 11, 30)))
    }

    private val nov = Periods.monthly(LocalDate.of(2026, 11, 20))

    @Test fun `safe to spend uses the smaller of limit and cash, and sets aside what I owe`() {
        val s = BudgetEngine.compute(LocalDate.of(2026, 11, 20), nov, r(3000), r(1900), cashInHand = r(1100), reserve = r(100), owedToPeople = r(200))
        assertEquals(r(1100), s.limitLeft)
        assertEquals(r(800), s.cashFree)          // 1100 - 100 reserve - 200 owed
        assertEquals(r(800), s.leftNow)
        assertEquals(11, s.daysRemaining)
        assertEquals(Paise(7273), s.safeToday)     // 800 / 11 days
        assertEquals(Pace.ON_TRACK, s.pace)       // ₹2,000 expected by day 20, ₹1,900 spent
    }

    @Test fun `pace and over limit`() {
        val onTrack = BudgetEngine.compute(LocalDate.of(2026, 11, 15), nov, r(3000), r(1500), null, Paise.ZERO, Paise.ZERO)
        assertEquals(Pace.ON_TRACK, onTrack.pace)
        val fast = BudgetEngine.compute(LocalDate.of(2026, 11, 10), nov, r(3000), r(1500), null, Paise.ZERO, Paise.ZERO)
        assertEquals(Pace.AHEAD_OF_PACE, fast.pace)
        val over = BudgetEngine.compute(LocalDate.of(2026, 11, 10), nov, r(3000), r(3100), null, Paise.ZERO, Paise.ZERO)
        assertEquals(Pace.OVER_LIMIT, over.pace)
        assertEquals(Paise.ZERO, over.safeToday)
        val zero = BudgetEngine.compute(LocalDate.of(2026, 11, 10), nov, Paise.ZERO, Paise.ZERO, null, Paise.ZERO, Paise.ZERO)
        assertEquals(Paise.ZERO, zero.safeToday)
    }

    // ------------------------------------------------------------------ guide
    @Test fun `pay check matches the 3000 limit example`() {
        // ₹3,000 limit; Rahul paid ₹200 for my food (so I owe him ₹200); now paying ₹200 -> ₹2,600 left.
        val txns = listOf(spend(200) { copy(paidByPersonId = 1) })
        val bal = Ledger.personBalances(txns)
        val sts = BudgetEngine.compute(LocalDate.of(2026, 11, 20), nov, r(3000), Ledger.netSpending(txns), null, Paise.ZERO, r(200))
        val c = Guide.payCheck(sts, r(200), bal, people)
        assertEquals(r(2800), c.leftNow)
        assertEquals(r(2600), c.leftAfter)
        assertEquals(r(200), c.youOwe)
        assertEquals(Verdict.OK, c.verdict)
        assertTrue(c.notes.any { "you still owe Rahul ₹200" in it.text }, c.notes.toString())
    }

    @Test fun `pay check recognises paying back a friend and warns when over`() {
        val txns = listOf(spend(200) { copy(paidByPersonId = 1) })
        val bal = Ledger.personBalances(txns)
        val sts = BudgetEngine.compute(LocalDate.of(2026, 11, 20), nov, r(3000), r(200), cashInHand = r(1000), reserve = Paise.ZERO, owedToPeople = r(200))
        val back = Guide.payCheck(sts, r(200), bal, people, payeeUpi = "RAHUL@okaxis")
        assertEquals("Rahul", back.payee?.name)
        assertTrue("paying back" in back.notes.first().text)
        val over = Guide.payCheck(sts, r(900), bal, people)
        assertEquals(Verdict.OVER, over.verdict)
        assertEquals(-r(100), over.leftAfter) // cash 1000 - 200 owed = 800 free
    }

    @Test fun `nudges mention debts`() {
        val txns = listOf(spend(200) { copy(paidByPersonId = 1) })
        val sts = BudgetEngine.compute(LocalDate.of(2026, 11, 15), nov, r(3000), r(200), null, Paise.ZERO, r(200))
        val notes = Guide.nudges(sts, Ledger.personBalances(txns), people, justSpent = true).map { it.text }
        assertTrue(notes.first().startsWith("₹2,800 left of ₹3,000"), notes.toString())
        assertTrue("And you already owe Rahul ₹200." in notes, notes.toString())
    }

    @Test fun `reminders respect each friend's interval`() {
        val txns = listOf(spend(200) { copy(paidByPersonId = 1) },
            Txn(amount = r(150), nature = Nature.LOAN_GIVEN, occurredAt = now, personId = 2))
        val ppl = listOf(rahul.copy(remindEveryDays = 3, lastRemindedAt = now.minusSeconds(2 * 86400)), asha.copy(remindEveryDays = 0))
        val (due, open) = Guide.reminders(Ledger.personBalances(txns), ppl, now)
        assertEquals(listOf("You still owe Rahul ₹200.", "Asha still owes you ₹150."), open.map { it.text() })
        assertTrue(due.isEmpty())
        val (later, _) = Guide.reminders(Ledger.personBalances(txns), ppl, now.plusSeconds(86400))
        assertEquals(listOf("Rahul"), later.map { it.person.name })
    }

    // ------------------------------------------------------------------ capture
    private val sms = "A/c *1234 debited Rs. 300.00 on 20-11-26 to HOTEL GEETHAM. UPI:619600000194. Not you? - Indian Bank"
    private fun parse(text: String) = SmsParser.parse(text, "AD-INDBNK", now)

    @Test fun `captured payment becomes an unconfirmed spend with a question`() {
        val res = Capture.process(parse(sms), emptyList(), PayeeNames(emptyMap()), emptyList(), emptyList(), Source.SMS)
        assertIs<CaptureResult.New>(res)
        assertEquals(r(300), res.txn.amount)
        assertEquals(Category.RESTAURANTS, res.txn.category)
        assertEquals(false, res.txn.confirmed)
        assertEquals("You spent ₹300 at Hotel Geetham, right?", res.question)
    }

    @Test fun `renamed payee is used, and the same payment twice is a duplicate`() {
        val names = PayeeNames(mapOf(PayeeKey(PayeeKey.Type.NAME, "hotel geetham") to "Geetham"))
        val first = Capture.process(parse(sms), emptyList(), names, emptyList(), emptyList(), Source.SMS)
        assertIs<CaptureResult.New>(first)
        assertEquals("Geetham", first.txn.counterparty)
        assertEquals("You spent ₹300 at Geetham, right?", first.question)
        // GPay notification for the same payment, no reference number.
        val gpay = SmsParser.parse("You paid ₹300.00 to HOTEL GEETHAM", null, now.plusSeconds(60))
        assertIs<CaptureResult.Duplicate>(Capture.process(gpay, listOf(first.txn), names, emptyList(), emptyList(), Source.NOTIFICATION))
        // Same SMS again.
        assertIs<CaptureResult.Duplicate>(Capture.process(parse(sms), listOf(first.txn), names, emptyList(), emptyList(), Source.SMS))
    }

    @Test fun `learned category and saved friend win`() {
        val rules = listOf(LearnedRule(PayeeKey(PayeeKey.Type.NAME, "hotel geetham"), Category.FOOD))
        val res = Capture.process(parse(sms), emptyList(), PayeeNames(emptyMap()), rules, emptyList(), Source.SMS)
        assertEquals(Category.FOOD, (res as CaptureResult.New).txn.category)
        val fromRahul = SmsParser.parse("Rs.500.00 credited to your A/c XX1234 on 20-11-26 from VPA rahul@okaxis (UPI Ref 433500000001)", null, now)
        val got = Capture.process(fromRahul, emptyList(), PayeeNames(emptyMap()), emptyList(), listOf(rahul), Source.SMS,
            balances = mapOf(1L to r(500)))
        assertIs<CaptureResult.New>(got)
        assertEquals(Nature.REIMBURSEMENT, got.txn.nature) // Rahul owed me: he's paying me back, not income
        assertEquals(1L, got.txn.personId)
        val gift = Capture.process(fromRahul, emptyList(), PayeeNames(emptyMap()), emptyList(), listOf(rahul), Source.SMS)
        assertEquals(Nature.RECEIVED, (gift as CaptureResult.New).txn.nature) // he owed nothing: money received
    }

    @Test fun `give 30 and get 20 back leaves 2990 of 3000`() {
        val txns = listOf(spend(30), Txn(amount = r(20), nature = Nature.RECEIVED, occurredAt = now, counterparty = "Rahul"),
            Txn(amount = r(3000), nature = Nature.INCOME, occurredAt = now, counterparty = "Appa"))
        val sts = BudgetEngine.compute(LocalDate.of(2026, 11, 20), nov, r(3000), Ledger.netSpending(txns), null, Paise.ZERO, Paise.ZERO)
        assertEquals(r(2990), sts.leftNow) // the allowance itself doesn't add to the limit
        val t = Ledger.totals(txns)
        assertEquals(r(20), t.received)
        assertEquals(r(3000), t.income)
    }

    @Test fun `big credits are allowance, small ones are money received`() {
        fun credit(rs: String) = SmsParser.parse("Your A/c *1234 is credited with Rs.$rs on 20-11-26 by R K SURESH. RRN 977500000611 - Indian Bank", "AD-INDBNK", now)
        fun nature(rs: String) = (Capture.process(credit(rs), emptyList(), PayeeNames(emptyMap()), emptyList(), emptyList(), Source.SMS,
            allowanceAtLeast = r(1500)) as CaptureResult.New).txn.nature
        assertEquals(Nature.INCOME, nature("3000.00"))
        assertEquals(Nature.RECEIVED, nature("20.00"))
    }

    @Test fun `otp and promo are ignored`() {
        assertIs<CaptureResult.Ignored>(Capture.process(parse("482913 is your OTP for Rs.95.00. Do not share."), emptyList(),
            PayeeNames(emptyMap()), emptyList(), emptyList(), Source.SMS))
    }

    @Test fun `keywords match word starts only`() {
        assertEquals(Category.ENTERTAINMENT, Categorizer.classify(false, "Steam Games", null, null, emptyList(), emptyList()).category)
        assertTrue(Categorizer.classify(false, "Coca Cola Depot", null, null, emptyList(), emptyList()).category != Category.TRANSPORT)
    }

    // ------------------------------------------------------------------ upi
    @Test fun `upi qr parse and pay link`() {
        val t = Upi.parse("upi://pay?pa=Geetham.Rest@okicici&pn=Hotel%20Geetham&mc=5812&am=120.50&cu=INR")!!
        assertEquals("geetham.rest@okicici", t.vpa)
        assertEquals("Hotel Geetham", t.name)
        assertEquals(Paise.parse("120.50"), t.amount)
        assertTrue(t.isMerchant)
        assertEquals("upi://pay?pa=geetham.rest%40okicici&pn=Hotel%20Geetham&mc=5812&am=200.00&cu=INR&tn=Lunch",
            Upi.payUri(t, r(200), "Lunch"))
        assertEquals("rahul@okaxis", Upi.parse("rahul@okaxis")!!.vpa)
        assertNull(Upi.parse("https://example.com"))
        assertNull(Upi.parse("upi://pay?pn=NoAddress"))
    }

    // ------------------------------------------------------------------ backup
    @Test fun `backup round trip`() {
        val snap = app.sentinel.core.backup.Snapshot(
            profile = Profile(name = "VP", monthlyLimit = r(3000), cycleStartDay = 5, startingBalance = r(1200), startingBalanceAt = now),
            people = listOf(rahul, asha),
            txns = listOf(spend(600) { copy(id = 7, myShare = r(300), splits = listOf(Split(1, r(300)))) }),
            payeeNames = mapOf(PayeeKey(PayeeKey.Type.UPI, "geetham.rest@okicici") to "Geetham"),
            rules = listOf(LearnedRule(PayeeKey(PayeeKey.Type.NAME, "annai stores"), Category.GROCERIES)),
        )
        val back = Backup.read(Backup.write(snap, now))
        assertEquals(snap, back)
        assertFailsWith<Backup.InvalidBackup> { Backup.read("{\"hello\": 1}") }
        assertFailsWith<Backup.InvalidBackup> { Backup.read(Backup.write(snap).replace("\"version\": 1", "\"version\": 99")) }
    }

    @Test fun `hourly update and widget text`() {
        val nov = Periods.monthly(LocalDate.of(2026, 11, 18))
        val rahul = Person(1, "Rahul")
        val ok = BudgetEngine.compute(LocalDate.of(2026, 11, 18), nov, r(3000), r(860), null, Paise.ZERO, r(200))
        val (title, body) = Guide.hourly(ok, mapOf(1L to Paise.rupees(-200)), mapOf(1L to rahul), waiting = 2)
        assertEquals("₹2,140 left to spend", title)
        assertEquals("₹164 a day for 13 days · you owe Rahul ₹200 · 2 payments to check", body)

        val over = BudgetEngine.compute(LocalDate.of(2026, 11, 18), nov, r(3000), r(3050), null, Paise.ZERO, Paise.ZERO)
        assertEquals("₹50 over your limit", Guide.hourly(over, emptyMap(), emptyMap()).first)
        // A new month starts from the full limit again.
        val dec = Periods.monthly(LocalDate.of(2026, 12, 1))
        val fresh = BudgetEngine.compute(LocalDate.of(2026, 12, 1), dec, r(3000), Paise.ZERO, null, Paise.ZERO, Paise.ZERO)
        assertEquals("₹3,000 left to spend", Guide.hourly(fresh, emptyMap(), emptyMap()).first)
    }

    @Test fun `paying a mobile number uses its number at upi id`() {
        val t = UpiTarget(Upi.phoneVpa("9876543210"), "Rahul")
        assertEquals("upi://pay?pa=9876543210%40upi&pn=Rahul&am=200.00&cu=INR&tn=SENTINEL", Upi.payUri(t, r(200), "SENTINEL"))
        assertFailsWith<IllegalArgumentException> { Upi.phoneVpa("12345") }
    }
}
