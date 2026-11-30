package app.sentinel.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.PersonAdd
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Split
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.upi.Upi
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import java.time.Instant

@Composable
fun FriendsScreen(vm: AppViewModel, s: AppState, openPerson: (Long) -> Unit) {
    val skin = LocalSkin.current
    var adding by remember { mutableStateOf(false) }
    val owedToMe = s.balances.values.filter { it.isPositive }.fold(Paise.ZERO, Paise::plus)
    val iOwe = s.balances.values.filter { it.isNegative }.fold(Paise.ZERO) { a, b -> a - b }
    val sorted = remember(s) { s.people.sortedWith(compareBy({ (s.balances[it.id] ?: Paise.ZERO).isZero }, { it.name.lowercase() })) }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                Text("Friends & splits", style = MaterialTheme.typography.headlineMedium)
                Spacer(Modifier.height(8.dp))
                Panel {
                    StatLine("Friends owe you", money(owedToMe), color = skin.good, strong = true)
                    StatLine("You owe friends", money(iOwe), color = if (iOwe.isPositive) skin.bad else skin.text, strong = true)
                    Text("To split a bill, open the spend and pick \"Split equally with\".", color = skin.muted,
                        style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp))
                }
            }
            if (s.people.isEmpty()) item {
                Panel { Text("No friends added yet. Add the people you split bills with or lend money to.", color = skin.muted) }
            }
            items(sorted, key = { it.id }) { p ->
                val b = s.balances[p.id] ?: Paise.ZERO
                Panel(Modifier.clip(RoundedCornerShape(20.dp)).clickable { openPerson(p.id) }) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Avatar(p.name)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(p.name, style = MaterialTheme.typography.titleMedium)
                            Text(listOfNotNull(if (p.isFamily) "Family" else null, p.upiId).joinToString(" · ").ifEmpty { "No UPI id" },
                                color = skin.muted, style = MaterialTheme.typography.bodySmall)
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            when {
                                b.isPositive -> { Text(money(b), style = Figures, color = skin.good); Text("owes you", color = skin.muted, style = MaterialTheme.typography.bodySmall) }
                                b.isNegative -> { Text(money(-b), style = Figures, color = skin.bad); Text("you owe", color = skin.muted, style = MaterialTheme.typography.bodySmall) }
                                else -> Text("settled", color = skin.muted)
                            }
                        }
                    }
                }
            }
        }
        ExtendedFloatingActionButton(
            onClick = { adding = true }, icon = { Icon(Icons.Rounded.PersonAdd, null) }, text = { Text("Add friend") },
            containerColor = skin.accent, contentColor = MaterialTheme.colorScheme.onPrimary,
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }
    if (adding) PersonDialog(null, onDismiss = { adding = false }) { vm.savePerson(it); adding = false }
}

