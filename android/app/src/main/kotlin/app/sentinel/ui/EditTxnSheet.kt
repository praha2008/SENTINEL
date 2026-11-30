package app.sentinel.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import app.sentinel.core.capture.PayeeKey
import app.sentinel.core.guide.Guide
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.data.AppState
import app.sentinel.ui.theme.LocalSkin
import kotlinx.coroutines.delay
import java.time.Instant
import java.time.ZoneOffset

/** The order and wording of record types in the editor. */
private val KINDS = listOf(
    Nature.EXPENSE to "Spent",
    Nature.RECEIVED to "Got money",
    Nature.INCOME to "Allowance / salary",
    Nature.REFUND to "Refund",
    Nature.LOAN_GIVEN to "Lent a friend",
    Nature.BORROWED to "Borrowed",
    Nature.REPAYMENT to "Paid a friend back",
    Nature.REIMBURSEMENT to "Friend paid me back",
    Nature.TRANSFER_OUT to "To my other account",
    Nature.TRANSFER_IN to "From my other account",
)

/** What each type does to your month, in one line. */
private fun kindHint(n: Nature): String? = when (n) {
    Nature.EXPENSE -> "Counts against your monthly limit."
    Nature.RECEIVED -> "Adds back to what you can spend this month."
    Nature.INCOME -> "Your limit already plans for this, so it doesn't change it."
    Nature.REFUND -> "Takes this off your spending."
    Nature.LOAN_GIVEN -> "Not spending: they owe you this."
    Nature.BORROWED -> "Not income: you owe them this."
    Nature.REPAYMENT, Nature.REIMBURSEMENT -> "Settles money between you and a friend. Not spending."
    Nature.TRANSFER_OUT, Nature.TRANSFER_IN -> "Your own money moving between accounts. Not counted."
}

