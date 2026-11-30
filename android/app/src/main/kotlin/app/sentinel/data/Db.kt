package app.sentinel.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.Upsert
import kotlinx.coroutines.flow.Flow

/*
 * The phone's database. Amounts are INTEGER paise (exact). Times are epoch milliseconds (UTC).
 * Enum columns store the enum name. Message text is never stored: only a fingerprint (hash).
 */

@Entity(tableName = "txns", indices = [Index("occurredAt"), Index("personId"), Index("paidByPersonId"), Index("reference")])
data class TxnRow(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val amount: Long,
    val nature: String,
    val occurredAt: Long,
    val counterparty: String?,
    val upiId: String?,
    val category: String,
    val purpose: String,
    val note: String?,
    val personId: Long?,
    val paidByPersonId: Long?,
    val myShare: Long?,
    val source: String,
    val confirmed: Boolean,
    val reference: String?,
    val accountMask: String?,
)

@Entity(
    tableName = "splits", primaryKeys = ["txnId", "personId"], indices = [Index("personId")],
    foreignKeys = [
        ForeignKey(entity = TxnRow::class, parentColumns = ["id"], childColumns = ["txnId"], onDelete = ForeignKey.CASCADE),
        ForeignKey(entity = PersonRow::class, parentColumns = ["id"], childColumns = ["personId"], onDelete = ForeignKey.RESTRICT),
    ],
)
data class SplitRow(val txnId: Long, val personId: Long, val share: Long)

@Entity(tableName = "people", indices = [Index(value = ["name"], unique = true)])
data class PersonRow(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val name: String,
    val upiId: String?,
    val phone: String?,
    val isFamily: Boolean,
    val remindEveryDays: Int,
    val lastRemindedAt: Long?,
)

/** Names the user gave payees (by UPI id or by message name). */
@Entity(tableName = "payee_names", primaryKeys = ["type", "pattern"])
data class PayeeNameRow(val type: String, val pattern: String, val name: String)

/** Category/purpose the user chose for a payee, applied to that payee's next payments. */
@Entity(tableName = "rules", primaryKeys = ["type", "pattern"])
data class RuleRow(val type: String, val pattern: String, val category: String, val purpose: String?, val personId: Long?)

/** Fingerprints of messages already handled, so a re-posted notification is ignored. */
@Entity(tableName = "seen_messages")
data class SeenRow(@PrimaryKey val fingerprint: String, val at: Long)

@Dao
interface SentinelDao {
    @Query("SELECT * FROM txns ORDER BY occurredAt DESC, id DESC") fun txns(): Flow<List<TxnRow>>
    @Query("SELECT * FROM txns ORDER BY occurredAt DESC, id DESC") suspend fun txnsNow(): List<TxnRow>
    @Query("SELECT * FROM txns WHERE occurredAt >= :since ORDER BY occurredAt DESC") suspend fun txnsSince(since: Long): List<TxnRow>
    @Query("SELECT * FROM txns WHERE id = :id") suspend fun txn(id: Long): TxnRow?
    @Query("SELECT * FROM splits") fun splits(): Flow<List<SplitRow>>
    @Query("SELECT * FROM splits") suspend fun splitsNow(): List<SplitRow>
    @Query("SELECT * FROM splits WHERE txnId = :txnId") suspend fun splitsFor(txnId: Long): List<SplitRow>

    @Insert suspend fun insertTxn(t: TxnRow): Long
    @Upsert suspend fun upsertTxn(t: TxnRow): Long
    @Query("DELETE FROM txns WHERE id = :id") suspend fun deleteTxn(id: Long)
    @Query("DELETE FROM splits WHERE txnId = :txnId") suspend fun deleteSplits(txnId: Long)
    @Insert suspend fun insertSplits(s: List<SplitRow>)
    @Query("UPDATE txns SET confirmed = 1 WHERE id = :id") suspend fun confirm(id: Long)
    @Query("UPDATE txns SET counterparty = :name WHERE lower(upiId) = :upi") suspend fun renameByUpi(upi: String, name: String)
    @Query("UPDATE txns SET counterparty = :name WHERE upiId IS NULL AND lower(counterparty) = :old") suspend fun renameByName(old: String, name: String)

    @Query("SELECT * FROM people ORDER BY name COLLATE NOCASE") fun people(): Flow<List<PersonRow>>
    @Query("SELECT * FROM people ORDER BY name COLLATE NOCASE") suspend fun peopleNow(): List<PersonRow>
    @Upsert suspend fun upsertPerson(p: PersonRow): Long
    @Query("DELETE FROM people WHERE id = :id") suspend fun deletePerson(id: Long)
    @Query("UPDATE people SET lastRemindedAt = :at WHERE id = :id") suspend fun markReminded(id: Long, at: Long)
    @Query("SELECT COUNT(*) FROM txns WHERE personId = :id OR paidByPersonId = :id") suspend fun txnCountFor(id: Long): Int
    @Query("SELECT COUNT(*) FROM splits WHERE personId = :id") suspend fun splitCountFor(id: Long): Int

    @Query("SELECT * FROM payee_names") fun payeeNames(): Flow<List<PayeeNameRow>>
    @Query("SELECT * FROM payee_names") suspend fun payeeNamesNow(): List<PayeeNameRow>
    @Upsert suspend fun upsertPayeeName(n: PayeeNameRow)
    @Query("SELECT * FROM rules") suspend fun rulesNow(): List<RuleRow>
    @Upsert suspend fun upsertRule(r: RuleRow)

    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun markSeen(s: SeenRow): Long
    @Query("DELETE FROM seen_messages WHERE at < :before") suspend fun pruneSeen(before: Long)

    @Query("DELETE FROM splits") suspend fun clearSplits()
    @Query("DELETE FROM txns") suspend fun clearTxns()
    @Query("DELETE FROM people") suspend fun clearPeople()
    @Query("DELETE FROM payee_names") suspend fun clearNames()
    @Query("DELETE FROM rules") suspend fun clearRules()
    @Query("DELETE FROM seen_messages") suspend fun clearSeen()

    /**
     * Removes every record, friend and remembered name. The list of SMS already handled is kept on
     * purpose, so a reset never brings back questions you already answered.
     */
    @Transaction
    suspend fun clearAll() {
        clearSplits(); clearTxns(); clearPeople(); clearNames(); clearRules()
    }
}

@Database(entities = [TxnRow::class, SplitRow::class, PersonRow::class, PayeeNameRow::class, RuleRow::class, SeenRow::class],
    version = 1, exportSchema = true)
abstract class SentinelDb : RoomDatabase() {
    abstract fun dao(): SentinelDao

    companion object {
        fun open(context: Context): SentinelDb =
            Room.databaseBuilder(context, SentinelDb::class.java, "sentinel.db").build()
    }
}
