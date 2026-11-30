package app.sentinel.core.guide

import app.sentinel.core.budget.Pace
import app.sentinel.core.budget.SafeToSpend
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Money
import app.sentinel.core.money.Paise
import app.sentinel.core.money.sum
import java.time.Duration
import java.time.Instant

enum class Level { GOOD, INFO, WARN, BAD }
data class Note(val level: Level, val text: String)

enum class Verdict { OK, TIGHT, OVER }

data class PayCheck(
    val amount: Paise,
    val limit: Paise,
    val spent: Paise,
    val youOwe: Paise,
    val owedTo: List<Pair<Person, Paise>>,
    val leftNow: Paise,
    val leftAfter: Paise,
    val daysRemaining: Int,
    val perDayAfter: Paise,
    val safeToday: Paise,
    val verdict: Verdict,
    val payee: Person?,
    val notes: List<Note>,
)

data class Reminder(val person: Person, val amount: Paise, val iOwe: Boolean) {
    fun text(fmt: (Paise) -> String = Money::format) =
        if (iOwe) "You still owe ${person.name} ${fmt(amount)}." else "${person.name} still owes you ${fmt(amount)}."
}

/**
 * The "money guide": short, plain-language advice at the moments that matter.
 * Every figure comes from [SafeToSpend] and the ledger; the messages are fixed templates.
 * Port of the server's tested guide.py.
 */
object Guide {
    private fun m(p: Paise) = Money.format(p)

    fun peopleIOwe(balances: Map<Long, Paise>, people: Map<Long, Person>): List<Pair<Person, Paise>> =
        balances.filterValues { it.isNegative }
            .mapNotNull { (id, b) -> people[id]?.let { it to -b } }
            .sortedByDescending { it.second.value }

    private fun oweText(owed: List<Pair<Person, Paise>>): String =
        if (owed.size == 1) "${owed[0].first.name} ${m(owed[0].second)}"
        else {
            val names = owed.take(2).joinToString(", ") { it.first.name } + if (owed.size > 2) " and others" else ""
            "${m(owed.map { it.second }.sum())} in total ($names)"
        }

    /**
     * Before paying: what happens to my month if I pay [amount] now?
     * "Left after" is the smaller of the limit view and the cash view, so it is never optimistic.
     */
    fun payCheck(
        sts: SafeToSpend, amount: Paise, balances: Map<Long, Paise>, people: Map<Long, Person>,
        payeeUpi: String? = null, payeeId: Long? = null,
    ): PayCheck {
        val owed = peopleIOwe(balances, people)
        val youOwe = owed.map { it.second }.sum()
        val leftNow = sts.leftNow
        val leftAfter = leftNow - amount
        val days = sts.daysRemaining
        val perDay = if (days > 0) maxOf(leftAfter, Paise.ZERO).per(days).roundToRupee() else Paise.ZERO
        val verdict = when {
            amount <= sts.safeToday -> Verdict.OK
            !leftAfter.isNegative -> Verdict.TIGHT
            else -> Verdict.OVER
        }
        val payee = payeeId?.let { people[it] }
            ?: payeeUpi?.trim()?.lowercase()?.let { upi -> people.values.firstOrNull { it.upiId?.lowercase() == upi } }

        val notes = mutableListOf<Note>()
        val payeeOwed = payee?.let { p -> owed.firstOrNull { it.first.id == p.id }?.second }
        if (payeeOwed != null) {
            notes += Note(Level.INFO, "You owe ${payee.name} ${m(payeeOwed)}. If this pays them back, mark it as " +
                "\"paying back\" so it doesn't count as spending.")
        }
        notes += when (verdict) {
            Verdict.OK -> Note(Level.GOOD, "Fine. That's within today's safe amount of ${m(sts.safeToday)}.")
            Verdict.TIGHT -> Note(Level.WARN, "That's more than today's safe amount (${m(sts.safeToday)}). " +
                "You'll have ${m(perDay)} a day for the remaining $days days.")
            Verdict.OVER -> Note(Level.BAD, "This takes you ${m(-leftAfter)} past what you can spend this month.")
        }
        if (owed.isNotEmpty() && payeeOwed == null) {
            notes += Note(Level.INFO, "Remember, you still owe ${oweText(owed)}. That's already set aside.")
        }
        return PayCheck(amount, sts.limit, sts.spent, youOwe, owed, leftNow, leftAfter, days, perDay,
            sts.safeToday, verdict, payee, notes)
    }