private fun sourceLabel(s: Source) = when (s) {
    Source.SMS -> "bank SMS"
    Source.NOTIFICATION -> "payment app alert"
    Source.SCAN_PAY -> "Scan & Pay"
    Source.SETTLE_UP -> "settle up"
    Source.MANUAL -> "added by you"
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun EditTxnSheet(vm: AppViewModel, s: AppState, target: EditTarget, onDismiss: () -> Unit) {
    val skin = LocalSkin.current
    val burst = LocalBurst.current
    val zone = s.profile.zone
    val original = target.txn
    val init = original ?: target.draft ?: Txn(amount = Paise.ZERO, nature = Nature.EXPENSE, occurredAt = Instant.now())

    var amount by remember { mutableStateOf(if (init.amount.isPositive) init.amount.editable() else "") }
    var nature by remember { mutableStateOf(init.nature) }
    var name by remember { mutableStateOf(init.counterparty.orEmpty()) }
    var category by remember { mutableStateOf(init.category) }
    var categoryTouched by remember { mutableStateOf(original != null) }
    var purpose by remember { mutableStateOf(init.purpose) }
    var note by remember { mutableStateOf(init.note.orEmpty()) }
    var personId by remember { mutableStateOf(init.personId) }
    var paidBy by remember { mutableStateOf(init.paidByPersonId) }
    var splitWith by remember { mutableStateOf(init.splits.map { it.personId }.toSet()) }
    var date by remember { mutableStateOf(init.occurredAt.atZone(zone).toLocalDate()) }
    val time = remember { init.occurredAt.atZone(zone).toLocalTime() }
    var rememberName by remember { mutableStateOf(true) }
    var showDate by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    // New records: guess the category from the name, using the same rules as automatic capture.
    LaunchedEffect(name, nature) {
        if (categoryTouched || original != null) return@LaunchedEffect
        delay(250)
        category = vm.repo.suggestCategory(name.ifBlank { null }, null, !nature.isDebit)
            .let { if (nature == Nature.EXPENSE && (it == Category.INCOME || it == Category.TRANSFER)) Category.OTHER else it }
    }

    val isExpense = nature == Nature.EXPENSE
    val parsed = parseAmount(amount)

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = skin.card) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).imePadding().navigationBarsPadding().padding(horizontal = 20.dp)) {
            Text(
                when {
                    original == null -> "Add a record"
                    !original.confirmed -> Guide.question(original)
                    else -> "Edit record"
                },
                style = MaterialTheme.typography.titleLarge,
            )
            if (original != null) {
                val bits = listOfNotNull("From ${sourceLabel(original.source)}", original.accountMask?.let { "A/c *$it" },
                    original.upiId, original.reference?.let { "ref $it" })
                Text(bits.joinToString(" · "), color = skin.muted, style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.height(12.dp))

            AmountField(amount, { amount = it; error = null }, "Amount")
            Spacer(Modifier.height(10.dp))

            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                KINDS.forEach { (n, label) -> FilterChip(selected = nature == n, onClick = { nature = n; error = null }, label = { Text(label) }) }
            }
            kindHint(nature)?.let { Text(it, color = skin.muted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 4.dp)) }
            Spacer(Modifier.height(8.dp))

            OutlinedTextField(name, { name = it }, label = { Text(if (nature.isDebit) "Paid to (shop or person)" else "From") },
                singleLine = true, keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words),
                modifier = Modifier.fillMaxWidth())

            if (original != null && name.isNotBlank() && name.trim() != original.counterparty?.trim() &&
                PayeeKey.of(original.upiId, original.counterparty) != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(rememberName, { rememberName = it })
                    Text("Always call ${original.upiId ?: original.counterparty} \"${name.trim()}\"", style = MaterialTheme.typography.bodyMedium)
                }
            }

            if (isExpense || nature == Nature.REFUND) {
                SectionTitle("Category")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Category.spendable.forEach { c ->
                        FilterChip(selected = category == c, onClick = { category = c; categoryTouched = true }, label = { Text("${c.emoji} ${c.label}") })
                    }
                }
            }

            if (nature.involvesPerson) {
                SectionTitle("Which friend?")
                if (s.people.isEmpty()) Text("Add the friend in the Friends tab first.", color = skin.warn)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    s.people.forEach { p -> FilterChip(selected = personId == p.id, onClick = { personId = p.id; error = null }, label = { Text(p.name) }) }
                }
            }

            if (isExpense) {
                SectionTitle("Who was it for?")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Purpose.entries.forEach { p -> FilterChip(selected = purpose == p, onClick = { purpose = p }, label = { Text(p.label) }) }
                }
                if (s.people.isNotEmpty()) {
                    SectionTitle("Split equally with")
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        s.people.forEach { p ->
                            FilterChip(selected = p.id in splitWith, enabled = paidBy == null,
                                onClick = { splitWith = if (p.id in splitWith) splitWith - p.id else splitWith + p.id },
                                label = { Text(p.name) })
                        }
                    }
                    if (splitWith.isNotEmpty() && parsed != null) {
                        val parts = parsed.splitEvenly(splitWith.size + 1)
                        Text("Your share ${money(parts[0])}. ${splitWith.size} friend(s) owe you ${money(parsed - parts[0])}.",
                            color = skin.muted, style = MaterialTheme.typography.bodySmall)
                    }
                    SectionTitle("A friend paid for me")
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        s.people.forEach { p ->
                            FilterChip(selected = paidBy == p.id,
                                onClick = { paidBy = if (paidBy == p.id) null else p.id; if (paidBy != null) splitWith = emptySet() },
                                label = { Text(p.name) })
                        }
                    }
                    paidBy?.let { id -> Text("You'll owe ${s.peopleById[id]?.name} this amount.", color = skin.muted, style = MaterialTheme.typography.bodySmall) }
                }
            }

            Spacer(Modifier.height(8.dp))
            OutlinedTextField(note, { note = it }, label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = { showDate = true }) {
                Icon(Icons.Rounded.CalendarMonth, null)
                Text("  ${dayLabel(date, s.today)}")
            }

            error?.let { Text(it, color = skin.bad, modifier = Modifier.padding(top = 8.dp)) }
            Spacer(Modifier.height(16.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (original != null) {
                    TextButton(onClick = { confirmDelete = true }) {
                        Icon(Icons.Rounded.Delete, null, tint = skin.bad); Text(" Delete", color = skin.bad)
                    }
                }
                Spacer(Modifier.weight(1f))
                TextButton(onClick = onDismiss) { Text("Cancel") }
                Button(onClick = {
                    val amt = parsed ?: run { error = "Enter the amount, like 250 or 99.50"; return@Button }
                    if (nature.involvesPerson && personId == null) { error = "Pick the friend"; return@Button }
                    val person = if (nature.involvesPerson) s.peopleById[personId] else null
                    val split: List<Split>
                    var myShare: Paise? = null
                    if (isExpense && paidBy == null && splitWith.isNotEmpty()) {
                        val unchanged = original != null && amt == original.amount && splitWith == original.splits.map { it.personId }.toSet()
                        if (unchanged) { split = original!!.splits; myShare = original.myShare } else {
                            val parts = amt.splitEvenly(splitWith.size + 1)
                            split = splitWith.toList().mapIndexed { i, id -> Split(id, parts[i + 1]) }
                            myShare = parts[0]
                        }
                    } else {
                        split = emptyList()
                        if (isExpense && original != null && original.splits.isEmpty() && amt == original.amount) myShare = original.myShare
                    }
                    val t = init.copy(
                        id = original?.id ?: 0,
                        amount = amt,
                        nature = nature,
                        occurredAt = date.atTime(time).atZone(zone).toInstant(),
                        counterparty = name.trim().ifEmpty { person?.name },
                        category = when {
                            isExpense || nature == Nature.REFUND -> category
                            nature == Nature.INCOME || nature == Nature.RECEIVED -> Category.INCOME
                            else -> Category.TRANSFER
                        },
                        purpose = when {
                            isExpense -> purpose
                            person?.isFamily == true -> Purpose.FAMILY
                            person != null -> Purpose.FRIENDS
                            else -> Purpose.ME
                        },
                        note = note.trim().ifEmpty { null },
                        personId = if (nature.involvesPerson) personId else if (isExpense) init.personId else null,
                        paidByPersonId = if (isExpense) paidBy else null,
                        myShare = myShare,
                        splits = split,
                        confirmed = true,
                    )
                    vm.saveTxn(t, original, rememberName) { onDismiss(); burst.fire() }
                }) { Text(if (original != null && !original.confirmed) "Yes, save" else "Save") }
            }
            Spacer(Modifier.height(24.dp))
        }
    }

    if (showDate) {
        val st = rememberDatePickerState(initialSelectedDateMillis = date.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli())
        DatePickerDialog(
            onDismissRequest = { showDate = false },
            confirmButton = {
                TextButton(onClick = {
                    st.selectedDateMillis?.let { date = Instant.ofEpochMilli(it).atZone(ZoneOffset.UTC).toLocalDate() }
                    showDate = false
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { showDate = false }) { Text("Cancel") } },
        ) { DatePicker(st) }
    }

    if (confirmDelete && original != null) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Delete this record?") },
            text = { Text("${money(original.amount)}${original.counterparty?.let { " · $it" } ?: ""} will be removed. This can't be undone.") },
            confirmButton = { TextButton(onClick = { vm.deleteTxn(original); confirmDelete = false; onDismiss() }) { Text("Delete", color = skin.bad) } },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Keep") } },
        )
    }
}
