package app.sentinel.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.sentinel.BuildConfig
import app.sentinel.capture.InboxScanner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.sentinel.core.money.Paise
import app.sentinel.data.AppState
import app.sentinel.data.ThemeChoice
import app.sentinel.ui.theme.LocalSkin
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import kotlin.random.Random

@Composable
fun SettingsScreen(vm: AppViewModel, s: AppState) {
    val skin = LocalSkin.current
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val p = s.profile

    var name by remember(p) { mutableStateOf(p.name) }
    var limit by remember(p) { mutableStateOf(p.monthlyLimit.editable()) }
    var day by remember(p) { mutableIntStateOf(p.cycleStartDay) }
    var balance by remember(p) { mutableStateOf(s.cashInHand?.editable().orEmpty()) }
    var reserve by remember(p) { mutableStateOf(if (p.emergencyReserve.isZero) "" else p.emergencyReserve.editable()) }
    var bank by remember { mutableStateOf(vm.bank) }
    var listener by remember { mutableStateOf(hasListenerAccess(ctx)) }
    var notify by remember { mutableStateOf(hasNotifyPermission(ctx)) }
    var resetting by remember { mutableStateOf(false) }
    var pendingImport by remember { mutableStateOf<String?>(null) }

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { listener = hasListenerAccess(ctx); notify = hasNotifyPermission(ctx) }
    val askNotify = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { notify = it }
    val inboxOn by vm.inboxScan.collectAsStateWithLifecycle()
    val hourlyOn by vm.hourly.collectAsStateWithLifecycle()
    val askSms = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        vm.setInboxScan(ok)
        if (ok) vm.scanInbox() else vm.say("Not allowed. If Android blocked it, use App settings → ⋮ → Allow restricted settings.")
    }
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        scope.launch {
            val ok = runCatching {
                val json = vm.exportBackup()
                ctx.contentResolver.openOutputStream(uri, "wt")!!.use { it.write(json.toByteArray()) }
            }.isSuccess
            vm.say(if (ok) "Backup saved" else "Couldn't save the backup")
        }
    }
    val import = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        uri ?: return@rememberLauncherForActivityResult
        pendingImport = runCatching { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().decodeToString() } }.getOrNull()
        if (pendingImport == null) vm.say("Couldn't read that file")
    }

    val cashChanged = balance != s.cashInHand?.editable().orEmpty()
    val valid = parseAmount(limit) != null && (balance.isBlank() || Paise.parse(balance) != null) && (reserve.isBlank() || Paise.parse(reserve) != null)

    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Settings", style = MaterialTheme.typography.headlineMedium)

        SectionTitle("Your budget")
        Panel {
            OutlinedTextField(name, { name = it }, label = { Text("Your name") }, singleLine = true,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words), modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            AmountField(limit, { limit = it }, "Monthly limit")
            Spacer(Modifier.height(8.dp))
            CycleDayPicker(day) { day = it }
            AmountField(balance, { balance = it }, "Money in account now (optional)")
            Text("Updating this resets the estimate from today. Leave empty to only use your limit.", color = skin.muted,
                style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(8.dp))
            AmountField(reserve, { reserve = it }, "Keep aside for emergencies (optional)")
            Spacer(Modifier.height(12.dp))
            Button(enabled = valid, onClick = {
                val bal = balance.takeIf { it.isNotBlank() }?.let { Paise.parse(it) }
                vm.saveProfile(p.copy(
                    name = name.trim(), monthlyLimit = parseAmount(limit)!!, cycleStartDay = day,
                    startingBalance = if (cashChanged) bal else p.startingBalance,
                    startingBalanceAt = if (cashChanged) bal?.let { Instant.now() } else p.startingBalanceAt,
                    emergencyReserve = reserve.takeIf { it.isNotBlank() }?.let { Paise.parse(it) } ?: Paise.ZERO,
                ))
                vm.say("Saved")
            }) { Text("Save") }
        }

        SectionTitle("Automatic capture")
        Panel {
            PermissionRow("Notification access", if (listener) "On. Bank SMS and payment alerts are being read." else
                "Off. Turn it on so SENTINEL sees bank SMS and GPay / Navi alerts.", listener, "Turn on") { openListenerSettings(ctx) }
            if (!listener) Text("\"App was denied access\"? App settings → ⋮ (top right) → \"Allow restricted settings\", then try again.",
                color = skin.warn, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(bottom = 8.dp))
            if (Build.VERSION.SDK_INT >= 33)
                PermissionRow("Show notifications", "For the Yes / No question and friend reminders.", notify, "Allow") {
                    askNotify.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Check SMS inbox too", style = MaterialTheme.typography.titleMedium)
                    Text("Each time you open SENTINEL (and every hour), it reads bank SMS from the last 3 days, never from before you installed it, " +
                        "and asks about any it missed. Once you answer Yes or No, it won't ask about that SMS again. " +
                        "Only bank senders are read; nothing is stored or sent.", color = skin.muted, style = MaterialTheme.typography.bodySmall)
                }
                Switch(inboxOn && InboxScanner.hasPermission(ctx), { on ->
                    if (!on) vm.setInboxScan(false)
                    else if (InboxScanner.hasPermission(ctx)) { vm.setInboxScan(true); vm.scanInbox() }
                    else askSms.launch(Manifest.permission.READ_SMS)
                })
            }
            Spacer(Modifier.height(12.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Hourly update", style = MaterialTheme.typography.titleMedium)
                    Text("A quiet notification every hour from 8 am to 10 pm: \"₹2,140 left to spend\". No sound, nothing at night.",
                        color = skin.muted, style = MaterialTheme.typography.bodySmall)
                }
                Switch(hourlyOn, { vm.setHourly(it) })
            }
            Spacer(Modifier.height(12.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Ask before adding", style = MaterialTheme.typography.titleMedium)
                    Text("\"You spent ₹300 at Geetham, right?\" Turn off to add captured payments straight away.", color = skin.muted,
                        style = MaterialTheme.typography.bodySmall)
                }
                Switch(p.askBeforeAdding, { vm.saveProfile(p.copy(askBeforeAdding = it)) })
            }
            Spacer(Modifier.height(8.dp))
            Text("Your bank", style = MaterialTheme.typography.titleMedium)
            BankPicker(bank) { bank = it; vm.bank = it }
            Spacer(Modifier.height(8.dp))
            OutlinedButton(onClick = {
                // A made-up bank SMS, run through the same code as a real one. Tap "No" on it to remove it.
                val date = LocalDate.now().format(DateTimeFormatter.ofPattern("dd-MM-yy"))
                val ref = (100_000_000_000L + Random.nextLong(899_999_999_999L)).toString()
                vm.tryCapture("Your A/c *1234 debited Rs. 20.00 on $date to TEST SHOP. UPI:$ref. -Indian Bank", "JD-INDBNK-S")
            }) { Text("Test with a sample bank SMS") }
            Text("Creates a ₹20 test payment and asks you about it. Tap No to remove it.", color = skin.muted,
                style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = { openAppSettings(ctx) }) { Text("Battery settings (OnePlus / Xiaomi / Oppo: choose \"Don't optimise\")") }
        }

        SectionTitle("Home-screen widget")
        Panel {
            Text("Shows how much you can still spend this month, right on your home screen. It starts again on the 1st.",
                color = skin.muted, style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(8.dp))
            Button(onClick = { vm.addWidget() }) { Text("Add widget to home screen") }
        }

        SectionTitle("Look")
        Panel {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilterChip(selected = skin.choice == ThemeChoice.SPIDER, onClick = { vm.setTheme(ThemeChoice.SPIDER) }, label = { Text("🕸️ Spider") })
                FilterChip(selected = skin.choice == ThemeChoice.JARVIS, onClick = { vm.setTheme(ThemeChoice.JARVIS) }, label = { Text("🛰️ JARVIS") })
            }
        }

        SectionTitle("Your data")
        Panel {
            Text("Everything is stored only on this phone. SENTINEL has no internet permission.", style = MaterialTheme.typography.bodyMedium)
            Text("Android may include it in your phone's own Google backup if that is on.", color = skin.muted, style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = { export.launch("sentinel-backup-${LocalDate.now()}.json") }) { Text("Save backup") }
                OutlinedButton(onClick = { import.launch(arrayOf("application/json", "*/*")) }) { Text("Restore") }
            }
            Spacer(Modifier.height(12.dp))
            Button(onClick = { resetting = true }, colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = skin.bad)) {
                Text("Reset all data")
            }
        }

        Text("SENTINEL ${BuildConfig.VERSION_NAME} · made for students who want to know where the money went.",
            color = skin.muted, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(vertical = 16.dp))
    }

    if (resetting) {
        var typed by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { resetting = false },
            title = { Text("Reset all data?") },
            text = {
                Column {
                    Text("Deletes every record, friend and remembered name on this phone, then runs setup again. " +
                        "Save a backup first if you might want it back.")
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(typed, { typed = it }, label = { Text("Type RESET to confirm") }, singleLine = true)
                }
            },
            confirmButton = { TextButton(enabled = typed.trim() == "RESET", onClick = { vm.resetAll(); resetting = false }) { Text("Delete everything", color = skin.bad) } },
            dismissButton = { TextButton(onClick = { resetting = false }) { Text("Cancel") } },
        )
    }
    pendingImport?.let { text ->
        AlertDialog(
            onDismissRequest = { pendingImport = null },
            title = { Text("Restore this backup?") },
            text = { Text("Everything currently in SENTINEL will be replaced by the backup's contents.") },
            confirmButton = { TextButton(onClick = { vm.importBackup(text) {}; pendingImport = null }) { Text("Replace") } },
            dismissButton = { TextButton(onClick = { pendingImport = null }) { Text("Cancel") } },
        )
    }
}
