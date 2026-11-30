package app.sentinel.data

import android.content.Context
import android.content.SharedPreferences
import app.sentinel.core.model.Profile
import app.sentinel.core.money.Paise
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.time.Instant
import java.time.ZoneId

enum class ThemeChoice { SPIDER, JARVIS }

/** The user's settings, kept in SharedPreferences (included in the phone's Google backup). */
class ProfileStore(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences("profile", Context.MODE_PRIVATE)

    private val _profile = MutableStateFlow(read())
    val profile: StateFlow<Profile> = _profile

    private val _onboarded = MutableStateFlow(prefs.getBoolean("onboarded", false))
    val onboarded: StateFlow<Boolean> = _onboarded

    private val _theme = MutableStateFlow(runCatching { ThemeChoice.valueOf(prefs.getString("theme", "SPIDER")!!) }.getOrDefault(ThemeChoice.SPIDER))
    val theme: StateFlow<ThemeChoice> = _theme

    /** Bank the user said they use (shown in setup; helps them check capture works). */
    var bank: String?
        get() = prefs.getString("bank", null)
        set(v) { prefs.edit().putString("bank", v).apply() }

    /** Opt-in: also read bank SMS from the inbox when the app opens (catches what was missed). */
    private val _inboxScan = MutableStateFlow(prefs.getBoolean("inboxScan", false))
    val inboxScan: StateFlow<Boolean> = _inboxScan
    fun setInboxScan(on: Boolean) { prefs.edit().putBoolean("inboxScan", on).apply(); _inboxScan.value = on }

    /** Newest SMS time already looked at by the inbox check (epoch ms; 0 = never). */
    var inboxScannedUpTo: Long
        get() = prefs.getLong("inboxScannedUpTo", 0)
        set(v) { prefs.edit().putLong("inboxScannedUpTo", v).apply() }

    /** Hourly "₹X left to spend" notification (daytime only). On unless turned off. */
    private val _hourly = MutableStateFlow(prefs.getBoolean("hourly", true))
    val hourly: StateFlow<Boolean> = _hourly
    fun setHourly(on: Boolean) { prefs.edit().putBoolean("hourly", on).apply(); _hourly.value = on }

    var lastHourlyAt: Long
        get() = prefs.getLong("lastHourlyAt", 0)
        set(v) { prefs.edit().putLong("lastHourlyAt", v).apply() }

    /** One-time clean-up of old inbox finds from 2.1.0, which looked back a whole month. */
    var trimmedOldInbox: Boolean
        get() = prefs.getBoolean("trimmedOldInbox", false)
        set(v) { prefs.edit().putBoolean("trimmedOldInbox", v).apply() }

    private fun read(): Profile = Profile(
        name = prefs.getString("name", "") ?: "",
        monthlyLimit = Paise(prefs.getLong("monthlyLimit", 300_000)),
        cycleStartDay = prefs.getInt("cycleStartDay", 1).coerceIn(1, 28),
        startingBalance = if (prefs.contains("startingBalance")) Paise(prefs.getLong("startingBalance", 0)) else null,
        startingBalanceAt = if (prefs.contains("startingBalanceAt")) Instant.ofEpochMilli(prefs.getLong("startingBalanceAt", 0)) else null,
        emergencyReserve = Paise(prefs.getLong("emergencyReserve", 0)),
        zone = runCatching { ZoneId.of(prefs.getString("zone", null) ?: ZoneId.systemDefault().id) }.getOrDefault(ZoneId.of("Asia/Kolkata")),
        askBeforeAdding = prefs.getBoolean("askBeforeAdding", true),
    )

    fun save(p: Profile) {
        prefs.edit().apply {
            putString("name", p.name)
            putLong("monthlyLimit", p.monthlyLimit.value)
            putInt("cycleStartDay", p.cycleStartDay)
            if (p.startingBalance != null) putLong("startingBalance", p.startingBalance!!.value) else remove("startingBalance")
            if (p.startingBalanceAt != null) putLong("startingBalanceAt", p.startingBalanceAt!!.toEpochMilli()) else remove("startingBalanceAt")
            putLong("emergencyReserve", p.emergencyReserve.value)
            putString("zone", p.zone.id)
            putBoolean("askBeforeAdding", p.askBeforeAdding)
        }.apply()
        _profile.value = p
    }

    fun setOnboarded(done: Boolean) {
        prefs.edit().putBoolean("onboarded", done).apply()
        _onboarded.value = done
    }

    fun setTheme(t: ThemeChoice) {
        prefs.edit().putString("theme", t.name).apply()
        _theme.value = t
    }

    /** Reset all: back to defaults and run setup again. Theme and how far the inbox was read are kept. */
    fun clear() {
        val theme = _theme.value
        val scannedUpTo = inboxScannedUpTo
        prefs.edit().clear().putString("theme", theme.name).putLong("inboxScannedUpTo", scannedUpTo)
            .putBoolean("trimmedOldInbox", true).apply()
        _profile.value = read()
        _onboarded.value = false
        _inboxScan.value = false
        _hourly.value = true
    }
}
