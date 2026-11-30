package app.sentinel.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material3.Button
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.sentinel.core.budget.Pace
import app.sentinel.core.guide.Guide
import app.sentinel.core.ledger.Ledger
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Txn
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import app.sentinel.ui.theme.drawWeb
import java.time.Instant
import java.time.format.DateTimeFormatter
import kotlin.math.min

private val periodFmt = DateTimeFormatter.ofPattern("d MMM")

@Composable
fun HomeScreen(vm: AppViewModel, s: AppState, onEdit: (EditTarget) -> Unit, goTo: (Tab) -> Unit, openPerson: (Long) -> Unit) {
    val skin = LocalSkin.current
    val burst = LocalBurst.current
    val notes = remember(s) { Guide.nudges(s.sts, s.balances, s.peopleById) }
    val byCat = remember(s) { Ledger.byCategory(s.periodTxns).take(5) }

    Box(Modifier.fillMaxSize()) {
        LazyColumn(contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            item {
                Column {
                    Text(if (s.profile.name.isBlank()) "Hey there" else "Hey, ${s.profile.name.trim()}",
                        style = MaterialTheme.typography.headlineMedium)
                    Text("${s.period.start.format(periodFmt)} – ${s.period.end.format(periodFmt)} · ${s.sts.daysRemaining} days left",
                        color = skin.muted, style = MaterialTheme.typography.bodyMedium)
                }
            }
            item { HeroCard(s) }
            if (notes.isNotEmpty()) item { Panel { notes.forEach { NoteRow(it) } } }

            if (s.unconfirmed.isNotEmpty()) {
                item { SectionTitle("Did you make these payments?") }
                items(s.unconfirmed.take(5), key = { "ask${it.id}" }) { t ->
                    Panel(glow = skin.warn) {
                        Text(Guide.question(t), style = MaterialTheme.typography.titleMedium)
                        Text(timeLabel(t, s.profile.zone) + " · " + dayLabel(t.occurredAt.atZone(s.profile.zone).toLocalDate(), s.today),
                            color = skin.muted, style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(10.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { vm.confirm(t); burst.fire() }) { Text("Yes") }
                            OutlinedButton(onClick = { vm.deleteTxn(t) }) { Text("No") }
                            TextButton(onClick = { onEdit(EditTarget(t)) }) { Text("Edit") }
                        }
                    }
                }
            }

            if (s.openDues.isNotEmpty()) {
                item { SectionTitle("Friends", trailing = { TextButton(onClick = { goTo(Tab.FRIENDS) }) { Text("All") } }) }
                item {
                    Panel {
                        s.openDues.take(4).forEach { r ->
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { openPerson(r.person.id) }.padding(vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically) {
                                Text(if (r.iOwe) "You owe ${r.person.name}" else "${r.person.name} owes you", modifier = Modifier.weight(1f))
                                Text(money(r.amount), style = Figures, color = if (r.iOwe) skin.bad else skin.good)
                            }
                        }
                    }
                }
            }

            if (byCat.isNotEmpty()) {
                item { SectionTitle("Where it went this month") }
                item { CategoryBars(byCat, s) }
            }

            item {
                SectionTitle("Recent", trailing = { TextButton(onClick = { goTo(Tab.SPENDS) }) { Text("See all") } })
            }
            val recent = s.txns.take(6)
            if (recent.isEmpty()) item {
                Panel {
                    Text("Nothing yet", style = MaterialTheme.typography.titleMedium)
                    Text("Pay with GPay or Navi as usual: when the bank SMS arrives, SENTINEL asks \"You spent ₹X at Y, right?\". " +
                        "Or tap Add to write one down.", color = skin.muted)
                }
            }
            items(recent, key = { "r${it.id}" }) { t -> Panel(Modifier.padding(0.dp)) { TxnRow(t, s) { onEdit(EditTarget(t)) } } }
        }
        ExtendedFloatingActionButton(
            onClick = { onEdit(EditTarget(null, Txn(amount = app.sentinel.core.money.Paise.ZERO, nature = Nature.EXPENSE, occurredAt = Instant.now()))) },
            icon = { Icon(Icons.Rounded.Add, null) }, text = { Text("Add") },
            containerColor = skin.accent, contentColor = MaterialTheme.colorScheme.onPrimary,
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }
}

/** The big number: what is left to spend this month, inside a web-style gauge. */
@Composable
private fun HeroCard(s: AppState) {
    val skin = LocalSkin.current
    val sts = s.sts
    val used by animateFloatAsState(sts.usedFraction.toFloat().coerceIn(0f, 1f), tween(900), label = "used")
    val left = sts.leftNow
    val ringColor = when {
        left.isNegative || sts.pace == Pace.OVER_LIMIT -> skin.bad
        sts.pace == Pace.AHEAD_OF_PACE -> skin.warn
        else -> skin.accent
    }
    Panel(glow = ringColor) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(132.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize()) {
                    val stroke = 12.dp.toPx()
                    val r = min(size.width, size.height) / 2 - stroke / 2
                    val c = Offset(size.width / 2, size.height / 2)
                    drawWeb(c, r - stroke, skin.web.copy(alpha = 0.10f), spokes = 10, rings = 4, stroke = 1f)
                    drawArc(skin.cardHigh, 0f, 360f, false, Offset(c.x - r, c.y - r), Size(r * 2, r * 2), style = Stroke(stroke))
                    drawArc(ringColor, -90f, 360f * used, false, Offset(c.x - r, c.y - r), Size(r * 2, r * 2),
                        style = Stroke(stroke, cap = StrokeCap.Round))
                }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("${(sts.usedFraction * 100).toInt().coerceAtMost(999)}%", style = Figures.copy(fontSize = 20.sp))
                    Text("used", color = skin.muted, style = MaterialTheme.typography.labelSmall)
                }
            }
            Spacer(Modifier.width(16.dp))
            Column(Modifier.weight(1f)) {
                Text(if (left.isNegative) "OVER BY" else "LEFT THIS MONTH", style = MaterialTheme.typography.labelSmall, color = skin.muted)
                Text(money(left.abs()), style = Figures.copy(fontSize = 30.sp, fontWeight = FontWeight.Black),
                    color = if (left.isNegative) skin.bad else skin.text)
                Spacer(Modifier.height(6.dp))
                Text("Safe today ${money(sts.safeToday)}", color = ringColor, fontWeight = FontWeight.SemiBold)
            }
        }
        Spacer(Modifier.height(12.dp))
        StatLine("Spent", "${money(sts.spent)} of ${money(sts.limit)}")
        if (s.totals.received.isPositive) StatLine("Money received (added back)", money(s.totals.received), color = skin.good)
        if (s.totals.onOthers.isPositive) StatLine("On friends & family", money(s.totals.onOthers))
        if (sts.owedToPeople.isPositive) StatLine("You owe friends", money(sts.owedToPeople), color = skin.bad)
        s.cashInHand?.let { StatLine("Money in account (estimate)", money(it)) }
    }
}

@Composable
private fun CategoryBars(rows: List<Pair<app.sentinel.core.model.Category, app.sentinel.core.money.Paise>>, s: AppState) {
    val skin = LocalSkin.current
    val max = rows.maxOf { it.second.value }.coerceAtLeast(1)
    Panel {
        rows.forEach { (cat, amt) ->
            Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(cat.emoji, modifier = Modifier.width(28.dp))
                Column(Modifier.weight(1f)) {
                    Text(cat.label, style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(4.dp))
                    Box(Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(skin.cardHigh)) {
                        Box(Modifier.fillMaxWidth(amt.value.toFloat() / max).fillMaxHeight().clip(RoundedCornerShape(3.dp)).background(skin.accent))
                    }
                }
                Spacer(Modifier.width(12.dp))
                Text(money(amt), style = Figures)
            }
        }
    }
}
