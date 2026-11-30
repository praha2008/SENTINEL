package app.sentinel.core.capture

import app.sentinel.core.model.Category
import app.sentinel.core.model.Person
import app.sentinel.core.model.Purpose

/** A preference learned when the user corrects a category, keyed like payee names. */
data class LearnedRule(val key: PayeeKey, val category: Category, val purpose: Purpose? = null, val personId: Long? = null)

data class Classification(val category: Category, val confidence: Double, val reason: String,
                          val purpose: Purpose? = null, val personId: Long? = null)

/**
 * Rule-based, explainable categoriser (port of the server's categorizer.py). First confident match wins:
 *   1. your rule for this exact UPI id / payee name (learned when you change a category)  0.98 / 0.95
 *   2. a saved friend (UPI id or name) -> Friends / Family                                   0.90
 *   3. built-in merchant dictionary                                                          0.85
 *   4. built-in keywords                                                                     0.65
 *   5. "looks like a person" (P2P UPI) -> Friends                                            0.45
 *   6. Other                                                                                 0.20
 */
object Categorizer {
    const val REVIEW_THRESHOLD = 0.6

    private val MERCHANTS = linkedMapOf(
        "swiggy" to Category.RESTAURANTS, "zomato" to Category.RESTAURANTS, "dominos" to Category.RESTAURANTS,
        "domino" to Category.RESTAURANTS, "mcdonald" to Category.RESTAURANTS, "kfc" to Category.RESTAURANTS,
        "pizza hut" to Category.RESTAURANTS, "burger king" to Category.RESTAURANTS, "hotel" to Category.RESTAURANTS,
        "restaurant" to Category.RESTAURANTS, "caterers" to Category.RESTAURANTS, "biryani" to Category.RESTAURANTS,
        "starbucks" to Category.FOOD, "chai point" to Category.FOOD, "canteen" to Category.FOOD, "cafe" to Category.FOOD,
        "bakery" to Category.FOOD, "bakes" to Category.FOOD, "juice" to Category.FOOD, "tea" to Category.FOOD,
        "sweets" to Category.FOOD, "tiffin" to Category.FOOD,
        "blinkit" to Category.GROCERIES, "zepto" to Category.GROCERIES, "bigbasket" to Category.GROCERIES,
        "dmart" to Category.GROCERIES, "instamart" to Category.GROCERIES, "jiomart" to Category.GROCERIES,
        "kirana" to Category.GROCERIES, "supermarket" to Category.GROCERIES, "stores" to Category.GROCERIES,
        "uber" to Category.TRANSPORT, "ola" to Category.TRANSPORT, "rapido" to Category.TRANSPORT,
        "irctc" to Category.TRANSPORT, "metro" to Category.TRANSPORT, "redbus" to Category.TRANSPORT,
        "makemytrip" to Category.TRANSPORT, "indigo" to Category.TRANSPORT, "petrol" to Category.TRANSPORT,
        "fuel" to Category.TRANSPORT, "fastag" to Category.TRANSPORT,
        "amazon" to Category.SHOPPING, "flipkart" to Category.SHOPPING, "myntra" to Category.SHOPPING,
        "ajio" to Category.SHOPPING, "nykaa" to Category.SHOPPING, "decathlon" to Category.SHOPPING,
        "meesho" to Category.SHOPPING, "shop" to Category.SHOPPING,
        "bookmyshow" to Category.ENTERTAINMENT, "pvr" to Category.ENTERTAINMENT, "inox" to Category.ENTERTAINMENT,
        "steam" to Category.ENTERTAINMENT,
        "netflix" to Category.SUBSCRIPTIONS, "spotify" to Category.SUBSCRIPTIONS, "hotstar" to Category.SUBSCRIPTIONS,
        "youtube" to Category.SUBSCRIPTIONS, "prime video" to Category.SUBSCRIPTIONS, "icloud" to Category.SUBSCRIPTIONS,
        "jio" to Category.BILLS, "airtel" to Category.BILLS, "vi " to Category.BILLS, "electricity" to Category.BILLS,
        "bescom" to Category.BILLS, "tneb" to Category.BILLS, "recharge" to Category.BILLS, "broadband" to Category.BILLS,
        "pharmacy" to Category.HEALTH, "apollo" to Category.HEALTH, "medplus" to Category.HEALTH, "1mg" to Category.HEALTH,
        "hospital" to Category.HEALTH, "clinic" to Category.HEALTH, "medical" to Category.HEALTH,
        "hostel" to Category.RENT, "pg " to Category.RENT, "rent" to Category.RENT,
        "college" to Category.EDUCATION, "university" to Category.EDUCATION, "udemy" to Category.EDUCATION,
        "coursera" to Category.EDUCATION, "stationery" to Category.EDUCATION, "xerox" to Category.EDUCATION,
        "books" to Category.EDUCATION, "exam fee" to Category.EDUCATION,
    )
    private val KEYWORDS = linkedMapOf(
        "food" to Category.FOOD, "snack" to Category.FOOD, "lunch" to Category.RESTAURANTS, "dinner" to Category.RESTAURANTS,
        "breakfast" to Category.FOOD, "coffee" to Category.FOOD, "grocery" to Category.GROCERIES,
        "vegetable" to Category.GROCERIES, "milk" to Category.GROCERIES, "cab" to Category.TRANSPORT,
        "auto" to Category.TRANSPORT, "bus" to Category.TRANSPORT, "train" to Category.TRANSPORT, "ticket" to Category.TRANSPORT,
        "movie" to Category.ENTERTAINMENT, "game" to Category.ENTERTAINMENT, "concert" to Category.ENTERTAINMENT,
        "subscription" to Category.SUBSCRIPTIONS, "bill" to Category.BILLS, "medicine" to Category.HEALTH,
        "doctor" to Category.HEALTH, "fees" to Category.EDUCATION, "course" to Category.EDUCATION,
        "gift" to Category.FRIENDS, "treat" to Category.FRIENDS, "birthday" to Category.FRIENDS,
    )
    private val INCOME_WORDS = listOf("salary", "stipend", "pocket money", "allowance", "scholarship")
    private val MERCHANT_WORDS = Regex(
        "(pvt|ltd|limited|store|stores|mart|enterprises|services|traders|restaurant|hotel|cafe|shop|caterers|" +
            "technologies|payments|bank|retail|foods|merchant|@paytm|@ybl\\.merchant|razorpay|billdesk)", RegexOption.IGNORE_CASE,
    )

