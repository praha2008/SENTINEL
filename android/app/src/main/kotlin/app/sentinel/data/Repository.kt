package app.sentinel.data

import androidx.room.withTransaction
import app.sentinel.core.Fingerprint
import app.sentinel.core.backup.Snapshot
import app.sentinel.core.budget.BudgetEngine
import app.sentinel.core.budget.Period
import app.sentinel.core.budget.Periods
import app.sentinel.core.budget.SafeToSpend
import app.sentinel.core.capture.Capture
import app.sentinel.core.capture.CaptureResult
import app.sentinel.core.capture.Categorizer
import app.sentinel.core.capture.LearnedRule
import app.sentinel.core.capture.PayeeKey
import app.sentinel.core.capture.PayeeNames
import app.sentinel.core.guide.Guide
import app.sentinel.core.guide.Reminder
import app.sentinel.core.ledger.Ledger
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.sms.SmsParser
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import java.time.Duration
import java.time.Instant
import java.time.LocalDate

/** Everything the screens show, recomputed whenever the data changes. */
data class AppState(
    val profile: Profile,
    val txns: List<Txn>,
    val people: List<Person>,
    val today: LocalDate,
    val period: Period,
    val periodTxns: List<Txn>,
    val totals: Ledger.Totals,
    val balances: Map<Long, Paise>,
    val sts: SafeToSpend,
    val cashInHand: Paise?,
    val unconfirmed: List<Txn>,
    val openDues: List<Reminder>,
    val payeeNames: Map<PayeeKey, String>,
) {
    val peopleById: Map<Long, Person> = people.associateBy { it.id }
    fun person(id: Long?) = id?.let { peopleById[it] }
}

/** Result of handling one captured message, for the notification layer. */
sealed interface CaptureOutcome {
    data class Recorded(val txn: Txn, val question: String) : CaptureOutcome
    data object Nothing : CaptureOutcome
}

class Repository(private val db: SentinelDb, val profiles: ProfileStore, private val clock: () -> Instant = Instant::now) {
    private val dao = db.dao()

