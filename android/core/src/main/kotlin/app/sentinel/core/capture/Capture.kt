package app.sentinel.core.capture

import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.sms.Direction
import app.sentinel.core.sms.MessageType
import app.sentinel.core.sms.ParsedMessage
import java.time.Duration

/**
 * How a payee is recognised again: by UPI id when the message has one (exact; the same shop can
 * appear under different names in different banks' messages), otherwise by the cleaned-up name.
 */
data class PayeeKey(val type: Type, val pattern: String) {
    enum class Type { UPI, NAME }

    companion object {
        fun of(upiId: String?, counterparty: String?): PayeeKey? {
            if (!upiId.isNullOrBlank()) return PayeeKey(Type.UPI, upiId.trim().lowercase())
            val n = Categorizer.normalise(counterparty)
            return if (n.isNotEmpty()) PayeeKey(Type.NAME, n.take(160)) else null
        }

        /** Both keys a message could be known by, UPI first. */
        fun candidates(upiId: String?, counterparty: String?): List<PayeeKey> = buildList {
            if (!upiId.isNullOrBlank()) add(PayeeKey(Type.UPI, upiId.trim().lowercase()))
            Categorizer.normalise(counterparty).takeIf { it.isNotEmpty() }?.let { add(PayeeKey(Type.NAME, it.take(160))) }
        }
    }
}

/** Names the user gave payees ("call geetham.rest@okicici 'Geetham'"). */
class PayeeNames(private val names: Map<PayeeKey, String>) {
    fun lookup(upiId: String?, counterparty: String?): String? =
        PayeeKey.candidates(upiId, counterparty).firstNotNullOfOrNull { names[it] }
}

sealed interface CaptureResult {
    /** A new payment to record and ask about. */
    data class New(val txn: Txn, val question: String?) : CaptureResult
    /** Same payment as one already recorded (bank SMS + GPay notification, or a re-delivered SMS). */
    data class Duplicate(val existing: Txn) : CaptureResult
    /** A pending payment that has now gone through. */
    data class Completed(val existing: Txn) : CaptureResult
    /** A failed payment: if it was recorded as pending, remove it. */
    data class Failed(val existing: Txn?) : CaptureResult
    /** OTP, offer, balance enquiry or something we can't read with enough confidence. */
    data class Ignored(val reason: String) : CaptureResult
}

/**
 * Turns a parsed bank message into a transaction, or recognises it as one we already have.
 * Pure function of its inputs (the app passes recent transactions in), so it is unit-tested.
 */
object Capture {
    const val MIN_CONFIDENCE = 0.5
    private val WINDOW: Duration = Duration.ofMinutes(30)

