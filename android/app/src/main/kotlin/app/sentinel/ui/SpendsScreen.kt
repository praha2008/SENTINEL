package app.sentinel.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.unit.sp
import app.sentinel.core.ledger.Ledger
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.money.sum
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import java.time.Instant
import java.time.format.DateTimeFormatter

private val fullDay = DateTimeFormatter.ofPattern("EEEE, d MMMM")

/**
 * Every record, day by day. Each day shows who you paid or got money from, how much and when,
 * and on the right the day's net: money in minus money out.
 */
@Composable
fun SpendsScreen(s: AppState, onEdit: (EditTarget) -> Unit) {
    val skin = LocalSkin.current
    var all by rememberSaveable { mutableStateOf(false) }
    var filter by rememberSaveable { mutableStateOf("all") } // all | out | in
    var query by rememberSaveable { mutableStateOf("") }
    val list = remember(s, all, filter, query) {
        val base = if (all) s.txns else s.periodTxns
        val q = query.trim().lowercase()
        base.filter { t ->
            (filter == "all" || (filter == "out") == t.isDebit) &&
                (q.isEmpty() || listOfNotNull(t.counterparty, t.note, t.upiId, t.category.label, s.person(t.personId ?: t.paidByPersonId)?.name)
                    .any { q in it.lowercase() })
        }
    }
    val days = remember(list) { list.groupBy { it.occurredAt.atZone(s.profile.zone).toLocalDate() }.toList() }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item {
                Text("Spends", style = MaterialTheme.typography.headlineMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(vertical = 8.dp)) {
                    FilterChip(selected = !all, onClick = { all = false }, label = { Text("This month") })
                    FilterChip(selected = all, onClick = { all = true }, label = { Text("Everything") })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = filter == "all", onClick = { filter = "all" }, label = { Text("All") })
                    FilterChip(selected = filter == "out", onClick = { filter = "out" }, label = { Text("Paid") })
                    FilterChip(selected = filter == "in", onClick = { filter = "in" }, label = { Text("Received") })
                }
                Spacer(Modifier.height(8.dp))
                OutlinedTextField(query, { query = it }, placeholder = { Text("Search name, note, friend…") },
                    leadingIcon = { Icon(Icons.Rounded.Search, null) }, singleLine = true, modifier = Modifier.fillMaxWidth())
            }
            item { Summary(list, s) }
            if (list.isEmpty()) item {
                Panel { Text(if (query.isBlank()) "No records here yet. Tap Add to write one down." else "Nothing matches \"$query\".", color = skin.muted) }
            }
            items(days, key = { "d${it.first}" }) { (day, txns) ->
                val flows = txns.map(::flowOf)
                val out = flows.filter { it.isNegative }.map { -it }.sum()
                val inn = flows.filter { it.isPositive }.sum()
                val (netText, netColor) = signed(inn - out, colorOut = skin.bad)
                Panel {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(dayLabel(day, s.today).let { if (it == "Today" || it == "Yesterday") "$it · ${day.format(DateTimeFormatter.ofPattern("d MMM"))}" else day.format(fullDay) },
                                style = MaterialTheme.typography.titleMedium)
                            Text(listOfNotNull(
                                out.takeIf { it.isPositive }?.let { "paid ${money(it)}" },
                                inn.takeIf { it.isPositive }?.let { "got ${money(it)}" },
                                "${txns.size} record${if (txns.size == 1) "" else "s"}",
                            ).joinToString(" · "), color = skin.muted, style = MaterialTheme.typography.bodySmall)
                        }
                        Column(horizontalAlignment = Alignment.End) {
                            Text(netText, style = Figures.copy(fontSize = 18.sp), color = netColor)
                            Text("net", color = skin.muted, style = MaterialTheme.typography.labelSmall)
                        }
                    }
                    HorizontalDivider(Modifier.padding(vertical = 6.dp), color = skin.web.copy(alpha = 0.08f))
                    txns.forEach { t -> TxnRow(t, s) { onEdit(EditTarget(t)) } }
                }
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

@Composable
private fun Summary(list: List<Txn>, s: AppState) {
    val skin = LocalSkin.current
    val flows = list.map(::flowOf)
    val out = flows.filter { it.isNegative }.map { -it }.sum()
    val inn = flows.filter { it.isPositive }.sum()
    val (netText, netColor) = signed(inn - out, colorOut = skin.bad)
    Panel {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Stat("Paid", money(out), skin.text)
            Stat("Received", money(inn), skin.good)
            Stat("Net", netText, netColor)
        }
        Spacer(Modifier.height(8.dp))
        Text("Counts toward your limit: ${money(Ledger.netSpending(list))} " +
            "(spending, minus refunds and money received; allowance, paybacks and transfers aren't counted).",
            color = skin.muted, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun Stat(label: String, value: String, color: androidx.compose.ui.graphics.Color) {
    Column {
        Text(label.uppercase(), style = MaterialTheme.typography.labelSmall, color = LocalSkin.current.muted)
        Text(value, style = Figures.copy(fontSize = 18.sp), color = color)
    }
}
