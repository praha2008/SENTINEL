package app.sentinel.ui

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Image
import androidx.compose.material.icons.rounded.QrCodeScanner
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import app.sentinel.core.capture.PayeeKey
import app.sentinel.core.guide.Guide
import app.sentinel.core.guide.Verdict
import app.sentinel.core.model.Category
import app.sentinel.core.model.Nature
import app.sentinel.core.model.Person
import app.sentinel.core.model.Purpose
import app.sentinel.core.model.Source
import app.sentinel.core.model.Txn
import app.sentinel.core.money.Paise
import app.sentinel.core.upi.Upi
import app.sentinel.core.upi.UpiTarget
import app.sentinel.data.AppState
import app.sentinel.ui.theme.Figures
import app.sentinel.ui.theme.LocalSkin
import java.time.Instant

/**
 * Scan & Pay: read a UPI QR (or pick a friend / type a UPI id), enter the amount, see what it does
 * to the month, then hand over to GPay / Navi / any UPI app. SENTINEL never moves money itself:
 * you approve the payment with your UPI PIN in that app.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ScanPayScreen(vm: AppViewModel, s: AppState, done: () -> Unit) {
    val skin = LocalSkin.current
    val ctx = LocalContext.current
    val burst = LocalBurst.current

    var target by remember { mutableStateOf<UpiTarget?>(null) }
    var person by remember { mutableStateOf<Person?>(null) }
    var amount by remember { mutableStateOf("") }
    var typing by remember { mutableStateOf(false) }
    var phoneMode by remember { mutableStateOf(false) }
    var phone by remember { mutableStateOf("") }
    var phoneName by remember { mutableStateOf("") }
    var phoneUpi by remember { mutableStateOf("") }
    var typed by remember { mutableStateOf("") }
    var repaying by remember { mutableStateOf(false) }
    var category by remember { mutableStateOf(Category.OTHER) }
    var askedResult by remember { mutableStateOf(false) }
    var hasCamera by remember { mutableStateOf(ContextCompat.checkSelfPermission(ctx, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }

    fun choose(t: UpiTarget, p: Person? = null, amt: Paise? = null) {
        target = t
        person = p ?: if (t.isPhone) s.people.firstOrNull { it.phone?.let(::tenDigits) == t.vpa }
            else s.people.firstOrNull { it.upiId?.lowercase() == t.vpa }
        (amt ?: t.amount)?.let { amount = it.editable() }
        val owed = person?.let { s.balances[it.id] }?.takeIf { it.isNegative }
        repaying = owed != null
    }

    // Opened from a friend's "Pay back" button.
    LaunchedEffect(Unit) {
        vm.payRequest.value?.let { req ->
            val upi = req.person.upiId
            if (upi != null) choose(UpiTarget(upi, req.person.name), req.person, req.amount)
            else { person = req.person; req.amount?.let { amount = it.editable() }; typing = true; vm.say("Add ${req.person.name}'s UPI id, or scan their QR") }
        }
        vm.payRequest.value = null
    }
    LaunchedEffect(target?.vpa) {
        val t = target ?: return@LaunchedEffect
        // Same category as the last payment to this UPI id, else the usual guess from the name.
        category = s.txns.firstOrNull { it.upiId == t.vpa && it.isExpense }?.category
            ?: vm.repo.suggestCategory(t.name, t.vpa.takeUnless { t.isPhone }, false).let { if (it == Category.INCOME || it == Category.TRANSFER) Category.OTHER else it }
    }

    val cameraPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { hasCamera = it }
    val pickImage = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        val text = QrDecoder.decode(ctx, uri)
        val t = text?.let(Upi::parse)
        if (t != null) choose(t) else vm.say(if (text == null) "No QR code found in that picture" else "That QR isn't a UPI payment code")
    }
    val payLauncher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { askedResult = true }

    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp)) {
        Text("Scan & Pay", style = MaterialTheme.typography.headlineMedium)
        Text("Check your month before you pay. The payment itself happens in GPay, Navi or your UPI app.", color = skin.muted,
            style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(12.dp))

        val t = target
        if (t == null) {
            if (phoneMode) {
                OutlinedTextField(phone, { phone = it.filter { c -> c.isDigit() || c == '+' || c == ' ' }.take(16) }, label = { Text("Mobile number") },
                    placeholder = { Text("98765 43210") }, singleLine = true, prefix = { Text("+91 ") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone), modifier = Modifier.fillMaxWidth())
                OutlinedTextField(phoneName, { phoneName = it }, label = { Text("Name (optional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(phoneUpi, { phoneUpi = it.trim() }, label = { Text("Their UPI id, if you know it (optional)") },
                    placeholder = { Text("name@okaxis") }, singleLine = true, isError = phoneUpi.isNotEmpty() && !Upi.isValidVpa(phoneUpi),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
                Text("With a UPI id the payment opens fully filled in, every time.", color = skin.muted, style = MaterialTheme.typography.bodySmall)
                Spacer(Modifier.height(8.dp))
                Button(enabled = tenDigits(phone) != null && (phoneUpi.isEmpty() || Upi.isValidVpa(phoneUpi)), onClick = {
                    val n = tenDigits(phone)!!
                    val friend = s.people.firstOrNull { it.phone?.let(::tenDigits) == n }
                    val name = phoneName.trim().ifEmpty { friend?.name }
                    when {
                        phoneUpi.isNotEmpty() -> choose(UpiTarget(phoneUpi.lowercase(), name), friend)
                        friend?.upiId != null -> choose(UpiTarget(friend.upiId!!, friend.name), friend)
                        else -> choose(UpiTarget(n, name), friend)
                    }
                }) { Text("Next") }
            } else if (!typing) {
                Box(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(24.dp)).border(2.dp, skin.accent.copy(alpha = 0.6f), RoundedCornerShape(24.dp)),
                    contentAlignment = Alignment.Center) {
                    if (hasCamera) {
                        QrScanner(onResult = { raw ->
                            val parsed = Upi.parse(raw)
                            if (parsed != null) choose(parsed) else vm.say("That QR isn't a UPI payment code")
                        }, modifier = Modifier.fillMaxWidth().aspectRatio(1f))
                    } else {
                        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(24.dp)) {
                            Icon(Icons.Rounded.QrCodeScanner, null, tint = skin.accent, modifier = Modifier.padding(8.dp))
                            Text("Allow the camera to scan UPI QR codes. Pictures stay on your phone.", color = skin.muted)
                            Spacer(Modifier.height(8.dp))
                            Button(onClick = { cameraPermission.launch(Manifest.permission.CAMERA) }) { Text("Allow camera") }
                        }
                    }
                }
            } else {
                OutlinedTextField(typed, { typed = it.trim() }, label = { Text("UPI id") }, placeholder = { Text("shop@okaxis") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), modifier = Modifier.fillMaxWidth())
                Spacer(Modifier.height(8.dp))
                Button(enabled = Upi.isValidVpa(typed), onClick = {
                    val p = person
                    if (p != null && p.upiId == null) vm.savePerson(p.copy(upiId = typed.lowercase()))
                    choose(UpiTarget(typed.lowercase(), p?.name), p)
                }) { Text("Next") }
            }
            Spacer(Modifier.height(12.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { pickImage.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                    Icon(Icons.Rounded.Image, null); Text(" QR from gallery")
                }
                OutlinedButton(onClick = { typing = !typing; phoneMode = false }) { Text(if (typing) "Scan instead" else "Type UPI id") }
                OutlinedButton(onClick = { phoneMode = !phoneMode; typing = false }) { Text(if (phoneMode) "Scan instead" else "Mobile number") }
            }
            val payable = s.people.filter { it.upiId != null }
            if (payable.isNotEmpty()) {
                SectionTitle("Pay a friend")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    payable.forEach { p ->
                        FilterChip(selected = false, onClick = {
                            val owed = s.balances[p.id]?.takeIf { it.isNegative }?.let { -it }
                            choose(UpiTarget(p.upiId!!, p.name), p, owed)
                        }, label = { Text(p.name) })
                    }
                }
            }
            return@Column
        }

        // ---- payee chosen: amount + the check
        val shownName = payeeName(s, t, person)
        Panel {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Avatar(shownName)
                Spacer(Modifier.width(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(shownName, style = MaterialTheme.typography.titleMedium)
                    Text(if (t.isPhone) "Mobile +91 ${t.vpa}" else t.vpa, color = skin.muted, style = MaterialTheme.typography.bodySmall)
                }
                TextButton(onClick = { target = null; person = null; amount = ""; typing = false; phoneMode = false }) { Text("Change") }
            }
        }
        Spacer(Modifier.height(10.dp))
        AmountField(amount, { if (t.amount == null) amount = it }, if (t.amount != null) "Amount (set by the QR)" else "How much?")

        val amt = parseAmount(amount)
        val owedToPayee = person?.let { s.balances[it.id] }?.takeIf { it.isNegative }?.let { -it }
        if (owedToPayee != null) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 8.dp)) {
                Column(Modifier.weight(1f)) {
                    Text("Paying ${person!!.name} back", style = MaterialTheme.typography.titleSmall)
                    Text("You owe them ${money(owedToPayee)}. Paybacks don't count as spending.", color = skin.muted, style = MaterialTheme.typography.bodySmall)
                }
                Switch(repaying, { repaying = it })
            }
        }
        if (!repaying) {
            SectionTitle("Category")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Category.spendable.forEach { c -> FilterChip(selected = category == c, onClick = { category = c }, label = { Text("${c.emoji} ${c.label}") }) }
            }
        }

        if (amt != null) {
            // The part of this payment that is new spending (a payback within what you owe is not).
            val spendPart = if (repaying && owedToPayee != null) maxOf(Paise.ZERO, amt - owedToPayee) else amt
            val pc = Guide.payCheck(s.sts, spendPart, s.balances, s.peopleById, payeeUpi = t.vpa, payeeId = person?.id)
            val verdictColor = when (pc.verdict) { Verdict.OK -> skin.good; Verdict.TIGHT -> skin.warn; Verdict.OVER -> skin.bad }
            Spacer(Modifier.height(12.dp))
            Panel(glow = verdictColor) {
                StatLine("Your monthly limit", money(pc.limit))
                StatLine("Spent so far", money(pc.spent))
                if (pc.youOwe.isPositive) StatLine("You owe friends", money(pc.youOwe), color = skin.bad)
                StatLine(if (repaying) "This payback" else "This payment", money(amt))
                Spacer(Modifier.height(8.dp))
                Text(if (pc.leftAfter.isNegative) "YOU'LL BE OVER BY" else "YOU'LL STILL HAVE", style = MaterialTheme.typography.labelSmall, color = skin.muted)
                Text(money(pc.leftAfter.abs()), style = Figures.copy(fontSize = 34.sp, fontWeight = FontWeight.Black), color = verdictColor)
                if (pc.daysRemaining > 0 && !pc.leftAfter.isNegative)
                    Text("About ${money(pc.perDayAfter)} a day for the next ${pc.daysRemaining} days", color = skin.muted)
                Spacer(Modifier.height(6.dp))
                pc.notes.filterNot { repaying && "paying back" in it.text }.forEach { NoteRow(it) }
            }

            Spacer(Modifier.height(12.dp))
            val apps = remember { upiApps(ctx) }
            val preferred = apps.filter { it.second in setOf(Upi.APPS["Google Pay"], Upi.APPS["Navi"]) }
            /** Last resort for a mobile number: copy it and open the app on its home screen. */
            fun copyAndOpen(pkg: String) {
                val cm = ctx.getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText("Mobile number", t.vpa))
                val open = ctx.packageManager.getLaunchIntentForPackage(pkg)
                if (open == null) { vm.say("Couldn't open that app"); return }
                vm.say("Number copied. Tap \"Pay phone number\" (or the search bar) and paste it.")
                runCatching { payLauncher.launch(open) }
            }
            fun launch(pkg: String?) {
                // A mobile number goes in as its UPI id (number@upi); the app shows whose it is before the PIN.
                val payee = if (t.isPhone) t.copy(vpa = Upi.phoneVpa(t.vpa)) else t
                val uri = Uri.parse(Upi.payUri(payee, amt, note = "SENTINEL"))
                val intent = Intent(Intent.ACTION_VIEW, uri).apply { pkg?.let { setPackage(it) } }
                val chooser = if (pkg == null) Intent.createChooser(intent, "Pay with") else intent
                runCatching { payLauncher.launch(chooser) }.onFailure {
                    if (t.isPhone && pkg != null) copyAndOpen(pkg) else vm.say("Couldn't open a UPI app")
                }
                burst.fire()
            }
            preferred.ifEmpty { apps.take(2) }.forEach { (label, pkg) ->
                Button(onClick = { launch(pkg) }, modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = if (pc.verdict == Verdict.OVER) skin.bad else skin.accent)) {
                    Text("Pay ${money(amt)} with $label")
                }
            }
            if (apps.isNotEmpty()) OutlinedButton(onClick = { launch(null) }, modifier = Modifier.fillMaxWidth()) {
                Text(if (preferred.isEmpty()) "Pay ${money(amt)} with a UPI app" else "Other UPI app")
            }
            if (t.isPhone) {
                Spacer(Modifier.height(8.dp))
                Text("App says the UPI id isn't found? Their number isn't linked to number@upi. Open the app with the number copied instead:",
                    color = skin.muted, style = MaterialTheme.typography.bodySmall)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    preferred.ifEmpty { apps.take(2) }.forEach { (label, pkg) ->
                        OutlinedButton(onClick = { copyAndOpen(pkg) }) { Text("Open $label") }
                    }
                }
            }
            if (t.isPhone && apps.isEmpty()) Text("No UPI app found on this phone.", color = skin.warn)
            TextButton(onClick = {
                val cm = ctx.getSystemService(ClipboardManager::class.java)
                cm.setPrimaryClip(ClipData.newPlainText(if (t.isPhone) "Mobile number" else "UPI id", t.vpa))
                vm.say(if (t.isPhone) "Number copied" else "UPI id copied")
            }) { Icon(Icons.Rounded.ContentCopy, null); Text(if (t.isPhone) " Copy number" else " Copy UPI id") }
            Text(if (t.isPhone) "Before you enter your PIN, the app shows the name registered to this number. Check it's the right person."
                else "If your UPI app refuses the payment, open it and scan the QR there. SENTINEL still catches the bank SMS.",
                color = skin.muted, style = MaterialTheme.typography.bodySmall)
        }
        Spacer(Modifier.height(24.dp))
    }

    val t = target
    val amt = parseAmount(amount)
    if (askedResult && t != null && amt != null) {
        val name = payeeName(s, t, person)
        AlertDialog(
            onDismissRequest = { askedResult = false },
            title = { Text("Did the payment go through?") },
            text = { Text("${money(amt)} to $name") },
            confirmButton = {
                TextButton(onClick = {
                    val p = person
                    if (repaying && p != null) vm.settleUp(p, amt, theyPaidMe = false, source = Source.SCAN_PAY)
                    else vm.saveTxn(Txn(amount = amt, nature = Nature.EXPENSE, occurredAt = Instant.now(), counterparty = name, upiId = t.vpa.takeUnless { t.isPhone },
                        note = if (t.isPhone) "Mobile +91 ${t.vpa}" else null,
                        category = category, purpose = if (p == null) Purpose.ME else if (p.isFamily) Purpose.FAMILY else Purpose.FRIENDS,
                        personId = p?.id, source = Source.SCAN_PAY), null, false)
                    askedResult = false; target = null; person = null; amount = ""; phoneMode = false; phone = ""; phoneName = ""; phoneUpi = ""
                    burst.fire(); done()
                }) { Text("Yes, add it") }
            },
            dismissButton = {
                TextButton(onClick = { askedResult = false; vm.say("Not added. If the bank SMS arrives, I'll ask you then.") }) { Text("No / not sure") }
            },
        )
    }
}