@Composable
fun Avatar(name: String, size: Int = 42) {
    val skin = LocalSkin.current
    Box(Modifier.size(size.dp).clip(CircleShape).background(skin.accent.copy(alpha = 0.18f)), contentAlignment = Alignment.Center) {
        Text(name.trim().take(1).uppercase(), color = skin.accent, fontSize = (size / 2.4).sp, style = MaterialTheme.typography.titleMedium)
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun PersonDialog(initial: Person?, onDismiss: () -> Unit, onSave: (Person) -> Unit) {
    var name by remember { mutableStateOf(initial?.name.orEmpty()) }
    var upi by remember { mutableStateOf(initial?.upiId.orEmpty()) }
    var phone by remember { mutableStateOf(initial?.phone.orEmpty()) }
    var family by remember { mutableStateOf(initial?.isFamily ?: false) }
    var every by remember { mutableStateOf(initial?.remindEveryDays ?: 3) }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(if (initial == null) "Add friend" else "Edit ${initial.name}") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                OutlinedTextField(name, { name = it; error = null }, label = { Text("Name") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words))
                OutlinedTextField(upi, { upi = it.trim(); error = null }, label = { Text("UPI id (optional)") }, singleLine = true,
                    placeholder = { Text("name@okaxis") }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
                OutlinedTextField(phone, { phone = it.filter { c -> c.isDigit() || c == '+' } }, label = { Text("Phone (for WhatsApp reminders)") },
                    singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone))
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                    Text("Family", modifier = Modifier.weight(1f)); Switch(family, { family = it })
                }
                Text("Remind me about money between us", style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 8.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf(0 to "Never", 1 to "Daily", 3 to "Every 3 days", 7 to "Weekly").forEach { (d, l) ->
                        FilterChip(selected = every == d, onClick = { every = d }, label = { Text(l) })
                    }
                }
                error?.let { Text(it, color = LocalSkin.current.bad) }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                when {
                    name.isBlank() -> error = "Enter a name"
                    upi.isNotBlank() && !Upi.isValidVpa(upi) -> error = "That UPI id doesn't look right (like name@okaxis)"
                    else -> onSave((initial ?: Person(name = "")).copy(name = name.trim(), upiId = upi.ifBlank { null },
                        phone = phone.ifBlank { null }, isFamily = family, remindEveryDays = every))
                }
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/** Asks for an amount (and an optional note). */
@Composable
fun AmountDialog(title: String, initial: Paise?, confirm: String, onDismiss: () -> Unit, onConfirm: (Paise, String?) -> Unit) {
    var amount by remember { mutableStateOf(initial?.editable().orEmpty()) }
    var note by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column {
                AmountField(amount, { amount = it }, "Amount")
                OutlinedTextField(note, { note = it }, label = { Text("Note (optional)") }, singleLine = true)
            }
        },
        confirmButton = {
            TextButton(enabled = parseAmount(amount) != null, onClick = { onConfirm(parseAmount(amount)!!, note.trim().ifEmpty { null }) }) { Text(confirm) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

private enum class Ask { PAID_BACK, GOT_BACK, LENT, BORROWED }

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun FriendSheet(vm: AppViewModel, s: AppState, p: Person, onDismiss: () -> Unit, onEdit: (EditTarget) -> Unit, onPay: (Paise?) -> Unit) {
    val skin = LocalSkin.current
    val ctx = LocalContext.current
    val b = s.balances[p.id] ?: Paise.ZERO
    var ask by remember { mutableStateOf<Ask?>(null) }
    var editing by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    val records = remember(s, p.id) {
        s.txns.filter { t -> t.personId == p.id || t.paidByPersonId == p.id || t.splits.any { it.personId == p.id } }.take(15)
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = skin.card) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).navigationBarsPadding().padding(horizontal = 20.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Avatar(p.name, 52)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(p.name, style = MaterialTheme.typography.titleLarge)
                    Text(listOfNotNull(p.upiId, p.phone).joinToString(" · ").ifEmpty { "No UPI id or phone" }, color = skin.muted,
                        style = MaterialTheme.typography.bodySmall)
                }
                TextButton(onClick = { editing = true }) { Text("Edit") }
            }
            Spacer(Modifier.height(12.dp))
            Panel(glow = when { b.isNegative -> skin.bad; b.isPositive -> skin.good; else -> null }) {
                Text(when {
                    b.isNegative -> "You owe ${p.name} ${money(-b)}"
                    b.isPositive -> "${p.name} owes you ${money(b)}"
                    else -> "You're all settled"
                }, style = MaterialTheme.typography.titleMedium)
            }
            Spacer(Modifier.height(12.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (b.isNegative) {
                    Button(onClick = { onPay(-b) }) { Text("Pay back ${money(-b)}") }
                    OutlinedButton(onClick = { ask = Ask.PAID_BACK }) { Text("I paid back (cash)") }
                }
                if (b.isPositive) {
                    Button(onClick = {
                        val text = "Hi ${p.name}, just a reminder about the ${money(b)} from earlier. Thanks!"
                        val digits = p.phone?.filter { it.isDigit() }?.let { if (it.length == 10) "91$it" else it }
                        val intent = if (digits != null) Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/$digits?text=${Uri.encode(text)}"))
                        else Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), "Remind ${p.name}")
                        runCatching { ctx.startActivity(intent) }.onFailure { vm.say("No app found to send the reminder") }
                        vm.markReminded(p)
                    }) { Text("Remind on WhatsApp") }
                    OutlinedButton(onClick = { ask = Ask.GOT_BACK }) { Text("They paid me back") }
                }
                OutlinedButton(onClick = { ask = Ask.LENT }) { Text("I lent money") }
                OutlinedButton(onClick = { ask = Ask.BORROWED }) { Text("I borrowed") }
                OutlinedButton(onClick = {
                    onDismiss()
                    onEdit(EditTarget(null, Txn(amount = Paise.ZERO, nature = Nature.EXPENSE, occurredAt = Instant.now(),
                        purpose = if (p.isFamily) Purpose.FAMILY else Purpose.FRIENDS, category = Category.RESTAURANTS,
                        splits = listOf(Split(p.id, Paise.ZERO)))))
                }) { Text("Shared bill") }
            }
            if (records.isNotEmpty()) {
                SectionTitle("Between you")
                records.forEach { t -> TxnRow(t, s) { onDismiss(); onEdit(EditTarget(t)) } }
            }
            Spacer(Modifier.height(12.dp))
            TextButton(onClick = { confirmDelete = true }) { Text("Remove ${p.name}", color = skin.bad) }
            Spacer(Modifier.height(24.dp))
        }
    }

    ask?.let { a ->
        val (title, initial) = when (a) {
            Ask.PAID_BACK -> "You paid ${p.name} back" to (if (b.isNegative) -b else null)
            Ask.GOT_BACK -> "${p.name} paid you back" to (if (b.isPositive) b else null)
            Ask.LENT -> "You lent ${p.name}" to null
            Ask.BORROWED -> "You borrowed from ${p.name}" to null
        }
        AmountDialog(title, initial, "Save", onDismiss = { ask = null }) { amount, note ->
            when (a) {
                Ask.PAID_BACK -> vm.settleUp(p, amount, theyPaidMe = false, note)
                Ask.GOT_BACK -> vm.settleUp(p, amount, theyPaidMe = true, note)
                Ask.LENT, Ask.BORROWED -> vm.saveTxn(Txn(amount = amount, nature = if (a == Ask.LENT) Nature.LOAN_GIVEN else Nature.BORROWED,
                    occurredAt = Instant.now(), counterparty = p.name, upiId = p.upiId, category = Category.TRANSFER,
                    purpose = if (p.isFamily) Purpose.FAMILY else Purpose.FRIENDS, note = note, personId = p.id), null, false)
            }
            ask = null
        }
    }
    if (editing) PersonDialog(p, onDismiss = { editing = false }) { vm.savePerson(it); editing = false }
    if (confirmDelete) AlertDialog(
        onDismissRequest = { confirmDelete = false },
        title = { Text("Remove ${p.name}?") },
        text = { Text("Only possible when no record mentions ${p.name}, so your balances never change by surprise.") },
        confirmButton = { TextButton(onClick = { vm.deletePerson(p) { ok -> if (ok) onDismiss() }; confirmDelete = false }) { Text("Remove", color = skin.bad) } },
        dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Keep") } },
    )
}
