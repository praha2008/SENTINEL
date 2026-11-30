package app.sentinel.core.sms

import app.sentinel.core.money.Paise
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.temporal.ChronoUnit

/**
 * Deterministic bank SMS / payment-notification parser.
 *
 * Pure: text in, [ParsedMessage] out. No database, no network, no AI. Amounts are only ever
 * extracted by explicit regular expressions, so the app never invents a number.
 *
 * This is a line-by-line port of the server's `sms_parser.py` and is checked against the same
 * test cases (see SmsParserTest).
 *
 * Pipeline: classify -> detect bank -> bank template, then generic regexes fill the gaps ->
 * normalise -> validate and score confidence.
 */
enum class MessageType(val code: String) {
    DEBIT("debit"), CREDIT("credit"), REFUND("refund"), REVERSAL("reversal"), FAILED("failed"),
    PENDING("pending"), OTP("otp"), PROMO("promotional"), BALANCE("balance"), UNKNOWN("unknown");

    val isTransaction get() = this in setOf(DEBIT, CREDIT, REFUND, REVERSAL)
}

enum class Direction { DEBIT, CREDIT }

data class ParsedMessage(
    val type: MessageType,
    val amount: Paise? = null,
    val direction: Direction? = null,
    val counterparty: String? = null,
    val upiId: String? = null,
    val accountMask: String? = null,
    val reference: String? = null,
    val occurredAt: ZonedDateTime? = null,
    val dateWasParsed: Boolean = false,
    val availableBalance: Paise? = null,
    val paymentMethod: String? = null,
    val bank: String? = null,
    val template: String? = null,
    val confidence: Double = 0.0,
    val warnings: List<String> = emptyList(),
) {
    val isTransaction get() = type.isTransaction
}

object SmsParser {
    private val CI = RegexOption.IGNORE_CASE

