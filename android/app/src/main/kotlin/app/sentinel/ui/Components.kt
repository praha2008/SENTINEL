package app.sentinel.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Error
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Warning
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.sentinel.core.guide.Level
import app.sentinel.core.guide.Note
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Money
import app.sentinel.core.money.Paise
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter

fun money(p: Paise) = Money.format(p)

/** Accepts what people type ("1,200", "₹50.5"); null when it isn't a valid amount. */
fun parseAmount(s: String): Paise? = Paise.parse(s)?.takeIf { it.isPositive }

/** Amounts as you type them back into a field: "200" or "12.50". */
fun Paise.editable(): String = if (value % 100 == 0L) (value / 100).toString() else toPlain()

private val dayFmt = DateTimeFormatter.ofPattern("EEE, d MMM")
private val timeFmt = DateTimeFormatter.ofPattern("h:mm a")

fun dayLabel(d: LocalDate, today: LocalDate) = when (d) {
    today -> "Today"
    today.minusDays(1) -> "Yesterday"
    else -> d.format(dayFmt)
}

fun timeLabel(t: Txn, zone: ZoneId): String = t.occurredAt.atZone(zone).toLocalTime().format(timeFmt)

@Composable
fun Panel(modifier: Modifier = Modifier, glow: Color? = null, content: @Composable ColumnScope.() -> Unit) {
    val skin = LocalSkin.current
    val shape = RoundedCornerShape(20.dp)
    Column(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(skin.card)
            .border(1.dp, (glow ?: skin.web).copy(alpha = if (glow != null) 0.45f else 0.08f), shape)
            .padding(16.dp),
        content = content,
    )
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier, trailing: @Composable (() -> Unit)? = null) {
    Row(modifier.fillMaxWidth().padding(top = 8.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text.uppercase(), style = MaterialTheme.typography.labelSmall, color = LocalSkin.current.muted, modifier = Modifier.weight(1f))
        trailing?.invoke()
    }
}

@Composable
fun NoteRow(note: Note, modifier: Modifier = Modifier) {
    val skin = LocalSkin.current
    val (icon, tint) = when (note.level) {
        Level.GOOD -> Icons.Rounded.CheckCircle to skin.good
        Level.INFO -> Icons.Rounded.Info to skin.accent2
        Level.WARN -> Icons.Rounded.Warning to skin.warn
        Level.BAD -> Icons.Rounded.Error to skin.bad
    }
    Row(modifier.padding(vertical = 4.dp), verticalAlignment = Alignment.Top) {
        Icon(icon, null, tint = tint, modifier = Modifier.size(18.dp).padding(top = 2.dp))
        Spacer(Modifier.width(8.dp))
        Text(note.text, style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
fun AmountField(value: String, onValue: (String) -> Unit, label: String, modifier: Modifier = Modifier, imeAction: ImeAction = ImeAction.Done) {
    OutlinedTextField(
        value = value,
        onValueChange = { v -> onValue(v.filter { it.isDigit() || it == '.' || it == ',' }.take(12)) },
        label = { Text(label) },
        prefix = { Text("₹ ") },
        singleLine = true,
        textStyle = Figures.copy(fontSize = 18.sp),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = imeAction),
        isError = value.isNotBlank() && Paise.parse(value) == null,
        modifier = modifier.fillMaxWidth(),
    )
}

/** Money out (−) or in (+) for one record, as it shows in lists. A bill a friend paid moves only your share. */
fun flowOf(t: Txn): Paise = when {
    t.paidByPersonId != null -> -t.mySpend
    t.isDebit -> -t.amount
    else -> t.amount
}

/** What happened, in words: "Paid", "Received", "Lent", ... */
fun actionLabel(t: Txn): String = when (t.nature) {
    Nature.EXPENSE -> if (t.paidByPersonId != null) "Paid for you" else "Paid"
    Nature.RECEIVED -> "Received"
    Nature.INCOME -> "Allowance / salary"
    Nature.REFUND -> "Refund"
    Nature.LOAN_GIVEN -> "Lent"
    Nature.BORROWED -> "Borrowed"
    Nature.REPAYMENT -> "Paid back"
    Nature.REIMBURSEMENT -> "Got back"
    Nature.TRANSFER_OUT -> "To own account"
    Nature.TRANSFER_IN -> "From own account"
}

@Composable
fun signed(p: Paise, colorIn: Color = LocalSkin.current.good, colorOut: Color = LocalSkin.current.text): Pair<String, Color> =
    when {
        p.isNegative -> "−${money(-p)}" to colorOut
        p.isPositive -> "+${money(p)}" to colorIn
        else -> money(p) to LocalSkin.current.muted
    }

/** One record: who, what happened, category, friends involved; amount and time on the right. */
@Composable
fun TxnRow(t: Txn, s: AppState, onClick: () -> Unit) {
    val skin = LocalSkin.current
    val (amountText, amountColor) = signed(flowOf(t))
    val person = s.person(t.personId ?: t.paidByPersonId)
    val sub = buildList {
        add(actionLabel(t))
        if (t.nature == Nature.EXPENSE || t.nature == Nature.REFUND) add(t.category.label)
        person?.let { if (t.paidByPersonId != null) add("by ${it.name}") else if (t.counterparty != it.name) add(it.name) }
        if (t.splits.isNotEmpty()) add("split ${t.splits.size + 1} ways")
        t.note?.let { add(it) }
    }.joinToString(" · ")
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).clickable(onClick = onClick).padding(vertical = 10.dp, horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(40.dp).clip(CircleShape).background(if (t.isDebit) skin.cardHigh else skin.good.copy(alpha = 0.15f)),
            contentAlignment = Alignment.Center) {
            Text(if (t.isDebit || t.nature == Nature.REFUND) t.category.emoji else "💰", fontSize = 18.sp)
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(t.counterparty ?: t.nature.label, style = MaterialTheme.typography.titleMedium, maxLines = 1,
                    overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
                if (!t.confirmed) {
                    Spacer(Modifier.width(6.dp))
                    Text("ASK", style = MaterialTheme.typography.labelSmall, color = skin.warn,
                        modifier = Modifier.border(1.dp, skin.warn, RoundedCornerShape(6.dp)).padding(horizontal = 4.dp))
                }
            }
            Text(sub, style = MaterialTheme.typography.bodySmall, color = skin.muted, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        Spacer(Modifier.width(8.dp))
        Column(horizontalAlignment = Alignment.End) {
            Text(amountText, style = Figures, color = amountColor)
            Text(timeLabel(t, s.profile.zone), style = MaterialTheme.typography.bodySmall, color = skin.muted)
            if (t.myShare != null && t.isExpense && t.paidByPersonId == null)
                Text("your share ${money(t.myShare!!)}", style = MaterialTheme.typography.bodySmall, color = skin.muted)
        }
    }
}

@Composable
fun StatLine(label: String, value: String, modifier: Modifier = Modifier, strong: Boolean = false, color: Color? = null) {
    Row(modifier.fillMaxWidth().padding(vertical = 3.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, color = LocalSkin.current.muted, style = MaterialTheme.typography.bodyMedium)
        Text(value, style = if (strong) Figures.copy(fontSize = 18.sp) else Figures.copy(fontWeight = FontWeight.Medium),
            color = color ?: LocalSkin.current.text)
    }
}
