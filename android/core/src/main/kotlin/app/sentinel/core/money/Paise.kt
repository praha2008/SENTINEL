package app.sentinel.core.money

import java.math.BigDecimal
import java.math.RoundingMode

/**
 * Money as a whole number of paise (₹1 = 100 paise). Exact integer arithmetic: no float
 * rounding errors anywhere in the app. Stored in the database as a plain INTEGER.
 */
@JvmInline
value class Paise(val value: Long) : Comparable<Paise> {
    operator fun plus(o: Paise) = Paise(value + o.value)
    operator fun minus(o: Paise) = Paise(value - o.value)
    operator fun unaryMinus() = Paise(-value)
    operator fun times(n: Int) = Paise(value * n)
    override fun compareTo(other: Paise) = value.compareTo(other.value)

    val isZero get() = value == 0L
    val isNegative get() = value < 0
    val isPositive get() = value > 0
    fun abs() = Paise(kotlin.math.abs(value))

    /** Split evenly into [n] parts; the leftover paise go to the first parts so the sum is exact. */
    fun splitEvenly(n: Int): List<Paise> {
        require(n > 0)
        val base = value / n
        val rest = (value % n).toInt()
        return List(n) { i -> Paise(base + if (i < rest) 1 else 0) }
    }

    /** Divide by [n] rounding half up (for "per day" figures). */
    fun per(n: Int): Paise = if (n <= 0) ZERO else
        Paise(BigDecimal.valueOf(value).divide(BigDecimal.valueOf(n.toLong()), 0, RoundingMode.HALF_UP).toLong())

    fun toBigDecimal(): BigDecimal = BigDecimal.valueOf(value, 2)

    /** Plain decimal string ("180.00"), used in backups and edit fields. */
    fun toPlain(): String = toBigDecimal().toPlainString()

    override fun toString() = Money.format(this)

    companion object {
        val ZERO = Paise(0)
        fun rupees(r: Long) = Paise(r * 100)

        /** Parses "180", "180.5", "1,25,000.00". Returns null for anything that is not a plain amount. */
        fun parse(raw: String): Paise? {
            val s = raw.replace(",", "").replace("₹", "").trim()
            if (!Regex("-?\\d+(\\.\\d{1,2})?").matches(s)) return null
            return runCatching { Paise(BigDecimal(s).setScale(2, RoundingMode.UNNECESSARY).unscaledValue().longValueExact()) }.getOrNull()
        }
    }
}

fun Iterable<Paise>.sum(): Paise = Paise(sumOf { it.value })

object Money {
    /**
     * ₹1,23,456 (Indian digit grouping). Paise are shown only when present, so messages read
     * naturally: "₹20", "₹12.50", "-₹2,600".
     */
    fun format(p: Paise, symbol: String = "₹"): String {
        val neg = p.value < 0
        val abs = kotlin.math.abs(p.value)
        val whole = (abs / 100).toString()
        val frac = (abs % 100).toInt()
        val grouped = if (whole.length <= 3) whole else {
            var head = whole.dropLast(3)
            val tail = whole.takeLast(3)
            val groups = ArrayDeque<String>()
            while (head.length > 2) {
                groups.addFirst(head.takeLast(2))
                head = head.dropLast(2)
            }
            if (head.isNotEmpty()) groups.addFirst(head)
            (groups + tail).joinToString(",")
        }
        val text = if (frac == 0) grouped else "$grouped.${frac.toString().padStart(2, '0')}"
        return (if (neg) "-" else "") + symbol + text
    }
}