    /** Keyword at the start of a word ("dominos" matches "domino", "steam" does not match "tea");
     *  very short keywords ("vi", "ola", "pg") must be whole words. */
    internal fun hasWord(text: String, keyword: String): Boolean {
        val kw = Regex.escape(keyword.trim())
        val end = if (keyword.trim().length <= 3) "(?![a-z0-9])" else ""
        return Regex("(?<![a-z0-9])$kw$end").containsMatchIn(text)
    }

    fun normalise(s: String?): String = (s ?: "").lowercase().replace(Regex("\\s+"), " ").trim()

    fun looksLikePerson(upi: String?, counterparty: String?): Boolean {
        if (upi == null && counterparty == null) return false
        val text = "${upi ?: ""} ${counterparty ?: ""}"
        if (MERCHANT_WORDS.containsMatchIn(text)) return false
        if (upi != null && Regex("^[a-z]+[a-z.]*\\d{0,4}@(ok(axis|sbi|hdfcbank|icici)|ybl|ibl|axl|paytm|upi|apl|naviaxis)$").matches(upi.lowercase())) return true
        return counterparty != null && Regex("[A-Za-z]+(?: [A-Za-z]+){0,2}").matches(counterparty.trim())
    }

    fun matchPerson(upi: String?, counterparty: String?, people: List<Person>): Person? {
        val u = normalise(upi)
        if (u.isNotEmpty()) people.firstOrNull { normalise(it.upiId) == u }?.let { return it }
        val cp = normalise(counterparty)
        if (cp.isEmpty()) return null
        return people.firstOrNull { val n = normalise(it.name); n == cp || (n.length >= 3 && cp.split(" ").firstOrNull() == n) }
    }

    fun classify(isCredit: Boolean, counterparty: String?, upi: String?, note: String?,
                 rules: List<LearnedRule>, people: List<Person>): Classification {
        val upiN = normalise(upi)
        val cpN = normalise(counterparty)
        val text = "$cpN $upiN ${normalise(note)}"

        rules.firstOrNull { it.key.type == PayeeKey.Type.UPI && upiN.isNotEmpty() && it.key.pattern == upiN }?.let {
            return Classification(it.category, 0.98, "Your choice for $upi", it.purpose, it.personId)
        }
        rules.firstOrNull { it.key.type == PayeeKey.Type.NAME && cpN.isNotEmpty() && it.key.pattern == cpN }?.let {
            return Classification(it.category, 0.95, "Your choice for $counterparty", it.purpose, it.personId)
        }
        matchPerson(upi, counterparty, people)?.let { p ->
            val purpose = if (p.isFamily) Purpose.FAMILY else Purpose.FRIENDS
            return if (isCredit) Classification(if (p.isFamily) Category.INCOME else Category.TRANSFER, 0.8, "Money from ${p.name}", purpose, p.id)
            else Classification(if (p.isFamily) Category.FAMILY else Category.FRIENDS, 0.9, "Payment to ${p.name}", purpose, p.id)
        }
        if (isCredit) {
            INCOME_WORDS.firstOrNull { hasWord(text, it) }?.let { return Classification(Category.INCOME, 0.75, "Keyword '$it'") }
            return Classification(Category.INCOME, 0.5, "Incoming money")
        }
        MERCHANTS.entries.firstOrNull { hasWord(text, it.key) }?.let { return Classification(it.value, 0.85, "Known shop '${it.key.trim()}'") }
        KEYWORDS.entries.firstOrNull { hasWord(text, it.key) }?.let { return Classification(it.value, 0.65, "Keyword '${it.key}'") }
        if (looksLikePerson(upi, counterparty)) return Classification(Category.FRIENDS, 0.45, "Looks like a person", Purpose.FRIENDS)
        return Classification(Category.OTHER, 0.2, "No rule matched")
    }
}