    // ------------------------------------------------------------------ regex library
    private const val AMOUNT = "(?:rs\\.?|inr|₹)\\s*([0-9][0-9,]*(?:\\.[0-9]{1,2})?)"
    private val RE_AMOUNT = Regex(AMOUNT, CI)
    private val RE_AMOUNT_AFTER_VERB = Regex(
        "(?:debited|credited|sent|paid|received|spent|withdrawn|refunded|reversed|deposited)\\s+(?:by|for|with|of)?\\s*$AMOUNT", CI,
    )
    private val RE_UPI_ID = Regex("\\b([a-z0-9][a-z0-9.\\-_]{1,63}@[a-z][a-z0-9]{1,30})\\b", CI)
    private val RE_ACCOUNT = Regex(
        "(?:a/c|ac|acct|account|a/c\\s*no\\.?|card)\\s*(?:no\\.?|number)?\\s*[:\\-]?\\s*(?:ending\\s*(?:with)?\\s*)?[x*#]+\\s*([0-9]{3,6})", CI,
    )
    private val RE_REF = Regex(
        "(?:upi\\s*ref(?:\\.|erence)?\\s*(?:no\\.?|number)?|ref(?:erence)?\\s*(?:no\\.?|number|id)?|refno|rrn|utr|txn\\s*id|upi)" +
            "\\s*[:.\\-]?\\s*([0-9]{9,18})", CI,
    )
    private val RE_UPI_PATH_REF = Regex("UPI/(?:P2[AM]/)?([0-9]{9,18})", CI)
    private val RE_BALANCE = Regex(
        "(?:avl\\.?\\s*bal(?:ance)?|available\\s*bal(?:ance)?|a/c\\s*bal(?:ance)?|bal)\\s*(?:is|:)?\\s*[:\\-]?\\s*" +
            "(?:rs\\.?|inr|₹)?\\s*(-?[0-9][0-9,]*(?:\\.[0-9]{1,2})?)", CI,
    )
    private val MONTHS = listOf("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
        .withIndex().associate { it.value to it.index + 1 }
    private val RE_DATE_DMY_MON = Regex("\\b(\\d{1,2})[\\-\\s/]?([A-Za-z]{3})[A-Za-z]*[\\-\\s/,]?\\s?(\\d{2,4})\\b")
    private val RE_DATE_NUMERIC = Regex("\\b(\\d{1,2})[/\\-.](\\d{1,2})[/\\-.](\\d{2,4})\\b")
    private val RE_DATE_ISO = Regex("\\b(\\d{4})-(\\d{2})-(\\d{2})\\b")
    private val RE_TIME = Regex("\\b([01]?\\d|2[0-3]):([0-5]\\d)(?::([0-5]\\d))?\\s*(am|pm)?\\b", CI)

    private val RE_OTP = Regex("\\b(otp|one[\\s-]?time\\s*password|verification\\s*code|do not share)\\b", CI)
    private val RE_PROMO = Regex(
        "(pre-?approved|offer|cashback\\s+up\\s*to|win\\s|congratulations|apply\\s+now|limited\\s+period|" +
            "click\\s+(?:here|the\\s+link)|exclusive|upgrade\\s+now|loan\\s+(?:of|up\\s*to)|instant\\s+loan|reward\\s+points?\\s+expir)", CI,
    )
    private val RE_FAILED = Regex("\\b(failed|declined|unsuccessful|could not be processed|was not successful|rejected)\\b", CI)
    private val RE_PENDING = Regex("\\b(pending|under process|is being processed|awaiting|will be credited|initiated)\\b", CI)
    private val RE_REFUND = Regex("\\b(refund(?:ed)?|cashback credited)\\b", CI)
    private val RE_REVERSAL = Regex("\\b(revers(?:ed|al)|credited back|has been reverted)\\b", CI)
    private val RE_DEBIT = Regex(
        "\\b(debited|debit(?:ed)?\\s+(?:by|for|with)|sent|paid\\s+(?:to|rs|inr|₹)|spent|withdrawn|purchase|you\\s+paid|transferred\\s+to|payment\\s+(?:of|to))\\b", CI,
    )
    private val RE_CREDIT = Regex("\\b(credited|received|deposited|added to|paid\\s+you)\\b", CI)
    private val RE_BALANCE_ONLY = Regex("\\b(available balance|avl\\.? bal|balance (?:in|of) (?:your )?a/c|balance enquiry|mini statement)\\b", CI)
    private val RE_DEBITED_OR_CREDITED = Regex("\\b(debited|credited)\\b", CI)

    // Counterparty patterns, tried in order.
    private const val END = "(?=\\s+(?:on|ref|refno|via|upi|thru|through|avl|has|is|was|for|using|dated)\\b|\\s*[.,(;]|\\s*$)"
    private const val NAME = "([A-Za-z][A-Za-z0-9 .&'\\-]{1,40}?)"
    private val COUNTERPARTY_PATTERNS = listOf(
        Regex("\\btrf\\s+to\\s+$NAME$END", CI),
        Regex(";\\s*$NAME\\s+credited", CI),
        Regex("\\bto\\s+(?:vpa\\s+)?$NAME$END", CI),
        Regex("\\bfrom\\s+(?:vpa\\s+)?$NAME$END", CI),
        Regex("\\bfor\\s+your\\s+$NAME\\s+(?:order|purchase|booking)", CI),
        Regex("\\bat\\s+$NAME$END", CI),
        Regex("\\bby\\s+$NAME$END", CI),
        Regex("\\bUPI/P2[AM]/\\d+/([A-Za-z][A-Za-z0-9 .&'\\-]{1,40}?)(?=\\s|/|$)", CI),
    )
    private val COUNTERPARTY_STOPWORDS = setOf(
        "your", "a/c", "ac", "account", "bank", "hdfc bank", "sbi", "icici bank", "axis bank", "kotak bank",
        "you", "the", "upi", "vpa", "self", "card", "rs", "inr", "your a/c", "a",
    )

    /** Well-known UPI handles / words -> merchant display names (insertion order matters). */
    val KNOWN_MERCHANTS: LinkedHashMap<String, String> = linkedMapOf(
        "swiggy" to "Swiggy", "zomato" to "Zomato", "uber" to "Uber", "ola" to "Ola", "rapido" to "Rapido",
        "irctc" to "IRCTC", "amazon" to "Amazon", "flipkart" to "Flipkart", "myntra" to "Myntra", "netflix" to "Netflix",
        "spotify" to "Spotify", "hotstar" to "Disney+ Hotstar", "bookmyshow" to "BookMyShow", "blinkit" to "Blinkit",
        "zepto" to "Zepto", "bigbasket" to "BigBasket", "dmart" to "DMart", "jio" to "Jio", "airtel" to "Airtel",
        "dominos" to "Domino's", "starbucks" to "Starbucks", "mcdonalds" to "McDonald's", "kfc" to "KFC",
        "youtube" to "YouTube", "google" to "Google", "apple" to "Apple", "paytm" to "Paytm", "phonepe" to "PhonePe",
        "redbus" to "redBus", "makemytrip" to "MakeMyTrip", "metro" to "Metro", "canteen" to "Canteen",
        "chaipoint" to "Chai Point", "pvr" to "PVR", "inox" to "INOX", "nykaa" to "Nykaa", "decathlon" to "Decathlon",
    )

    private class Template(val name: String, pattern: String) {
        val regex = Regex(pattern, setOf(CI, RegexOption.DOT_MATCHES_ALL))
    }

    private class BankProfile(val name: String, val senderIds: List<String>, val keywords: List<String>, val templates: List<Template>)

    // Bank-specific templates. Named groups: amount, account, party, upi, date, ref.
    private val BANKS = listOf(
        BankProfile(
            "HDFC Bank", listOf("HDFCBK", "HDFCBN"), listOf("hdfc bank"),
            listOf(
                Template(
                    "hdfc_upi_sent",
                    "Sent\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+From\\s+HDFC\\s+Bank\\s+A/?C\\s*[x*]*(?<account>\\d{3,6})\\s+" +
                        "To\\s+(?<party>.+?)\\s+On\\s+(?<date>[\\d/\\-]+)\\s+Ref\\s+(?<ref>\\d{9,18})",
                ),
                Template(
                    "hdfc_credit_alert",
                    "Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+credited\\s+to\\s+HDFC\\s+Bank\\s+A/?c\\s*[x*]*(?<account>\\d{3,6})\\s+" +
                        "on\\s+(?<date>[\\d/\\-]+)\\s+from\\s+VPA\\s+(?<upi>\\S+?)\\s+\\(UPI\\s+(?<ref>\\d{9,18})\\)",
                ),
            ),
        ),
        BankProfile(
            "State Bank of India", listOf("SBIUPI", "SBIINB", "SBIPSG", "ATMSBI", "CBSSBI"), listOf("-sbi", " sbi ", "state bank"),
            listOf(
                Template(
                    "sbi_upi_debit",
                    "A/?C\\s*[x*]*(?<account>\\d{3,6})\\s+debited\\s+by\\s+(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+on\\s+date\\s+(?<date>\\S+)\\s+" +
                        "trf\\s+to\\s+(?<party>.+?)\\s+Refno\\s+(?<ref>\\d{9,18})",
                ),
                Template(
                    "sbi_upi_credit",
                    "A/?c\\s*[x*]*(?<account>\\d{3,6})[- ]credited\\s+by\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+on\\s+(?<date>\\S+)\\s+" +
                        "transfer\\s+from\\s+(?<party>.+?)\\s+Ref\\s+No\\s+(?<ref>\\d{9,18})",
                ),
            ),
        ),
        BankProfile(
            "ICICI Bank", listOf("ICICIB", "ICICIT"), listOf("icici bank"),
            listOf(
                Template(
                    "icici_upi_debit",
                    "ICICI\\s+Bank\\s+Acc?t\\s*[x*]*(?<account>\\d{3,6})\\s+debited\\s+for\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+" +
                        "on\\s+(?<date>\\S+?);\\s*(?<party>.+?)\\s+credited\\.\\s*UPI:\\s*(?<ref>\\d{9,18})",
                ),
            ),
        ),
        BankProfile(
            "Axis Bank", listOf("AXISBK", "AXISBN"), listOf("axis bank"),
            listOf(
                Template(
                    "axis_upi_debit",
                    "INR\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+debited\\s+A/?c\\s*no\\.?\\s*[x*]*(?<account>\\d{3,6})\\s+(?<date>[\\d\\-/]+)\\s+" +
                        "[\\d:]+\\s+UPI/P2[AM]/(?<ref>\\d{9,18})/(?<party>[^\\s/]+)",
                ),
            ),
        ),
        BankProfile(
            "Kotak Bank", listOf("KOTAKB", "KOTAK"), listOf("kotak bank"),
            listOf(
                Template(
                    "kotak_upi_sent",
                    "Sent\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+from\\s+Kotak\\s+Bank\\s+A/?C\\s*[x*]*(?<account>\\d{3,6})\\s+" +
                        "to\\s+(?<party>\\S+?)\\s+on\\s+(?<date>[\\d\\-/]+)\\.?\\s*UPI\\s+Ref\\s+(?<ref>\\d{9,18})",
                ),
            ),
        ),
        BankProfile(
            "Indian Bank", listOf("INDBNK", "INDBK"), listOf("indian bank"),
            listOf(
                Template(
                    "indianbank_credit",
                    "A/c\\s*[x*]*(?<account>\\d{3,6})\\s+is\\s+credited\\s+with\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+" +
                        "on\\s+(?<date>[\\d/\\-]+)\\s+by\\s+(?<party>.+?)\\.\\s*RRN\\s+(?<ref>\\d{9,18})",
                ),
                Template(
                    "indianbank_upi_debit",
                    "A/c\\s*[x*]*(?<account>\\d{3,6})\\s+debited\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+" +
                        "on\\s+(?<date>[\\d/\\-]+)\\s+to\\s+(?<party>.+?)\\.\\s*UPI:\\s*(?<ref>\\d{9,18})",
                ),
                Template(
                    "indianbank_sent",
                    "Sent\\s+Rs\\.?\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+from\\s+A/c\\s*[x*]*(?<account>\\d{3,6})\\s+" +
                        "on\\s+(?<date>[\\d/\\-]+)\\s+to\\s+(?<party>.+?)\\.\\s*RRN\\s+(?<ref>\\d{9,18})",
                ),
            ),
        ),
        BankProfile(
            "Google Pay", emptyList(), listOf("google pay", "gpay"),
            listOf(
                Template("gpay_paid", "(?:You\\s+)?paid\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+to\\s+(?<party>.+?)(?:\\s*$|\\.|\\s+using)"),
                Template("gpay_paid_you", "^(?<party>[^.₹\\n]+?)\\s+paid\\s+you\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)"),
                Template("gpay_received", "₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+received\\s+from\\s+(?<party>.+?)(?:\\s*$|\\.)"),
            ),
        ),
        BankProfile(
            "Navi", emptyList(), listOf("navi"),
            listOf(
                Template("navi_received", "(?:You(?:'ve| have)\\s+)?received\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+from\\s+(?<party>.+?)(?:\\s*$|\\.)"),
                Template("navi_paid", "(?:You(?:'ve| have)\\s+)?(?:paid|sent)\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+to\\s+(?<party>.+?)(?:\\s*$|\\.)"),
            ),
        ),
        BankProfile(
            "PhonePe", emptyList(), listOf("phonepe"),
            listOf(
                Template("phonepe_paid", "Paid\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+to\\s+(?<party>.+?)(?:\\s*$|\\.)"),
                Template("phonepe_received", "Received\\s+₹\\s*(?<amount>[\\d,]+(?:\\.\\d+)?)\\s+from\\s+(?<party>.+?)(?:\\s*$|\\.)"),
            ),
        ),
    )
    private val GROUP_NAMES = listOf("amount", "account", "party", "upi", "date", "ref")

    // ------------------------------------------------------------------- normalisers
    fun parseAmount(raw: String?): Paise? {
        if (raw.isNullOrBlank()) return null
        return Paise.parse(raw.replace(",", "").trim())
    }

    private fun year(y: String): Int = y.toInt().let { if (it < 100) 2000 + it else it }

    /** Finds a date (and optionally a time). Numeric dates are DD/MM/YY (Indian convention). */
    fun parseDate(text: String, zone: ZoneId, now: Instant): Pair<ZonedDateTime?, Boolean> {
        var d: LocalDate? = null
        RE_DATE_ISO.find(text)?.let { m ->
            d = runCatching { LocalDate.of(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt()) }.getOrNull()
        }
        if (d == null) {
            for (m in RE_DATE_DMY_MON.findAll(text)) {
                val mon = MONTHS[m.groupValues[2].lowercase().take(3)] ?: continue
                d = runCatching { LocalDate.of(year(m.groupValues[3]), mon, m.groupValues[1].toInt()) }.getOrNull() ?: continue
                break
            }
        }
        if (d == null) {
            RE_DATE_NUMERIC.find(text)?.let { m ->
                d = runCatching { LocalDate.of(year(m.groupValues[3]), m.groupValues[2].toInt(), m.groupValues[1].toInt()) }.getOrNull()
            }
        }
        val date = d ?: return null to false
        val localNow = now.atZone(zone)
        val t = RE_TIME.find(text)
        val time = if (t != null) {
            var hh = t.groupValues[1].toInt()
            val mm = t.groupValues[2].toInt()
            val ss = t.groupValues[3].ifEmpty { "0" }.toInt()
            val ampm = t.groupValues[4].lowercase()
            if (ampm == "pm" && hh < 12) hh += 12
            if (ampm == "am" && hh == 12) hh = 0
            LocalTime.of(hh, mm, ss)
        } else if (date == localNow.toLocalDate()) {
            // Same-day message without a time: use the receive time.
            localNow.toLocalTime().truncatedTo(ChronoUnit.SECONDS)
        } else {
            LocalTime.NOON
        }
        return ZonedDateTime.of(date, time, zone) to true
    }

    /** Python's str.title(): uppercase a letter that follows a non-letter, lowercase the rest. */
    fun pyTitle(s: String): String {
        val sb = StringBuilder(s.length)
        var prevLetter = false
        for (c in s) {
            sb.append(if (c.isLetter()) (if (prevLetter) c.lowercaseChar() else c.uppercaseChar()) else c)
            prevLetter = c.isLetter()
        }
        return sb.toString()
    }

    private fun isUpper(s: String) = s.any { it.isLetter() } && s.none { it.isLowerCase() }
    private fun isLower(s: String) = s.any { it.isLetter() } && s.none { it.isUpperCase() }

    fun nameFromUpi(upi: String): String {
        var handle = upi.substringBefore("@").lowercase()
        for ((key, display) in KNOWN_MERCHANTS) if (key in handle) return display
        handle = handle.replace(Regex("[\\d_]+"), " ").replace(Regex("[.\\-]+"), " ").trim()
        return if (handle.isNotEmpty()) pyTitle(handle) else upi
    }

    fun cleanParty(raw: String?): String? {
        if (raw == null) return null
        val s = raw.replace(Regex("\\s+"), " ").trim(' ', '.', ',', ':', ';', '-')
            .replace(Regex("^(?:UPI|IMPS|NEFT|RTGS|MMT)\\s*[-/:]\\s*", CI), "").trim()
        if (s.isEmpty() || s.lowercase() in COUNTERPARTY_STOPWORDS || s.length < 2) return null
        if (RE_UPI_ID.matches(s)) return nameFromUpi(s)
        val lower = s.lowercase()
        for ((key, display) in KNOWN_MERCHANTS) if (lower == key || lower.startsWith("$key ")) return display
        // Title-case SHOUTED names ("RAHUL KUMAR" -> "Rahul Kumar") but keep mixed case.
        return if (isUpper(s) || isLower(s)) pyTitle(s) else s
    }

    // --------------------------------------------------------------------- classify
    /** Order matters: an OTP that mentions an amount is still an OTP; a failed debit is not a debit. */
    fun classify(text: String): MessageType {
        val hasAmount = RE_AMOUNT.containsMatchIn(text)
        if (RE_OTP.containsMatchIn(text) && !RE_DEBITED_OR_CREDITED.containsMatchIn(text)) return MessageType.OTP
        if (RE_FAILED.containsMatchIn(text)) return MessageType.FAILED
        if (RE_REVERSAL.containsMatchIn(text)) return MessageType.REVERSAL
        if (RE_REFUND.containsMatchIn(text) &&
            Regex("credit|refund(ed)?\\s+(of|rs|inr|₹)|has been refunded|processed", CI).containsMatchIn(text)
        ) return MessageType.REFUND
        val debitMatch = RE_DEBIT.find(text)
        val creditMatch = RE_CREDIT.find(text)
        val isDebit = debitMatch != null
        val isCredit = creditMatch != null
        if ((isDebit || isCredit) && RE_PENDING.containsMatchIn(text)) return MessageType.PENDING
        if (RE_PROMO.containsMatchIn(text) &&
            !Regex("\\b(debited|credited)\\b.*\\b(a/c|acct|account)\\b", CI).containsMatchIn(text)
        ) return MessageType.PROMO
        if (isDebit && isCredit) {
            // e.g. ICICI "Acct XX1 debited ...; SWIGGY credited" -> debit from the user's view.
            return if (debitMatch!!.range.first < creditMatch!!.range.first) MessageType.DEBIT else MessageType.CREDIT
        }
        if (isDebit && hasAmount) return MessageType.DEBIT
        if (isCredit && hasAmount) return MessageType.CREDIT
        if (RE_BALANCE_ONLY.containsMatchIn(text)) return MessageType.BALANCE
        if (isDebit || isCredit) return if (isDebit) MessageType.DEBIT else MessageType.CREDIT
        return MessageType.UNKNOWN
    }

    private fun detectBank(text: String, sender: String?): BankProfile? {
        val s = (sender ?: "").uppercase()
        BANKS.firstOrNull { b -> b.senderIds.any { it in s } }?.let { return it }
        // Payment-app notifications pass the app's name ("Google Pay", "Navi") as the sender.
        val sl = s.lowercase()
        if (sl.isNotBlank()) BANKS.firstOrNull { b -> b.keywords.any { it in sl } }?.let { return it }
        val lower = " ${text.lowercase()} "
        return BANKS.firstOrNull { b -> b.keywords.any { it in lower } }
    }

    // ------------------------------------------------------------------------ parse
    fun parse(rawText: String, sender: String? = null, receivedAt: Instant = Instant.now(), zone: ZoneId = ZoneId.of("Asia/Kolkata")): ParsedMessage {
        val text = rawText.replace(Regex("\\s+"), " ").trim()
        val type = classify(text)
        if (type == MessageType.OTP || type == MessageType.PROMO || type == MessageType.UNKNOWN) {
            // Confident it is NOT a transaction (or knows nothing for UNKNOWN).
            return ParsedMessage(type, confidence = if (type == MessageType.UNKNOWN) 0.0 else 0.95)
        }
        if (type == MessageType.BALANCE) {
            val bal = (RE_BALANCE.find(text) ?: RE_AMOUNT.find(text))?.let { parseAmount(it.groupValues[1]) }
            val acct = RE_ACCOUNT.find(text)?.groupValues?.get(1)?.takeLast(4)
            return ParsedMessage(type, availableBalance = bal, accountMask = acct, confidence = 0.9)
        }

        val bank = detectBank(text, sender)
        var groups: Map<String, String> = emptyMap()
        var template: String? = null
        if (bank != null) {
            for (t in bank.templates) {
                val m = t.regex.find(text) ?: continue
                groups = GROUP_NAMES.mapNotNull { n ->
                    runCatching { m.groups[n]?.value }.getOrNull()?.takeIf { it.isNotEmpty() }?.let { n to it }
                }.toMap()
                template = t.name
                break
            }
        }

        // Amount: template > "verb + amount" > first currency amount that is not the balance.
        var amount = parseAmount(groups["amount"])
        if (amount == null) amount = RE_AMOUNT_AFTER_VERB.find(text)?.let { parseAmount(it.groupValues[1]) }
        if (amount == null) {
            val balSpan = RE_BALANCE.find(text)?.range
            for (m in RE_AMOUNT.findAll(text)) {
                if (balSpan != null && m.range.first in balSpan.first..(balSpan.last + 1)) continue
                amount = parseAmount(m.groupValues[1])
                break
            }
        }

        val direction = when (type) {
            MessageType.DEBIT -> Direction.DEBIT
            MessageType.CREDIT, MessageType.REFUND, MessageType.REVERSAL -> Direction.CREDIT
            MessageType.FAILED, MessageType.PENDING ->
                if (RE_CREDIT.containsMatchIn(text) && !RE_DEBIT.containsMatchIn(text)) Direction.CREDIT else Direction.DEBIT
            else -> null
        }

        val acct = groups["account"] ?: RE_ACCOUNT.find(text)?.groupValues?.get(1)
        val accountMask = acct?.takeLast(4)

        // UPI id
        var upi = groups["upi"] ?: RE_UPI_ID.find(text)?.groupValues?.get(1)
        val partyGroup = groups["party"]
        if (upi != null && partyGroup != null && "@" in partyGroup && groups["upi"] == null) upi = partyGroup
        val upiId = upi?.lowercase()

        val reference = groups["ref"] ?: (RE_UPI_PATH_REF.find(text) ?: RE_REF.find(text))?.groupValues?.get(1)

        // Counterparty
        var party = cleanParty(partyGroup)
        if (party == null) {
            loop@ for (pat in COUNTERPARTY_PATTERNS) {
                for (m in pat.findAll(text)) {
                    val candidate = cleanParty(m.groupValues[1])
                    if (candidate != null && !Regex("(?i)(a/?c|acct|account).*").matches(candidate)) {
                        party = candidate
                        break@loop
                    }
                }
            }
        }
        if (party == null && upiId != null) party = nameFromUpi(upiId)

        val balance = RE_BALANCE.find(text)?.let { parseAmount(it.groupValues[1]) }

        val warnings = mutableListOf<String>()
        val dateSource = groups["date"]?.let { "$it $text" } ?: text
        var (occurred, dateParsed) = parseDate(dateSource, zone, receivedAt)
        if (occurred == null) {
            occurred = receivedAt.atZone(zone)
            warnings += "date_not_found_used_receive_time"
        }

        val lower = text.lowercase()
        val method = when {
            "upi" in lower || upiId != null -> "upi"
            Regex("\\b(card|pos)\\b").containsMatchIn(lower) -> "card"
            Regex("\\b(neft|imps|rtgs)\\b").containsMatchIn(lower) -> "bank_transfer"
            "atm" in lower || "withdrawn" in lower -> "cash"
            else -> "other"
        }

        // Validate and score.
        if (amount == null) {
            warnings += "amount_not_found"
        } else if (amount.value <= 0 || amount.value > 10_000_000_00L) {
            warnings += "amount_out_of_range"
            amount = null
        }
        if (occurred.toInstant() > receivedAt.plus(1, ChronoUnit.DAYS)) warnings += "date_in_future"
        if (occurred.toInstant() < receivedAt.minus(400, ChronoUnit.DAYS)) warnings += "date_very_old"

        val confidence = if (amount == null) 0.0 else {
            var score = 0.45 // amount + clear direction keyword
            if (template != null) score += 0.15
            if (reference != null) score += 0.1
            if (accountMask != null) score += 0.1
            if (party != null) score += 0.1
            if (dateParsed) score += 0.05
            if (bank != null) score += 0.05
            score -= 0.15 * warnings.count { it == "date_in_future" || it == "date_very_old" }
            Math.round(score.coerceIn(0.0, 1.0) * 1000) / 1000.0
        }

        return ParsedMessage(
            type = type, amount = amount, direction = direction, counterparty = party, upiId = upiId,
            accountMask = accountMask, reference = reference, occurredAt = occurred, dateWasParsed = dateParsed,
            availableBalance = balance, paymentMethod = method, bank = bank?.name, template = template,
            confidence = confidence, warnings = warnings,
        )
    }
}
