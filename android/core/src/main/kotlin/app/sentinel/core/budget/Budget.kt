package app.sentinel.core.budget

import app.sentinel.core.money.Paise
import java.time.LocalDate
import java.time.YearMonth
import java.time.temporal.ChronoUnit

/** A budget month from [start] to [end], both inclusive. */
data class Period(val start: LocalDate, val end: LocalDate) {
    val days get() = ChronoUnit.DAYS.between(start, end).toInt() + 1
    operator fun contains(d: LocalDate) = !d.isBefore(start) && !d.isAfter(end)
}

object Periods {
    /**
     * The budget month containing [today] that starts on [startDay] (1..28).
     * startDay = 25 -> 25 Oct .. 24 Nov. Uses real month lengths.
     */
    fun monthly(today: LocalDate, startDay: Int = 1): Period {
        require(startDay in 1..28) { "startDay must be between 1 and 28" }
        val thisStart = today.withDayOfMonth(startDay)
        val start = if (!today.isBefore(thisStart)) thisStart else YearMonth.from(today).minusMonths(1).atDay(startDay)
        val end = YearMonth.from(start).plusMonths(1).atDay(startDay).minusDays(1)
        return Period(start, end)
    }

    fun previous(p: Period, startDay: Int) = monthly(p.start.minusDays(1), startDay)

    /** Days left including today; 0 once the period is over. */
    fun daysRemaining(today: LocalDate, end: LocalDate) = maxOf(0, ChronoUnit.DAYS.between(today, end).toInt() + 1)
}

enum class Pace { ON_TRACK, AHEAD_OF_PACE, OVER_LIMIT, PERIOD_OVER }

data class SafeToSpend(
    val period: Period,
    val daysElapsed: Int,
    val daysRemaining: Int,
    val limit: Paise,
    val spent: Paise,
    val limitLeft: Paise,
    /** Cash I can actually use: in hand minus reserve minus what I owe friends. Null without a balance. */
    val cashFree: Paise?,
    val owedToPeople: Paise,
    val reserve: Paise,
    /** Recommended for today: the smaller of the budget view and the cash view, never negative. */
    val safeToday: Paise,
    val expectedByNow: Paise,
    val dailyBurn: Paise,
    val projectedSpend: Paise,
    val pace: Pace,
) {
    /** The honest "left for the month": the smaller of what the limit and the cash allow. */
    val leftNow: Paise get() = if (cashFree == null) limitLeft else minOf(limitLeft, cashFree)
    val usedFraction: Double get() = if (limit.isPositive) spent.value.toDouble() / limit.value else 0.0
}

object BudgetEngine {
    /**
     * Port of the server's tested safe-to-spend engine, trimmed to what a personal app needs:
     * one monthly limit, optional cash in hand, an emergency reserve and money owed to friends.
     */
    fun compute(
        today: LocalDate, period: Period, limit: Paise, spent: Paise,
        cashInHand: Paise?, reserve: Paise, owedToPeople: Paise,
    ): SafeToSpend {
        val total = period.days
        val remaining = Periods.daysRemaining(today, period.end)
        val elapsed = minOf(total, maxOf(0, ChronoUnit.DAYS.between(period.start, today).toInt() + 1))
        val limitLeft = limit - spent
        val cashFree = cashInHand?.let { it - reserve - owedToPeople }

        val safe = if (remaining == 0) Paise.ZERO else {
            val byLimit = maxOf(limitLeft, Paise.ZERO).per(remaining)
            val byCash = cashFree?.let { maxOf(it, Paise.ZERO).per(remaining) }
            if (byCash == null) byLimit else minOf(byLimit, byCash)
        }
        val expected = Paise(limit.value * elapsed / total)
        val burn = if (elapsed > 0) spent.per(elapsed) else Paise.ZERO
        val projected = spent + burn * maxOf(remaining - 1, 0)
        val pace = when {
            remaining == 0 -> Pace.PERIOD_OVER
            limitLeft.isNegative -> Pace.OVER_LIMIT
            spent.value * 100 > expected.value * 110 -> Pace.AHEAD_OF_PACE
            else -> Pace.ON_TRACK
        }
        return SafeToSpend(period, elapsed, remaining, limit, spent, limitLeft, cashFree, owedToPeople, reserve,
            safe, expected, burn, projected, pace)
    }
}