    /** One to three short lines on where the month stands, e.g. after a spend is added. */
    fun nudges(sts: SafeToSpend, balances: Map<Long, Paise>, people: Map<Long, Person>, justSpent: Boolean = false): List<Note> {
        val out = mutableListOf<Note>()
        val left = sts.limitLeft
        if (left.isNegative) {
            out += Note(Level.BAD, "You're ${m(-left)} over your ${m(sts.limit)} limit for this month.")
        } else {
            val tail = if (sts.daysRemaining > 0) " for ${sts.daysRemaining} days (${m(sts.safeToday)} a day)." else "."
            out += Note(if (sts.pace == Pace.ON_TRACK) Level.GOOD else Level.WARN, "${m(left)} left of ${m(sts.limit)}$tail")
        }
        if (sts.pace == Pace.AHEAD_OF_PACE) {
            out += Note(Level.WARN, "You're spending faster than your plan for this point in the month.")
        }
        val owed = peopleIOwe(balances, people)
        if (owed.isNotEmpty()) {
            val lead = if (justSpent) "And you already owe" else "You still owe"
            out += Note(if (sts.pace != Pace.ON_TRACK) Level.WARN else Level.INFO, "$lead ${oweText(owed)}.")
        }
        return out
    }

    /**
     * The hourly update and the home-screen widget: a title like "₹2,140 left to spend" and one line
     * with the daily amount, money owed and payments still waiting for a Yes / No.
     */
    fun hourly(sts: SafeToSpend, balances: Map<Long, Paise>, people: Map<Long, Person>, waiting: Int = 0): Pair<String, String> {
        val left = sts.leftNow
        val title = if (left.isNegative) "${m(-left)} over your limit" else "${m(left)} left to spend"
        val parts = mutableListOf<String>()
        if (!left.isNegative && sts.daysRemaining > 0) {
            // Whole rupees, rounded down, so the daily figure is never more than you really have.
            parts += "${m(Paise(sts.safeToday.value / 100 * 100))} a day for ${sts.daysRemaining} ${if (sts.daysRemaining == 1) "day" else "days"}"
        }
        if (sts.pace == Pace.AHEAD_OF_PACE) parts += "spending faster than plan"
        val owed = peopleIOwe(balances, people)
        if (owed.isNotEmpty()) parts += "you owe ${oweText(owed)}"
        if (waiting > 0) parts += if (waiting == 1) "1 payment to check" else "$waiting payments to check"
        val body = parts.joinToString(" · ").replaceFirstChar { it.uppercase() }.ifEmpty { "Month limit ${m(sts.limit)}" }
        return title to body
    }

    /** Open balances. `due` are the ones whose reminder interval has passed. Debts I owe come first. */
    fun reminders(balances: Map<Long, Paise>, people: List<Person>, now: Instant): Pair<List<Reminder>, List<Reminder>> {
        val open = people.mapNotNull { p ->
            val b = balances[p.id] ?: return@mapNotNull null
            if (b.isZero) null else Reminder(p, b.abs(), iOwe = b.isNegative)
        }.sortedWith(compareBy({ !it.iOwe }, { -it.amount.value }))
        val due = open.filter { r ->
            val every = r.person.remindEveryDays
            every > 0 && (r.person.lastRemindedAt == null ||
                Duration.between(r.person.lastRemindedAt, now) >= Duration.ofDays(every.toLong()))
        }
        return due to open
    }

    /** The notification text, e.g. "You spent ₹300 at Geetham, right?". */
    fun question(t: Txn): String {
        val who = t.counterparty ?: "someone"
        return if (t.isDebit) "You spent ${m(t.amount)} ${if (t.nature == Nature.EXPENSE) "at" else "to"} $who, right?"
        else "You received ${m(t.amount)} from $who, right?"
    }

    private fun Paise.roundToRupee(): Paise = Paise(((value + 50) / 100) * 100)
}