/** The name you gave this UPI id, else a friend's name, the QR's name, or the name on your last payment to it. */
private fun payeeName(s: AppState, t: UpiTarget, person: Person?): String =
    if (t.isPhone) person?.name ?: t.name ?: "+91 ${t.vpa}" else s.payeeNames[PayeeKey(PayeeKey.Type.UPI, t.vpa)] ?: person?.name ?: t.name
        ?: s.txns.firstOrNull { it.upiId == t.vpa && !it.counterparty.isNullOrBlank() }?.counterparty ?: t.vpa

/** A payee typed as a mobile number is kept as its 10 digits in [UpiTarget.vpa]. */
private val UpiTarget.isPhone get() = vpa.length == 10 && vpa.all { it.isDigit() }

/** "+91 98765 43210" -> "9876543210"; null if it isn't an Indian mobile number. */
fun tenDigits(raw: String): String? {
    val d = raw.filter { it.isDigit() }.let { if (it.length == 12 && it.startsWith("91")) it.drop(2) else if (it.length == 11 && it.startsWith("0")) it.drop(1) else it }
    return d.takeIf { it.length == 10 && it.first() in '6'..'9' }
}

/** UPI apps installed on this phone, as (label, package). Google Pay and Navi first. */
private fun upiApps(ctx: android.content.Context): List<Pair<String, String>> {
    val pm = ctx.packageManager
    val found = pm.queryIntentActivities(Intent(Intent.ACTION_VIEW, Uri.parse("upi://pay")), 0).map { it.activityInfo.packageName }.distinct()
    val known = Upi.APPS.entries.filter { it.value in found }.map { it.key to it.value }
    val others = found.filter { it !in Upi.APPS.values }.map { pkg ->
        (runCatching { pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString() }.getOrDefault(pkg)) to pkg
    }
    return known + others
}