    val state: Flow<AppState> = combine(dao.txns(), dao.splits(), dao.people(), dao.payeeNames(), profiles.profile) { rows, splits, people, names, profile ->
        build(profile, rows.map { it.toTxn(splits) }, people.map { it.toPerson() }, names.associate { PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern) to it.name })
    }

    fun build(profile: Profile, txns: List<Txn>, people: List<Person>, names: Map<PayeeKey, String>): AppState {
        val now = clock()
        val today = now.atZone(profile.zone).toLocalDate()
        val period = Periods.monthly(today, profile.cycleStartDay)
        val inPeriod = txns.filter { it.occurredAt.atZone(profile.zone).toLocalDate() in period }
        val balances = Ledger.personBalances(txns)
        val (_, iOwe) = Ledger.outstanding(txns)
        val cash = profile.startingBalance?.let { Ledger.cashBalance(it, profile.startingBalanceAt ?: Instant.EPOCH, txns) }
        val sts = BudgetEngine.compute(today, period, profile.monthlyLimit, Ledger.netSpending(inPeriod), cash, profile.emergencyReserve, iOwe)
        val (_, open) = Guide.reminders(balances, people, now)
        return AppState(profile, txns, people, today, period, inPeriod, Ledger.totals(inPeriod), balances, sts, cash,
            txns.filter { !it.confirmed }, open, names)
    }

    // ------------------------------------------------------------------ records
    /**
     * Saves a new or edited record. If the payee name was changed, it is remembered for that UPI id
     * (or message name) and applied to earlier records too. If the category was changed, the next
     * payments to that payee get the same category.
     */
    suspend fun saveTxn(t: Txn, original: Txn? = null, rememberName: Boolean = true): Long = db.withTransaction {
        val confirmed = t.copy(confirmed = true)
        val row = confirmed.toRow()
        val id = if (t.id == 0L) dao.insertTxn(row) else { dao.upsertTxn(row); t.id }
        dao.deleteSplits(id)
        if (t.splits.isNotEmpty()) dao.insertSplits(t.splits.map { SplitRow(id, it.personId, it.share.value) })

        if (original != null) {
            val newName = t.counterparty?.trim().orEmpty()
            if (rememberName && newName.isNotEmpty() && newName != original.counterparty?.trim()) {
                PayeeKey.of(original.upiId, original.counterparty)?.let { key ->
                    dao.upsertPayeeName(PayeeNameRow(key.type.name, key.pattern, newName))
                    if (key.type == PayeeKey.Type.UPI) dao.renameByUpi(key.pattern, newName) else dao.renameByName(key.pattern, newName)
                }
            }
            if (t.category != original.category || t.purpose != original.purpose) {
                PayeeKey.of(t.upiId, original.counterparty)?.let { key ->
                    dao.upsertRule(RuleRow(key.type.name, key.pattern, t.category.name, t.purpose.name, t.personId))
                }
            }
        }
        id
    }

    suspend fun deleteTxn(id: Long) = dao.deleteTxn(id)
    suspend fun confirm(id: Long) = dao.confirm(id)
    suspend fun txn(id: Long): Txn? = dao.txn(id)?.toTxn(dao.splitsFor(id))

    // ------------------------------------------------------------------ people
    suspend fun savePerson(p: Person): Long {
        val row = p.toRow()
        return if (p.id == 0L) dao.upsertPerson(row) else { dao.upsertPerson(row); p.id }
    }

    /** A friend can be removed only when no record mentions them (so balances never silently change). */
    suspend fun canDeletePerson(id: Long) = dao.txnCountFor(id) == 0 && dao.splitCountFor(id) == 0
    suspend fun deletePerson(id: Long): Boolean = if (canDeletePerson(id)) { dao.deletePerson(id); true } else false
    suspend fun markReminded(id: Long) = dao.markReminded(id, clock().toEpochMilli())

    /** Record a settle-up: [theyPaidMe] = they paid me back; otherwise I paid them back. */
    suspend fun settleUp(person: Person, amount: Paise, theyPaidMe: Boolean, note: String? = null, source: Source = Source.SETTLE_UP): Long =
        saveTxn(Txn(
            amount = amount, nature = if (theyPaidMe) Nature.REIMBURSEMENT else Nature.REPAYMENT, occurredAt = clock(),
            counterparty = person.name, upiId = person.upiId, category = Category.TRANSFER,
            purpose = if (person.isFamily) Purpose.FAMILY else Purpose.FRIENDS, note = note, personId = person.id, source = source,
        ))

    // ------------------------------------------------------------------ capture
    /** Handles one bank SMS / payment-app notification. Never stores the message text. */
    suspend fun capture(text: String, sender: String?, source: Source, postedAt: Instant): CaptureOutcome = db.withTransaction {
        val now = clock()
        if (dao.markSeen(SeenRow(Fingerprint.of(text), now.toEpochMilli())) == -1L) return@withTransaction CaptureOutcome.Nothing
        dao.pruneSeen(now.minus(Duration.ofDays(60)).toEpochMilli())

        val profile = profiles.profile.value
        val parsed = SmsParser.parse(text, sender, postedAt, profile.zone)
        val splits = dao.splitsNow()
        // Compare with records around the message's own time (the inbox check can find older SMS).
        val recent = dao.txnsSince(minOf(now, postedAt).minus(Duration.ofDays(3)).toEpochMilli()).map { it.toTxn(splits) }
        val names = PayeeNames(dao.payeeNamesNow().associate { PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern) to it.name })
        val rules = dao.rulesNow().map { LearnedRule(PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern), Category.valueOf(it.category), it.purpose?.let(Purpose::valueOf), it.personId) }
        val people = dao.peopleNow().map { it.toPerson() }

        val allSplits = splits
        val balances = Ledger.personBalances(dao.txnsNow().map { it.toTxn(allSplits) })
        val allowance = Paise(profile.monthlyLimit.value / 2)
        when (val r = Capture.process(parsed, recent, names, rules, people, source, balances = balances, allowanceAtLeast = allowance)) {
            is CaptureResult.New -> {
                val t = r.txn.copy(confirmed = !profile.askBeforeAdding)
                val id = dao.insertTxn(t.toRow())
                CaptureOutcome.Recorded(t.copy(id = id), r.question ?: Guide.question(t))
            }
            is CaptureResult.Failed -> { r.existing?.let { dao.deleteTxn(it.id) }; CaptureOutcome.Nothing }
            else -> CaptureOutcome.Nothing
        }
    }

    // ------------------------------------------------------------------ backup / reset
    suspend fun snapshot(): Snapshot {
        val splits = dao.splitsNow()
        return Snapshot(
            profile = profiles.profile.value,
            people = dao.peopleNow().map { it.toPerson() },
            txns = dao.txnsNow().map { it.toTxn(splits) },
            payeeNames = dao.payeeNamesNow().associate { PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern) to it.name },
            rules = dao.rulesNow().map { LearnedRule(PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern), Category.valueOf(it.category), it.purpose?.let(Purpose::valueOf), it.personId) },
        )
    }

    /** Replaces everything with the backup's contents (all or nothing). */
    suspend fun restore(s: Snapshot) {
        db.withTransaction {
            dao.clearAll()
            s.people.forEach { dao.upsertPerson(it.toRow()) }
            s.txns.forEach { t ->
                dao.upsertTxn(t.toRow())
                if (t.splits.isNotEmpty()) dao.insertSplits(t.splits.map { SplitRow(t.id, it.personId, it.share.value) })
            }
            s.payeeNames.forEach { (k, v) -> dao.upsertPayeeName(PayeeNameRow(k.type.name, k.pattern, v)) }
            s.rules.forEach { dao.upsertRule(RuleRow(it.key.type.name, it.key.pattern, it.category.name, it.purpose?.name, it.personId)) }
        }
        profiles.save(s.profile)
        profiles.setOnboarded(true)
    }

    /** Reset all data: every record, friend and remembered name. Setup runs again. */
    suspend fun resetAll() {
        dao.clearAll()
        profiles.clear()
    }

    suspend fun peopleNow() = dao.peopleNow().map { it.toPerson() }
    suspend fun stateNow(): AppState {
        val splits = dao.splitsNow()
        return build(profiles.profile.value, dao.txnsNow().map { it.toTxn(splits) }, peopleNow(),
            dao.payeeNamesNow().associate { PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern) to it.name })
    }

    /** Suggest a category for a payee the user types by hand (same rules as capture). */
    suspend fun suggestCategory(name: String?, upi: String?, isCredit: Boolean): Category {
        val rules = dao.rulesNow().map { LearnedRule(PayeeKey(PayeeKey.Type.valueOf(it.type), it.pattern), Category.valueOf(it.category), it.purpose?.let(Purpose::valueOf), it.personId) }
        return Categorizer.classify(isCredit, name, upi, null, rules, peopleNow()).category
    }
}

