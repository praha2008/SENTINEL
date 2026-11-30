package app.sentinel.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import app.sentinel.capture.InboxScanner
import app.sentinel.core.backup.Backup
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Source
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.data.AppState
import app.sentinel.data.CaptureOutcome
import app.sentinel.data.ThemeChoice
import app.sentinel.notify.Notifier
import app.sentinel.sentinel
import app.sentinel.widget.LeftWidget
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import java.time.Instant

/** What Scan & Pay should open with (from a friend's "Pay back" button or a reminder). */
data class PayRequest(val person: Person, val amount: Paise?)

class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val ctx = app
    val repo = app.sentinel.repo
    private val profiles = app.sentinel.profiles

    val state: StateFlow<AppState?> = repo.state.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val onboarded: StateFlow<Boolean> = profiles.onboarded
    val theme: StateFlow<ThemeChoice> = profiles.theme
    val hourly: StateFlow<Boolean> = profiles.hourly
    fun setHourly(on: Boolean) = profiles.setHourly(on)

    init {
        // Keep the home-screen widget in step with every change made in the app.
        viewModelScope.launch {
            kotlinx.coroutines.flow.combine(state, theme, onboarded) { s, _, _ -> s }.collect { s ->
                if (s != null) runCatching { LeftWidget.refresh(ctx, s) }
            }
        }
    }

    /** "Add to home screen" for the widget. */
    fun addWidget() {
        if (!LeftWidget.requestPin(ctx)) say("Long-press your home screen → Widgets → SENTINEL")
    }

    /** One-off requests from notifications: open a record, a tab, a friend. */
    val openTxn = MutableStateFlow<Long?>(null)
    val openTab = MutableStateFlow<String?>(null)
    val openPerson = MutableStateFlow<Long?>(null)
    val payRequest = MutableStateFlow<PayRequest?>(null)

    /** Short messages shown at the bottom of the screen. */
    val toast = MutableStateFlow<String?>(null)
    fun say(msg: String) { toast.value = msg }

    var bank: String?
        get() = profiles.bank
        set(v) { profiles.bank = v }

    fun saveProfile(p: Profile) = profiles.save(p)
    fun finishSetup() = profiles.setOnboarded(true)
    fun setTheme(t: ThemeChoice) = profiles.setTheme(t)

    fun saveTxn(t: Txn, original: Txn?, rememberName: Boolean, done: (Long) -> Unit = {}) = viewModelScope.launch {
        val id = repo.saveTxn(t, original, rememberName)
        if (original != null) Notifier.cancel(ctx, Notifier.askId(original.id))
        done(id)
    }

    fun deleteTxn(t: Txn) = viewModelScope.launch {
        repo.deleteTxn(t.id)
        Notifier.cancel(ctx, Notifier.askId(t.id))
        say("Deleted")
    }

    fun confirm(t: Txn) = viewModelScope.launch {
        repo.confirm(t.id)
        Notifier.cancel(ctx, Notifier.askId(t.id))
    }

    fun savePerson(p: Person) = viewModelScope.launch {
        runCatching { repo.savePerson(p) }
            .onFailure { say("A friend called \"${p.name.trim()}\" already exists") }
    }

    fun deletePerson(p: Person, done: (Boolean) -> Unit) = viewModelScope.launch {
        val ok = repo.deletePerson(p.id)
        if (!ok) say("${p.name} is on some records. Delete or edit those first.")
        done(ok)
    }

    fun settleUp(p: Person, amount: Paise, theyPaidMe: Boolean, note: String? = null, source: Source = Source.SETTLE_UP) = viewModelScope.launch {
        repo.settleUp(p, amount, theyPaidMe, note, source)
        say(if (theyPaidMe) "Recorded: ${p.name} paid you back" else "Recorded: you paid ${p.name} back")
    }

    fun markReminded(p: Person) = viewModelScope.launch { repo.markReminded(p.id) }

    /** Runs a sample bank SMS through the real capture path, so people can check it works. */
    fun tryCapture(text: String, sender: String) = viewModelScope.launch {
        when (val out = repo.capture(text, sender, Source.SMS, Instant.now())) {
            is CaptureOutcome.Recorded -> {
                if (!out.txn.confirmed) Notifier.ask(ctx, out.txn, out.question)
                say(if (Notifier.canPost(ctx)) "Check your notifications" else "Read it: ${out.question}")
            }
            CaptureOutcome.Nothing -> say("That message was already handled, or isn't a payment")
        }
    }

    val inboxScan: StateFlow<Boolean> = profiles.inboxScan
    fun setInboxScan(on: Boolean) = profiles.setInboxScan(on)

    /** Runs when the app comes to the front: picks up bank SMS the live listener missed. */
    fun scanInbox() = viewModelScope.launch {
        val found = runCatching { InboxScanner.scan(ctx.sentinel) }.getOrDefault(emptyList())
        val ask = found.count { !it.confirmed }
        if (ask > 0) say(if (ask == 1) "Found 1 payment in your SMS. Is it right?" else "Found $ask payments in your SMS. Are they right?")
    }

    suspend fun exportBackup(): String = Backup.write(repo.snapshot())

    fun importBackup(text: String, done: (Boolean) -> Unit) = viewModelScope.launch {
        val ok = runCatching { repo.restore(Backup.read(text)) }
            .onFailure { say(it.message ?: "That file isn't a SENTINEL backup") }.isSuccess
        if (ok) say("Backup restored")
        done(ok)
    }

    fun resetAll() = viewModelScope.launch {
        repo.resetAll()
        say("Everything was deleted")
    }
}
