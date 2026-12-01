package app.sentinel.core.upi

import app.sentinel.core.money.Paise
import java.net.URLDecoder
import java.net.URLEncoder

/**
 * UPI QR codes and payment links (NPCI "upi://pay" deep-link format).
 *
 * SENTINEL never moves money itself. Scan & Pay reads the QR, shows what the payment does to
 * your month, then opens a UPI app (GPay, Navi, PhonePe...) with the details filled in. You
 * approve the payment with your UPI PIN inside that app.
 */
data class UpiTarget(
    val vpa: String,             // pa: payee address, e.g. geetham.rest@okicici
    val name: String? = null,    // pn: payee name
    val amount: Paise? = null,   // am: fixed amount (merchant QRs sometimes include it)
    val note: String? = null,    // tn: transaction note
    val merchantCode: String? = null, // mc: present on merchant QRs
) {
    val isMerchant get() = !merchantCode.isNullOrBlank() && merchantCode != "0000"
}

object Upi {
    private val VPA = Regex("^[a-zA-Z0-9.\\-_]{2,256}@[a-zA-Z][a-zA-Z0-9.\\-]{1,64}$")

    fun isValidVpa(s: String) = VPA.matches(s.trim())

    /**
     * UPI links only take a UPI id, not a phone number. "98765 43210@upi" is the UPI id NPCI's
     * BHIM gives every number registered on it, and many apps resolve it, so it is the best
     * direct link for paying a mobile number. The UPI app shows the registered name before the
     * PIN, and the screen offers "copy number and open the app" when the app can't find it.
     */
    fun phoneVpa(tenDigits: String): String {
        require(tenDigits.length == 10 && tenDigits.all(Char::isDigit)) { "Need a 10-digit mobile number" }
        return "$tenDigits@upi"
    }

    /** Reads a scanned QR. Accepts "upi://pay?..." (any case) or a bare UPI id. Null if it isn't UPI. */
    fun parse(raw: String): UpiTarget? {
        val text = raw.trim()
        if (isValidVpa(text)) return UpiTarget(text.lowercase())
        if (!text.lowercase().startsWith("upi://pay")) return null
        val query = text.substringAfter('?', "")
        val params = query.split('&').mapNotNull { kv ->
            val k = kv.substringBefore('=').lowercase()
            val v = kv.substringAfter('=', "")
            if (k.isEmpty()) null else k to runCatching { URLDecoder.decode(v, "UTF-8") }.getOrDefault(v)
        }.toMap()
        val pa = params["pa"]?.trim() ?: return null
        if (!isValidVpa(pa)) return null
        val am = params["am"]?.let { Paise.parse(it) }?.takeIf { it.isPositive }
        return UpiTarget(
            vpa = pa.lowercase(),
            name = params["pn"]?.trim()?.takeIf { it.isNotEmpty() },
            amount = am,
            note = params["tn"]?.trim()?.takeIf { it.isNotEmpty() },
            merchantCode = params["mc"]?.trim(),
        )
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8").replace("+", "%20")

    /** Standard UPI payment link; every UPI app on the phone can open it. */
    fun payUri(t: UpiTarget, amount: Paise, note: String? = null): String = buildString {
        append("upi://pay?pa=").append(enc(t.vpa))
        t.name?.let { append("&pn=").append(enc(it)) }
        t.merchantCode?.takeIf { it.isNotBlank() }?.let { append("&mc=").append(enc(it)) }
        append("&am=").append(amount.toPlain())
        append("&cu=INR")
        (note ?: t.note)?.takeIf { it.isNotBlank() }?.let { append("&tn=").append(enc(it.take(50))) }
    }

    /** Package names of common UPI apps, for "Pay with GPay / Navi" buttons. */
    val APPS = linkedMapOf(
        "Google Pay" to "com.google.android.apps.nbu.paisa.user",
        "Navi" to "com.naviapp",
        "PhonePe" to "com.phonepe.app",
        "Paytm" to "net.one97.paytm",
        "BHIM" to "in.org.npci.upiapp",
    )
}