// ---------------------------------------------------------------------- mapping
private fun TxnRow.toTxn(allSplits: List<SplitRow>) = Txn(
    id = id, amount = Paise(amount), nature = Nature.valueOf(nature), occurredAt = Instant.ofEpochMilli(occurredAt),
    counterparty = counterparty, upiId = upiId, category = runCatching { Category.valueOf(category) }.getOrDefault(Category.OTHER),
    purpose = runCatching { Purpose.valueOf(purpose) }.getOrDefault(Purpose.ME), note = note, personId = personId,
    paidByPersonId = paidByPersonId, myShare = myShare?.let(::Paise),
    splits = allSplits.filter { it.txnId == id }.map { Split(it.personId, Paise(it.share)) },
    source = runCatching { Source.valueOf(source) }.getOrDefault(Source.MANUAL), confirmed = confirmed,
    reference = reference, accountMask = accountMask,
)

private fun Txn.toRow() = TxnRow(
    id = id, amount = amount.value, nature = nature.name, occurredAt = occurredAt.toEpochMilli(), counterparty = counterparty,
    upiId = upiId, category = category.name, purpose = purpose.name, note = note, personId = personId,
    paidByPersonId = paidByPersonId, myShare = myShare?.value, source = source.name, confirmed = confirmed,
    reference = reference, accountMask = accountMask,
)

private fun PersonRow.toPerson() = Person(id, name, upiId, phone, isFamily, remindEveryDays, lastRemindedAt?.let(Instant::ofEpochMilli))
private fun Person.toRow() = PersonRow(id, name.trim(), upiId?.trim()?.lowercase()?.ifEmpty { null }, phone?.trim()?.ifEmpty { null },
    isFamily, remindEveryDays.coerceIn(0, 30), lastRemindedAt?.toEpochMilli())
