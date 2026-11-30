package app.sentinel.core.ledger

import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.money.sum
import java.time.Instant

/**
 * The accounting rules. Every screen, warning and notification gets its numbers from here,
 * so there is exactly one definition of "spent", "income" and "who owes whom".
 *
 * * Spending = my share of expenses, minus refunds.
 * * Income = INCOME rows only. Paybacks, borrowed money, refunds and transfers are not income.
 * * Cash moves for every row except an expense a friend paid for me (nothing left my account).
 * * Person balance (positive = they owe me) comes from loans, split shares, paybacks,
 *   borrowings and bills they paid for me.
 */
object Ledger {
    fun spendOf(t: Txn): Paise = when (t.nature) {
        Nature.EXPENSE -> t.mySpend
        Nature.REFUND, Nature.RECEIVED -> -t.amount
        else -> Paise.ZERO
    }

    fun netSpending(txns: Iterable<Txn>): Paise = txns.map(::spendOf).sum()

    fun income(txns: Iterable<Txn>): Paise = txns.filter { it.nature == Nature.INCOME }.map { it.amount }.sum()

    fun cashEffect(t: Txn): Paise = when {
        t.paidByPersonId != null -> Paise.ZERO
        t.isDebit -> -t.amount
        else -> t.amount
    }

    /** Money now in hand: the starting balance plus every cash movement since then. */
    fun cashBalance(starting: Paise, since: Instant, txns: Iterable<Txn>): Paise =
        starting + txns.filter { !it.occurredAt.isBefore(since) }.map(::cashEffect).sum()

    /** Per-person balance. Positive: they owe me. Negative: I owe them. */
    fun personBalances(txns: Iterable<Txn>): Map<Long, Paise> {
        val bal = HashMap<Long, Long>()
        fun add(pid: Long, delta: Paise) { bal[pid] = (bal[pid] ?: 0L) + delta.value }
        for (t in txns) {
            when (t.nature) {
                Nature.LOAN_GIVEN, Nature.REPAYMENT -> t.personId?.let { add(it, t.amount) }
                Nature.REIMBURSEMENT, Nature.BORROWED -> t.personId?.let { add(it, -t.amount) }
                Nature.EXPENSE -> {
                    if (t.paidByPersonId != null) {
                        add(t.paidByPersonId, -t.mySpend)          // they covered my part
                    } else {
                        t.splits.forEach { add(it.personId, it.share) } // I covered their part
                    }
                }
                else -> Unit
            }
        }
        return bal.filterValues { it != 0L }.mapValues { Paise(it.value) }
    }

    /** (total others owe me, total I owe others). */
    fun outstanding(txns: Iterable<Txn>): Pair<Paise, Paise> {
        val b = personBalances(txns).values
        return b.filter { it.isPositive }.sum() to b.filter { it.isNegative }.map { -it }.sum()
    }

    data class Totals(
        val spent: Paise, val income: Paise, val refunds: Paise, val received: Paise,
        val onOthers: Paise, val onMe: Paise, val count: Int,
    )

    fun totals(txns: List<Txn>): Totals {
        val spent = netSpending(txns)
        val others = txns.filter { it.isExpense && it.purpose != Purpose.ME }.map { it.mySpend }.sum()
        return Totals(
            spent = spent,
            income = income(txns),
            refunds = txns.filter { it.nature == Nature.REFUND }.map { it.amount }.sum(),
            received = txns.filter { it.nature == Nature.RECEIVED }.map { it.amount }.sum(),
            onOthers = others,
            onMe = spent - others,
            count = txns.count { it.isExpense },
        )
    }

    /** Spending per category (refunds reduce their category), largest first; empty ones dropped. */
    fun byCategory(txns: Iterable<Txn>): List<Pair<Category, Paise>> =
        txns.groupBy { it.category }
            .mapValues { (_, l) -> netSpending(l) }
            .filterValues { it.isPositive }
            .toList().sortedByDescending { it.second.value }
}
