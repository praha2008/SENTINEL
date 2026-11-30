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

    /** Reset all: back to defaults and run setup again. Theme is kept. */
    fun clear() {
        val theme = _theme.value
        prefs.edit().clear().putString("theme", theme.name).apply()
        _profile.value = read()
        _onboarded.value = false
    }
}
