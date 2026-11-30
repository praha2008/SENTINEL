package app.sentinel.core

/**
 * Decides whether a notification is worth parsing at all.
 *
 * Privacy rule: only payment apps and bank-style SMS senders are looked at. Chats, personal SMS,
 * OTPs and promotions are dropped here and never stored. This is a cheap, conservative gate in
 * front of the full parser (SmsParser).
 */
object CapturePolicy {

    /** Apps whose notifications may describe payments. Others are ignored outright. */
    val PAYMENT_APPS: Map<String, String> = mapOf(
        "com.google.android.apps.nbu.paisa.user" to "Google Pay",
        "com.naviapp" to "Navi",
        "com.phonepe.app" to "PhonePe",
        "net.one97.paytm" to "Paytm",
        "in.org.npci.upiapp" to "BHIM",
        "com.snapwork.hdfc" to "HDFC Bank",
        "com.sbi.lotusintouch" to "SBI YONO",
        "com.csam.icici.bank.imobile" to "ICICI iMobile",
        "com.axis.mobile" to "Axis Mobile",
        "com.msf.kbank.mobile" to "Kotak",
    )

    /** SMS apps: only messages from bank-style sender IDs are considered (see [isBankSender]). */
    val SMS_APPS: Set<String> = setOf(
        "com.google.android.apps.messaging",
        "com.samsung.android.messaging",
        "com.android.mms",
        "com.oneplus.mms",
        "com.miui.mms",
        "com.truecaller",
        "com.android.messaging",
        "com.coloros.mms",
        "com.realme.mms",
    )

    // Indian commercial SMS use DLT headers such as "AX-HDFCBK", "VM-SBIUPI", "JD-INDBNK-S".
    // Some SMS apps show the header without the two-letter prefix ("INDBNK").
    private val DLT_SENDER = Regex("""^[A-Z]{2}-[A-Z0-9]{3,9}(-[A-Z])?$""")
    private val BARE_HEADER = Regex("""^[A-Z0-9]{5,9}$""")
    private val AMOUNT = Regex("""(?i)(?:rs\.?|inr|₹)\s?[0-9][0-9,]*(?:\.[0-9]{1,2})?""")
    private val MONEY_VERB = Regex(
        """(?i)\b(debited|credited|sent|received|paid|spent|withdrawn|transferred|refund(?:ed)?|revers(?:ed|al)|deducted|failed|declined|payment of|txn|transaction)\b"""
    )
    private val OTP = Regex("""(?i)\b(otp|one[- ]time password|verification code|do not share)\b""")
    private val PROMO = Regex(
        """(?i)\b(offer|cashback up to|win|apply now|pre-?approved|limited time|discount|coupon|voucher|eligible for|get up to|click here)\b"""
    )
    private val BALANCE_ONLY = Regex("""(?i)\b(available balance|avl\.? bal(?:ance)?|balance is)\b""")

    enum class Verdict { CANDIDATE, OTP, PROMOTION, BALANCE_ONLY, NOT_FINANCIAL, UNTRUSTED_SOURCE }

    data class Decision(val verdict: Verdict, val channel: String?) {
        val shouldQueue: Boolean get() = verdict == Verdict.CANDIDATE
    }

    fun isBankSender(title: String?): Boolean {
        val t = title?.trim() ?: return false
        // A bare header must be written in capitals as-is, so a contact saved as "Rahul" never matches.
        return DLT_SENDER.matches(t.uppercase()) || BARE_HEADER.matches(t)
    }

    /** Classify message text alone (no source check). */
    fun classifyText(text: String): Verdict {
        val t = text.trim()
        if (t.length < 12) return Verdict.NOT_FINANCIAL
        if (OTP.containsMatchIn(t)) return Verdict.OTP
        val hasAmount = AMOUNT.containsMatchIn(t)
        val hasVerb = MONEY_VERB.containsMatchIn(t)
        if (hasAmount && hasVerb) {
            // "Get cashback up to Rs.100 when you pay..." mentions money but moved none.
            return if (PROMO.containsMatchIn(t) && !Regex("""(?i)\b(debited|credited|a/c|acct|account)\b""").containsMatchIn(t))
                Verdict.PROMOTION else Verdict.CANDIDATE
        }
        if (PROMO.containsMatchIn(t)) return Verdict.PROMOTION
        if (hasAmount && BALANCE_ONLY.containsMatchIn(t)) return Verdict.BALANCE_ONLY
        return Verdict.NOT_FINANCIAL
    }

    /**
     * Full decision for one notification.
     * @param packageName app that posted it
     * @param title notification title (for SMS apps: the sender)
     * @param text notification body (big text when available)
     */
    fun decide(packageName: String, title: String?, text: String): Decision {
        val channel = when {
            packageName in PAYMENT_APPS -> "notification"
            packageName in SMS_APPS && isBankSender(title) -> "sms"
            else -> return Decision(Verdict.UNTRUSTED_SOURCE, null)
        }
        return Decision(classifyText(text), channel)
    }
}
