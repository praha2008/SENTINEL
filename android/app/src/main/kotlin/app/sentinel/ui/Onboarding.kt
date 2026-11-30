package app.sentinel.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.Canvas
import androidx.compose.ui.geometry.Offset
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.sentinel.capture.InboxScanner
import app.sentinel.core.model.Profile
import app.sentinel.core.money.Paise
import app.sentinel.ui.theme.LocalSkin
import app.sentinel.ui.theme.drawWeb
import java.time.Instant
import java.time.ZoneId

/** First-time setup: name and bank, monthly limit, then the two permissions capture needs. */
@Composable
fun Onboarding(vm: AppViewModel) {
    val skin = LocalSkin.current
    val ctx = LocalContext.current
    var step by rememberSaveable { mutableIntStateOf(0) }
    var name by rememberSaveable { mutableStateOf("") }
    var bank by rememberSaveable { mutableStateOf<String?>(null) }
    var limit by rememberSaveable { mutableStateOf("3000") }
    var day by rememberSaveable { mutableIntStateOf(1) }
    var balance by rememberSaveable { mutableStateOf("") }
    var listener by rememberSaveable { mutableStateOf(hasListenerAccess(ctx)) }
    var notify by rememberSaveable { mutableStateOf(hasNotifyPermission(ctx)) }
    var restoring by rememberSaveable { mutableStateOf(false) }

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { listener = hasListenerAccess(ctx); notify = hasNotifyPermission(ctx) }
    val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { notify = it }
    var inbox by rememberSaveable { mutableStateOf(InboxScanner.hasPermission(ctx)) }
    val askSms = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { inbox = it }
    val restore = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        val text = runCatching { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().decodeToString() } }.getOrNull()
        if (text == null) vm.say("Couldn't read that file") else { restoring = true; vm.importBackup(text) { restoring = false } }
    }
    BackHandler(enabled = step > 0) { step-- }

    fun finish() {
        val now = Instant.now()
        vm.saveProfile(Profile(
            name = name.trim(),
            monthlyLimit = parseAmount(limit) ?: Paise.rupees(3000),
            cycleStartDay = day,
            startingBalance = Paise.parse(balance)?.takeIf { balance.isNotBlank() },
            startingBalanceAt = if (balance.isNotBlank() && Paise.parse(balance) != null) now else null,
            zone = ZoneId.systemDefault(),
        ))
        vm.bank = bank
        vm.setInboxScan(InboxScanner.hasPermission(ctx))
        vm.finishSetup()
        vm.scanInbox()
    }

    Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(24.dp)) {
        if (step > 0) LinearProgressIndicator(progress = { step / 3f }, modifier = Modifier.fillMaxWidth())
        AnimatedContent(step, transitionSpec = { (slideInHorizontally { it / 3 } + fadeIn()) togetherWith fadeOut() }, label = "step",
            modifier = Modifier.weight(1f)) { st ->
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(top = 24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                when (st) {
                    0 -> {
                        Canvas(Modifier.size(140.dp).align(Alignment.CenterHorizontally)) {
                            drawWeb(Offset(size.width / 2, size.height / 2), size.minDimension / 2, skin.accent, spokes = 12, rings = 5, stroke = 2.5f)
                        }
                        Text("SENTINEL", style = MaterialTheme.typography.displaySmall, color = skin.accent, modifier = Modifier.align(Alignment.CenterHorizontally))
                        Text("Your money sense, on your phone only.", style = MaterialTheme.typography.titleMedium, modifier = Modifier.align(Alignment.CenterHorizontally))
                        Spacer(Modifier.height(8.dp))
                        listOf(
                            "Reads your bank SMS and asks \"You spent ₹300 at Geetham, right?\"",
                            "Shows what's left of your monthly limit, and a safe amount for today",
                            "Remembers who owes whom and reminds you",
                            "Scan any UPI QR, see what it does to your month, then pay in GPay or Navi",
                            "No account, no internet permission. Everything stays on this phone.",
                        ).forEach { Text("•  $it", color = skin.muted) }
                    }
                    1 -> {
                        Text("About you", style = MaterialTheme.typography.headlineMedium)
                        OutlinedTextField(name, { name = it }, label = { Text("Your name") }, singleLine = true,
                            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words), modifier = Modifier.fillMaxWidth())
                        Text("Which bank do you use?", style = MaterialTheme.typography.titleMedium)
                        BankPicker(bank) { bank = it }
                        Text("Works with SMS from most Indian banks and with GPay, Navi, PhonePe and Paytm alerts. " +
                            "If a message is missed, you can always add it yourself.", color = skin.muted, style = MaterialTheme.typography.bodySmall)
                    }
                    2 -> {
                        Text("Your monthly limit", style = MaterialTheme.typography.headlineMedium)
                        AmountField(limit, { limit = it }, "How much can you spend in a month?")
                        CycleDayPicker(day) { day = it }
                        Text("Money in your account now (optional)", style = MaterialTheme.typography.titleMedium)
                        AmountField(balance, { balance = it }, "Balance")
                        Text("If you add it, SENTINEL also checks you never plan to spend money you don't have.", color = skin.muted,
                            style = MaterialTheme.typography.bodySmall)
                    }
                    else -> {
                        Text("Let SENTINEL see payments", style = MaterialTheme.typography.headlineMedium)
                        Text("SENTINEL only looks at bank and payment messages. It ignores chats and OTPs, never stores message " +
                            "text, and has no internet permission, so nothing can leave your phone.", color = skin.muted)
                        Spacer(Modifier.height(4.dp))
                        PermissionRow("Notification access", "To see bank SMS and GPay / Navi alerts as they arrive. " +
                            "Find SENTINEL in the list and turn it on.", listener, "Open") { openListenerSettings(ctx) }
                        if (Build.VERSION.SDK_INT >= 33)
                            PermissionRow("Show notifications", "To ask \"You spent ₹X, right?\" and remind you about friends.", notify, "Allow") {
                                askNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
                            }
                        PermissionRow("Check SMS inbox (recommended)", "When you open SENTINEL, it also reads recent bank SMS and asks " +
                            "about any payment it missed, so it works even if the phone stopped it in the background.", inbox, "Allow") {
                            askSms.launch(Manifest.permission.READ_SMS)
                        }
                        Text("On OnePlus, Oppo, Realme, Xiaomi and Vivo phones also set Battery → SENTINEL → \"Don't optimise\" " +
                            "(or allow background activity), otherwise the phone may stop SENTINEL in the background.",
                            color = skin.warn, style = MaterialTheme.typography.bodySmall)
                        Text("If Android says \"App was denied access\" or \"Restricted setting\": open SENTINEL's app settings, " +
                            "tap ⋮ (top right) → \"Allow restricted settings\", then turn on notification access again. " +
                            "Android does this for every app installed outside the Play Store.",
                            color = skin.warn, style = MaterialTheme.typography.bodySmall)
                        TextButton(onClick = { openAppSettings(ctx) }) { Text("Open SENTINEL's app settings") }
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            if (step == 0) TextButton(enabled = !restoring, onClick = { restore.launch(arrayOf("application/json", "*/*")) }) { Text("Restore a backup") }
            else TextButton(onClick = { step-- }) { Text("Back") }
            Spacer(Modifier.weight(1f))
            Button(
                enabled = when (step) { 2 -> parseAmount(limit) != null && (balance.isBlank() || Paise.parse(balance) != null); else -> true },
                onClick = { if (step < 3) step++ else finish() },
            ) {
                Text(when (step) { 0 -> "Get started"; 3 -> if (listener) "Start" else "Skip for now"; else -> "Next" },
                    fontWeight = FontWeight.Bold, fontSize = 16.sp)
            }
        }
    }
}
