package app.sentinel.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.RadioButtonUnchecked
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import app.sentinel.ui.theme.LocalSkin

/** Shared bits of first-time setup and Settings. */

val BANKS = listOf("Indian Bank", "SBI", "HDFC", "ICICI", "Axis", "Kotak", "Canara", "Bank of Baroda", "PNB", "Union Bank", "IDFC First", "Federal", "Other")

fun hasListenerAccess(ctx: Context) = NotificationManagerCompat.getEnabledListenerPackages(ctx).contains(ctx.packageName)

fun hasNotifyPermission(ctx: Context) = Build.VERSION.SDK_INT < 33 ||
    ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

fun openListenerSettings(ctx: Context) {
    val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    runCatching { ctx.startActivity(intent) }.onFailure { openAppSettings(ctx) }
}

fun openAppSettings(ctx: Context) {
    ctx.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${ctx.packageName}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun BankPicker(selected: String?, onPick: (String) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        BANKS.forEach { b -> FilterChip(selected = selected == b, onClick = { onPick(b) }, label = { Text(b) }) }
    }
}

@Composable
fun CycleDayPicker(day: Int, onDay: (Int) -> Unit) {
    Column {
        Text("Your month restarts on day $day" + if (day == 1) " (the 1st)" else "", style = MaterialTheme.typography.bodyMedium)
        Slider(value = day.toFloat(), onValueChange = { onDay(it.toInt().coerceIn(1, 28)) }, valueRange = 1f..28f)
        Text("Pick the day your allowance or salary comes in.", color = LocalSkin.current.muted, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun PermissionRow(title: String, detail: String, granted: Boolean, action: String, onClick: () -> Unit) {
    val skin = LocalSkin.current
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Icon(if (granted) Icons.Rounded.CheckCircle else Icons.Rounded.RadioButtonUnchecked, null, tint = if (granted) skin.good else skin.muted)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(detail, color = skin.muted, style = MaterialTheme.typography.bodySmall)
        }
        if (!granted) { Spacer(Modifier.width(8.dp)); OutlinedButton(onClick = onClick) { Text(action) } }
    }
    Spacer(Modifier.height(12.dp))
}
