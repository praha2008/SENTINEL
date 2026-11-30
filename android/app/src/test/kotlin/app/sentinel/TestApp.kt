package app.sentinel

import androidx.work.Configuration
import androidx.work.testing.SynchronousExecutor
import androidx.work.testing.WorkManagerTestInitHelper
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.data.Repository
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId

/** The real app with a fixed clock (18 Nov 2026, 1 pm in India) and a test WorkManager. */
class TestApp : SentinelApp() {
    override fun onCreate() {
        WorkManagerTestInitHelper.initializeTestWorkManager(this, Configuration.Builder().setExecutor(SynchronousExecutor()).build())
        super.onCreate()
    }

    override fun now(): Instant = NOW

    /** Installed long ago unless a test says otherwise. */
    var installed: Instant = Instant.EPOCH
    override fun installedAt(): Instant = installed

    companion object {
        val IST: ZoneId = ZoneId.of("Asia/Kolkata")
        val NOW: Instant = LocalDateTime.of(2026, 11, 18, 13, 0).atZone(IST).toInstant()
        fun at(day: Int, hour: Int, min: Int = 0): Instant = LocalDateTime.of(2026, 11, day, hour, min).atZone(IST).toInstant()
    }
}

fun r(n: Long) = Paise.rupees(n)

/** A believable month for a student on a ₹3,000 limit (all names made up). */
suspend fun seedSampleMonth(repo: Repository) {
    repo.profiles.save(Profile(name = "Arjun", monthlyLimit = r(3000), cycleStartDay = 1, zone = TestApp.IST))
    repo.profiles.setOnboarded(true)
    val rahul = repo.savePerson(Person(name = "Rahul", upiId = "rahul@okaxis", phone = "9800000001"))
    val asha = repo.savePerson(Person(name = "Asha", upiId = "asha@oksbi"))
    repo.savePerson(Person(name = "Amma", isFamily = true, remindEveryDays = 0))
    fun at(d: Int, h: Int, m: Int = 0) = TestApp.at(d, h, m)
    suspend fun add(t: Txn) = repo.saveTxn(t)
    add(Txn(amount = r(3000), nature = Nature.INCOME, occurredAt = at(1, 9), counterparty = "Appa", category = Category.INCOME, source = Source.SMS))
    add(Txn(amount = r(60), nature = Nature.EXPENSE, occurredAt = at(3, 10), counterparty = "Campus Canteen", category = Category.FOOD, source = Source.SMS))
    add(Txn(amount = r(299), nature = Nature.EXPENSE, occurredAt = at(5, 19), counterparty = "Jio Recharge", category = Category.BILLS, source = Source.NOTIFICATION))
    add(Txn(amount = r(40), nature = Nature.EXPENSE, occurredAt = at(9, 8), counterparty = "Metro Card", category = Category.TRANSPORT))
    add(Txn(amount = r(180), nature = Nature.EXPENSE, occurredAt = at(12, 18), counterparty = "Annai Stores", category = Category.GROCERIES, source = Source.SMS))
    add(Txn(amount = r(300), nature = Nature.EXPENSE, occurredAt = at(15, 21), counterparty = "Geetham", upiId = "geetham.rest@okicici",
        category = Category.RESTAURANTS, purpose = Purpose.FRIENDS, myShare = r(150), splits = listOf(Split(asha, r(150))), source = Source.SCAN_PAY))
    add(Txn(amount = r(200), nature = Nature.EXPENSE, occurredAt = at(16, 20), counterparty = "PVR Cinemas", category = Category.ENTERTAINMENT,
        paidByPersonId = rahul, note = "Movie, Rahul paid"))
    add(Txn(amount = r(45), nature = Nature.EXPENSE, occurredAt = at(18, 9, 30), counterparty = "Chai Point", category = Category.FOOD, source = Source.SMS))
    add(Txn(amount = r(100), nature = Nature.RECEIVED, occurredAt = at(17, 19), counterparty = "Karthik", category = Category.INCOME,
        note = "Bus ticket money", source = Source.SMS))
}