    fun process(
        p: ParsedMessage,
        recent: List<Txn>,
        names: PayeeNames,
        rules: List<LearnedRule>,
        people: List<Person>,
        source: Source,
        pending: List<Txn> = emptyList(),
        /** Friends' balances (positive = they owe me), to tell "paying me back" from "sending me money". */
        balances: Map<Long, Paise> = emptyMap(),
        /** A credit at least this big is treated as allowance / salary (already planned in the limit). */
        allowanceAtLeast: Paise? = null,
    ): CaptureResult {
        when (p.type) {
            MessageType.OTP, MessageType.PROMO -> return CaptureResult.Ignored("Not a payment")
            MessageType.BALANCE -> return CaptureResult.Ignored("Balance message")
            MessageType.UNKNOWN -> return CaptureResult.Ignored("Not recognised as a payment")
            else -> Unit
        }
        val amount = p.amount
        if (amount == null || p.confidence < MIN_CONFIDENCE) return CaptureResult.Ignored("Couldn't read the amount confidently")

        val alias = names.lookup(p.upiId, p.counterparty)
        if (p.type == MessageType.FAILED) return CaptureResult.Failed(findMatch(p, alias, pending))
        findMatch(p, alias, pending)?.let { if (p.type != MessageType.PENDING) return CaptureResult.Completed(it) }
        findMatch(p, alias, recent)?.let { return CaptureResult.Duplicate(it) }

        val isCredit = p.direction == Direction.CREDIT
        val nature = when (p.type) {
            MessageType.REFUND, MessageType.REVERSAL -> Nature.REFUND
            else -> if (isCredit) Nature.INCOME else Nature.EXPENSE
        }
        val name = alias ?: p.counterparty
        val c = Categorizer.classify(isCredit, name, p.upiId, null, rules, people)
        var category = c.category
        var resolvedNature = nature
        if (isCredit && nature == Nature.INCOME) {
            val friend = people.firstOrNull { it.id == c.personId }
            val owesMe = friend != null && !friend.isFamily && (balances[friend.id]?.isPositive ?: false)
            val looksLikeAllowance = c.reason.startsWith("Keyword") ||
                (allowanceAtLeast != null && allowanceAtLeast.isPositive && amount >= allowanceAtLeast)
            resolvedNature = when {
                owesMe -> Nature.REIMBURSEMENT          // a friend paying back what they owe me
                looksLikeAllowance -> Nature.INCOME     // allowance / salary: the limit already plans for it
                else -> Nature.RECEIVED                 // someone sent me money: it adds back to this month
            }
            if (resolvedNature == Nature.REIMBURSEMENT) category = Category.TRANSFER
        }
        if (resolvedNature == Nature.REFUND) category = refundCategory(p, recent) ?: Category.SHOPPING
        val txn = Txn(
            amount = amount, nature = resolvedNature, occurredAt = p.occurredAt!!.toInstant(),
            counterparty = name, upiId = p.upiId, category = category,
            purpose = c.purpose ?: Purpose.ME,
            personId = if (resolvedNature in setOf(Nature.REIMBURSEMENT, Nature.RECEIVED) || (resolvedNature == Nature.EXPENSE && c.personId != null)) c.personId else null,
            source = source, confirmed = false, reference = p.reference, accountMask = p.accountMask,
        )
        return CaptureResult.New(txn, app.sentinel.core.guide.Guide.question(txn))
    }

    private fun refundCategory(p: ParsedMessage, recent: List<Txn>): Category? =
        recent.firstOrNull { it.isExpense && it.counterparty != null && Categorizer.normalise(it.counterparty) == Categorizer.normalise(p.counterparty) }?.category

    /**
     * Same payment reported twice? Reference number first; otherwise same amount and direction
     * within 30 minutes (24 hours when the message had no real time), compatible payee and account,
     * and no conflicting reference.
     */
    fun findMatch(p: ParsedMessage, alias: String?, candidates: List<Txn>): Txn? {
        val amount = p.amount ?: return null
        val wantDebit = p.direction != Direction.CREDIT
        val sameDir = candidates.filter { it.isDebit == wantDebit }
        if (p.reference != null) sameDir.firstOrNull { it.reference == p.reference }?.let { return it }
        val at = p.occurredAt?.toInstant() ?: return null
        val noTime = !p.dateWasParsed || p.occurredAt.hour == 12 && p.occurredAt.minute == 0
        val window = if (noTime) Duration.ofHours(24) else WINDOW
        val cp = Categorizer.normalise(p.counterparty)
        val al = Categorizer.normalise(alias)
        return sameDir.firstOrNull { c ->
            if (c.amount != amount) return@firstOrNull false
            if (Duration.between(c.occurredAt, at).abs() > window) return@firstOrNull false
            if (p.reference != null && c.reference != null && c.reference != p.reference) return@firstOrNull false
            val ccp = Categorizer.normalise(c.counterparty)
            val sameParty = cp.isEmpty() || ccp.isEmpty() || ccp.substringBefore(' ') == cp.substringBefore(' ') ||
                (al.isNotEmpty() && ccp == al) ||
                (p.upiId != null && c.upiId != null && c.upiId.equals(p.upiId, ignoreCase = true))
            val sameAcct = p.accountMask == null || c.accountMask == null || c.accountMask == p.accountMask
            sameParty && sameAcct
        }
    }

    /** Sum check used by tests and the edit screen: split shares + my share must equal the bill. */
    fun splitsBalance(total: Paise, myShare: Paise, shares: List<Paise>) = myShare.value + shares.sumOf { it.value } == total.value
}
