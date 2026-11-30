package app.sentinel.ui

import android.content.ComponentName
import android.content.Intent
import android.service.notification.NotificationListenerService
import app.sentinel.capture.CaptureListener
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.sentinel.notify.Notifier
import app.sentinel.ui.theme.SentinelTheme

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(android.graphics.Color.TRANSPARENT), SystemBarStyle.dark(android.graphics.Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) handle(intent)
        setContent {
            val theme by vm.theme.collectAsStateWithLifecycle()
            SentinelTheme(theme) { Root(vm) }
        }
    }

    override fun onResume() {
        super.onResume()
        vm.scanInbox()
        // If the phone stopped the listener, ask Android to connect it again.
        if (hasListenerAccess(this)) runCatching {
            NotificationListenerService.requestRebind(ComponentName(this, CaptureListener::class.java))
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    /** Taps on SENTINEL's notifications: open a record, a tab or a friend. */
    private fun handle(intent: Intent?) {
        intent ?: return
        intent.getLongExtra(Notifier.EXTRA_TXN, -1).takeIf { it > 0 }?.let { vm.openTxn.value = it }
        intent.getStringExtra(Notifier.EXTRA_TAB)?.let { vm.openTab.value = it }
        intent.getLongExtra(Notifier.EXTRA_PERSON, -1).takeIf { it > 0 }?.let { vm.openPerson.value = it }
    }
}
