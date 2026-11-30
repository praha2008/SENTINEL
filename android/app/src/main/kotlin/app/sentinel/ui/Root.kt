package app.sentinel.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.QrCodeScanner
import androidx.compose.material.icons.automirrored.rounded.ReceiptLong
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.sentinel.core.model.Txn
import app.sentinel.data.AppState
import app.sentinel.ui.theme.LocalSkin
import app.sentinel.ui.theme.SkinBackground
import app.sentinel.ui.theme.WebBurst
import app.sentinel.ui.theme.WebBurstLayer
import app.sentinel.ui.theme.rememberWebBurst
import app.sentinel.ui.theme.TapWebLayer
import app.sentinel.ui.theme.catchTaps
import app.sentinel.ui.theme.rememberTapWebs

enum class Tab(val label: String, val icon: ImageVector) {
    HOME("Home", Icons.Rounded.Home),
    SPENDS("Spends", Icons.AutoMirrored.Rounded.ReceiptLong),
    SCAN("Scan & Pay", Icons.Rounded.QrCodeScanner),
    FRIENDS("Friends", Icons.Rounded.Groups),
    SETTINGS("Settings", Icons.Rounded.Settings),
}

val LocalBurst = staticCompositionLocalOf { WebBurst() }

/** Which record the edit sheet shows: [txn] null = a new one, prefilled from [draft]. */
data class EditTarget(val txn: Txn?, val draft: Txn? = null)

@Composable
fun Root(vm: AppViewModel) {
    val onboarded by vm.onboarded.collectAsStateWithLifecycle()
    val state by vm.state.collectAsStateWithLifecycle()
    val burst = rememberWebBurst()
    val webs = rememberTapWebs()
    CompositionLocalProvider(LocalBurst provides burst) {
        SkinBackground {
            Box(Modifier.fillMaxSize().catchTaps(webs)) {
                val s = state
                when {
                    !onboarded -> Onboarding(vm)
                    s != null -> Main(vm, s)
                }
            }
            WebBurstLayer(burst)
            TapWebLayer(webs)
        }
    }
}

@Composable
private fun Main(vm: AppViewModel, s: AppState) {
    val skin = LocalSkin.current
    var tab by rememberSaveable { mutableStateOf(Tab.HOME) }
    var editing by remember { mutableStateOf<EditTarget?>(null) }
    var personSheet by remember { mutableStateOf<Long?>(null) }
    val snack = remember { SnackbarHostState() }

    val toast by vm.toast.collectAsStateWithLifecycle()
    LaunchedEffect(toast) { toast?.let { snack.showSnackbar(it); vm.toast.value = null } }

    val openTxn by vm.openTxn.collectAsStateWithLifecycle()
    LaunchedEffect(openTxn) {
        val id = openTxn ?: return@LaunchedEffect
        vm.openTxn.value = null
        val t = vm.repo.txn(id)
        if (t != null) { tab = Tab.SPENDS; editing = EditTarget(t) } else vm.say("That record was already removed")
    }
    val openTab by vm.openTab.collectAsStateWithLifecycle()
    LaunchedEffect(openTab) {
        openTab?.let { name -> Tab.entries.firstOrNull { it.name.equals(name, true) }?.let { tab = it } }
        vm.openTab.value = null
    }
    val openPerson by vm.openPerson.collectAsStateWithLifecycle()
    LaunchedEffect(openPerson) {
        openPerson?.let { tab = Tab.FRIENDS; personSheet = it }
        vm.openPerson.value = null
    }
    val payRequest by vm.payRequest.collectAsStateWithLifecycle()
    LaunchedEffect(payRequest) { if (payRequest != null) tab = Tab.SCAN }

    BackHandler(enabled = tab != Tab.HOME) { tab = Tab.HOME }

    Scaffold(
        containerColor = Color.Transparent,
        snackbarHost = { SnackbarHost(snack) },
        bottomBar = {
            NavigationBar(containerColor = skin.card.copy(alpha = 0.96f), tonalElevation = 0.dp) {
                Tab.entries.forEach { t ->
                    val selected = t == tab
                    NavigationBarItem(
                        selected = selected,
                        onClick = { tab = t },
                        icon = {
                            if (t == Tab.SCAN) {
                                Box(Modifier.size(44.dp).clip(CircleShape).background(skin.accent), contentAlignment = Alignment.Center) {
                                    Icon(t.icon, t.label, tint = if (skin.choice.name == "JARVIS") Color(0xFF00131A) else Color.White)
                                }
                            } else Icon(t.icon, t.label)
                        },
                        label = { Text(if (t == Tab.SCAN) "Pay" else t.label) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = skin.accent, selectedTextColor = skin.accent,
                            indicatorColor = if (t == Tab.SCAN) Color.Transparent else skin.accent.copy(alpha = 0.15f),
                            unselectedIconColor = skin.muted, unselectedTextColor = skin.muted,
                        ),
                    )
                }
            }
        },
    ) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            when (tab) {
                Tab.HOME -> HomeScreen(vm, s, onEdit = { editing = it }, goTo = { tab = it }, openPerson = { personSheet = it })
                Tab.SPENDS -> SpendsScreen(s, onEdit = { editing = it })
                Tab.SCAN -> ScanPayScreen(vm, s, done = { tab = Tab.HOME })
                Tab.FRIENDS -> FriendsScreen(vm, s, openPerson = { personSheet = it })
                Tab.SETTINGS -> SettingsScreen(vm, s)
            }
        }
    }

    editing?.let { target ->
        EditTxnSheet(vm, s, target, onDismiss = { editing = null })
    }
    personSheet?.let { id ->
        val p = s.peopleById[id]
        if (p == null) personSheet = null
        else FriendSheet(vm, s, p, onDismiss = { personSheet = null }, onEdit = { editing = it },
            onPay = { amount -> vm.payRequest.value = PayRequest(p, amount); personSheet = null })
    }
}
