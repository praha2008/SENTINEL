package app.sentinel.core.model

import app.sentinel.core.money.Paise
import java.time.Instant
import java.time.ZoneId

/**
 * What a money movement *means*, separate from which way the cash went.
 *
 * Spending = [EXPENSE] minus [REFUND]s minus money [RECEIVED] from people (give ₹30, get ₹20
 * back from someone: you've spent ₹10). [INCOME] is your allowance / salary: your monthly
 * limit already plans for it, so it never adds to what you can spend.
 * Loans, paybacks and transfers move cash between you and friends or your own accounts,
 * so they never inflate "spent" or "earned". That is how the app avoids double counting.
 */
enum class Nature(val isDebit: Boolean, val label: String) {
    EXPENSE(true, "Spent"),
    LOAN_GIVEN(true, "Lent"),            // I gave a friend money; they owe me
    REPAYMENT(true, "Paid back"),        // I paid a friend back what I owed
    TRANSFER_OUT(true, "Moved out"),     // to my own other account / wallet
    INCOME(false, "Allowance / salary"),
    RECEIVED(false, "Received"),         // someone sent me money: adds back to this month
    REFUND(false, "Refund"),             // money back on something I bought
    REIMBURSEMENT(false, "Got back"),    // a friend paid me back
    BORROWED(false, "Borrowed"),         // a friend lent me money; I owe them
    TRANSFER_IN(false, "Moved in");

    val involvesPerson get() = this in setOf(LOAN_GIVEN, REPAYMENT, REIMBURSEMENT, BORROWED)
}

/** Who the money was for. "Friends" and "Family" feed the "spent on others" insight. */
enum class Purpose(val label: String) { ME("Me"), FRIENDS("Friends"), FAMILY("Family") }

enum class Category(val label: String, val emoji: String) {
    FOOD("Food & snacks", "☕"),
    RESTAURANTS("Eating out", "🍽️"),
    GROCERIES("Groceries", "🛒"),
    TRANSPORT("Travel", "🚌"),
    SHOPPING("Shopping", "🛍️"),
    ENTERTAINMENT("Fun", "🎬"),
    BILLS("Bills & recharge", "💡"),
    SUBSCRIPTIONS("Subscriptions", "🔁"),
    EDUCATION("Studies", "📚"),
    HEALTH("Health", "💊"),
    RENT("Rent & hostel", "🏠"),
    FRIENDS("Friends", "🧑‍🤝‍🧑"),
    FAMILY("Family", "👪"),
    INCOME("Income", "💰"),
    TRANSFER("Transfer", "🔄"),
    OTHER("Other", "•");

    companion object {
        val spendable = entries.filter { it != INCOME && it != TRANSFER }
    }
}

enum class Source { MANUAL, SMS, NOTIFICATION, SCAN_PAY, SETTLE_UP }

/** One person's share of a bill I paid. */
data class Split(val personId: Long, val share: Paise)

data class Txn(
    val id: Long = 0,
    val amount: Paise,
    val nature: Nature,
    val occurredAt: Instant,
    val counterparty: String? = null,
    val upiId: String? = null,
    val category: Category = Category.OTHER,
    val purpose: Purpose = Purpose.ME,
    val note: String? = null,
    /** The friend this money moved with (loans, paybacks), or who a treat was for. */
    val personId: Long? = null,
    /** A friend paid this bill for me: no cash left my account, and I owe them [mySpend]. */
    val paidByPersonId: Long? = null,
    /** My part of a shared bill; null = all of it is mine. */
    val myShare: Paise? = null,
    val splits: List<Split> = emptyList(),
    val source: Source = Source.MANUAL,
    /** False until the user taps "Yes" on a captured payment (or edits it). */
    val confirmed: Boolean = true,
    val reference: String? = null,
    val accountMask: String? = null,
) {
    val isDebit get() = nature.isDebit
    val isExpense get() = nature == Nature.EXPENSE
    /** What this transaction costs *me*: my share of an expense. */
    val mySpend: Paise get() = if (isExpense) (myShare ?: amount) else Paise.ZERO
}

data class Person(
    val id: Long = 0,
    val name: String,
    val upiId: String? = null,
    val phone: String? = null,
    val isFamily: Boolean = false,
    /** Remind me about an open balance every N days (0 = never). */
    val remindEveryDays: Int = 3,
    val lastRemindedAt: Instant? = null,
)

/** The user's own settings. Nothing about money is hardcoded: everyone sets their own limit. */
data class Profile(
    val name: String = "",
    val monthlyLimit: Paise = Paise.rupees(3000),
    /** Day of month the budget restarts (allowance / salary day), 1..28. */
    val cycleStartDay: Int = 1,
    /** Money in hand when the app was set up, optional. Enables the "cash" view. */
    val startingBalance: Paise? = null,
    val startingBalanceAt: Instant? = null,
    /** Keep this much aside for emergencies; never counted as spendable. */
    val emergencyReserve: Paise = Paise.ZERO,
    val zone: ZoneId = ZoneId.of("Asia/Kolkata"),
    val currencySymbol: String = "₹",
    val askBeforeAdding: Boolean = true,
)
