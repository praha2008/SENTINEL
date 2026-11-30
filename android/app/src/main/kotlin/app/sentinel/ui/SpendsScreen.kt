package app.sentinel.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.sentinel.core.ledger.Ledger
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import java.time.Instant

@Composable
fun SpendsScreen(s: AppState, onEdit: (EditTarget) -> Unit) {
    val skin = LocalSkin.current
    var all by rememberSaveable { mutableStateOf(false) }
    var query by rememberSaveable { mutableStateOf("") }
    val list = remember(s, all, query) {
        val base = if (all) s.txns else s.periodTxns
        val q = query.trim().lowercase()
        if (q.isEmpty()) base else base.filter { t ->
            listOfNotNull(t.counterparty, t.note, t.upiId, t.category.label, s.person(t.personId ?: t.paidByPersonId)?.name)
                .any { q in it.lowercase() }
        }
    }
    val days = remember(list) { list.groupBy { it.occurredAt.atZone(s.profile.zone).toLocalDate() }.toList() }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            item {
                Text("Spends", style = MaterialTheme.typography.headlineMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(vertical = 8.dp)) {
                    FilterChip(selected = !all, onClick = { all = false }, label = { Text("This month") })
                    FilterChip(selected = all, onClick = { all = true }, label = { Text("Everything") })
                }
                OutlinedTextField(query, { query = it }, placeholder = { Text("Search name, note, friend…") },
                    leadingIcon = { Icon(Icons.Rounded.Search, null) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                val spent = Ledger.netSpending(list)
                val income = Ledger.income(list)
                Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Spent ${money(spent)}", style = Figures)
                    if (income.isPositive) Text("Income ${money(income)}", style = Figures, color = skin.good)
                    Text("${list.size} records", color = skin.muted)
                }
            }
            if (list.isEmpty()) item {
                Panel { Text(if (query.isBlank()) "No records here yet. Tap Add to write one down." else "Nothing matches \"$query\".", color = skin.muted) }
            }
            days.forEach { (day, txns) ->
                item(key = "d$day") {
                    SectionTitle(dayLabel(day, s.today), trailing = {
                        val d = Ledger.netSpending(txns)
                        if (!d.isZero) Text(money(d), style = Figures, color = skin.muted)
                    })
                }
                items(txns, key = { it.id }) { t -> TxnRow(t, s) { onEdit(EditTarget(t)) } }
            }
        }
        ExtendedFloatingActionButton(
            onClick = { onEdit(EditTarget(null, Txn(amount = Paise.ZERO, nature = Nature.EXPENSE, occurredAt = Instant.now()))) },
            icon = { Icon(Icons.Rounded.Add, null) }, text = { Text("Add") },
            containerColor = skin.accent, contentColor = MaterialTheme.colorScheme.onPrimary,
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }
}
