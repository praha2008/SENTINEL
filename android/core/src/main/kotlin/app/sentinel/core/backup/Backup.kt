package app.sentinel.core.backup

import app.sentinel.core.capture.LearnedRule
import app.sentinel.core.capture.PayeeKey
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Profile
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.time.Instant
import java.time.ZoneId

/**
 * Everything the app knows, as one readable JSON file. The user saves it wherever they like
 * (cloud storage, email or a computer) and can restore it on a new phone.
 * Amounts are decimal strings ("180.00") so the file is readable and exact.
 */
data class Snapshot(
    val profile: Profile,
    val people: List<Person>,
    val txns: List<Txn>,
    val payeeNames: Map<PayeeKey, String>,
    val rules: List<LearnedRule>,
)

object Backup {
    const val FORMAT = "sentinel-backup"
    const val VERSION = 1

    private val json = Json { prettyPrint = true; ignoreUnknownKeys = true; encodeDefaults = true }

    @Serializable private data class FileV1(
        val format: String = FORMAT, val version: Int = VERSION, val exportedAt: String,
        val profile: ProfileDto, val people: List<PersonDto>, val transactions: List<TxnDto>,
        val payeeNames: List<NameDto> = emptyList(), val rules: List<RuleDto> = emptyList(),
    )
    @Serializable private data class ProfileDto(
        val name: String, val monthlyLimit: String, val cycleStartDay: Int, val startingBalance: String? = null,
        val startingBalanceAt: String? = null, val emergencyReserve: String = "0.00", val zone: String = "Asia/Kolkata",
        val askBeforeAdding: Boolean = true,
    )
    @Serializable private data class PersonDto(
        val id: Long, val name: String, val upiId: String? = null, val phone: String? = null, val isFamily: Boolean = false,
        val remindEveryDays: Int = 3, val lastRemindedAt: String? = null,
    )
    @Serializable private data class SplitDto(val personId: Long, val share: String)
    @Serializable private data class TxnDto(
        val id: Long, val amount: String, val nature: String, val occurredAt: String, val counterparty: String? = null,
        val upiId: String? = null, val category: String = "OTHER", val purpose: String = "ME", val note: String? = null,
        val personId: Long? = null, val paidByPersonId: Long? = null, val myShare: String? = null,
        val splits: List<SplitDto> = emptyList(), val source: String = "MANUAL", val confirmed: Boolean = true,
        val reference: String? = null, val accountMask: String? = null,
    )
    @Serializable private data class NameDto(val type: String, val pattern: String, val name: String)
    @Serializable private data class RuleDto(val type: String, val pattern: String, val category: String,
                                             val purpose: String? = null, val personId: Long? = null)

    class InvalidBackup(msg: String) : Exception(msg)

    private fun money(s: String) = Paise.parse(s) ?: throw InvalidBackup("Bad amount '$s'")
    private inline fun <reified E : Enum<E>> enumOf(s: String): E =
        runCatching { enumValueOf<E>(s) }.getOrElse { throw InvalidBackup("Unknown value '$s'") }

    fun write(s: Snapshot, now: Instant = Instant.now()): String = json.encodeToString(FileV1.serializer(), FileV1(
        exportedAt = now.toString(),
        profile = s.profile.run { ProfileDto(name, monthlyLimit.toPlain(), cycleStartDay, startingBalance?.toPlain(),
            startingBalanceAt?.toString(), emergencyReserve.toPlain(), zone.id, askBeforeAdding) },
        people = s.people.map { PersonDto(it.id, it.name, it.upiId, it.phone, it.isFamily, it.remindEveryDays, it.lastRemindedAt?.toString()) },
        transactions = s.txns.map { t ->
            TxnDto(t.id, t.amount.toPlain(), t.nature.name, t.occurredAt.toString(), t.counterparty, t.upiId, t.category.name,
                t.purpose.name, t.note, t.personId, t.paidByPersonId, t.myShare?.toPlain(),
                t.splits.map { SplitDto(it.personId, it.share.toPlain()) }, t.source.name, t.confirmed, t.reference, t.accountMask)
        },
        payeeNames = s.payeeNames.map { (k, v) -> NameDto(k.type.name, k.pattern, v) },
        rules = s.rules.map { RuleDto(it.key.type.name, it.key.pattern, it.category.name, it.purpose?.name, it.personId) },
    ))

    /** Reads a backup file. Throws [InvalidBackup] with a readable reason instead of half-restoring. */
    fun read(text: String): Snapshot {
        val f = try { json.decodeFromString(FileV1.serializer(), text) } catch (e: Exception) {
            throw InvalidBackup("This isn't a SENTINEL backup file")
        }
        if (f.format != FORMAT) throw InvalidBackup("This isn't a SENTINEL backup file")
        if (f.version > VERSION) throw InvalidBackup("This backup is from a newer version of SENTINEL. Update the app first.")
        val p = f.profile
        val profile = Profile(
            name = p.name, monthlyLimit = money(p.monthlyLimit), cycleStartDay = p.cycleStartDay.coerceIn(1, 28),
            startingBalance = p.startingBalance?.let(::money), startingBalanceAt = p.startingBalanceAt?.let(Instant::parse),
            emergencyReserve = money(p.emergencyReserve), zone = runCatching { ZoneId.of(p.zone) }.getOrDefault(ZoneId.of("Asia/Kolkata")),
            askBeforeAdding = p.askBeforeAdding,
        )
        val ids = f.people.map { it.id }.toSet()
        fun person(id: Long?) = id?.also { if (it !in ids) throw InvalidBackup("A record points to a missing friend") }
        return Snapshot(
            profile = profile,
            people = f.people.map { Person(it.id, it.name, it.upiId, it.phone, it.isFamily, it.remindEveryDays.coerceIn(0, 30), it.lastRemindedAt?.let(Instant::parse)) },
            txns = f.transactions.map { t ->
                Txn(t.id, money(t.amount), enumOf<Nature>(t.nature), Instant.parse(t.occurredAt), t.counterparty, t.upiId,
                    enumOf<Category>(t.category), enumOf<Purpose>(t.purpose), t.note, person(t.personId), person(t.paidByPersonId),
                    t.myShare?.let(::money), t.splits.map { Split(person(it.personId)!!, money(it.share)) },
                    enumOf<Source>(t.source), t.confirmed, t.reference, t.accountMask)
            },
            payeeNames = f.payeeNames.associate { PayeeKey(enumOf(it.type), it.pattern) to it.name },
            rules = f.rules.map { LearnedRule(PayeeKey(enumOf(it.type), it.pattern), enumOf(it.category), it.purpose?.let { p -> enumOf<Purpose>(p) }, person(it.personId)) },
        )
    }
}
