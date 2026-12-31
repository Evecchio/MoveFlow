package ar.com.monittour.central

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import ar.com.monittour.central.ui.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val notifPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* manejado por el sistema */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestNotificationsIfNeeded()

        val store = SessionStore(this)
        val api = MonitApi()

        setContent {
            var darkMode by remember { mutableStateOf(store.darkMode) }
            var bgNotify by remember { mutableStateOf(store.bgNotifyEnabled) }
            var token by remember { mutableStateOf(store.token) }

            MonitTourTheme(darkTheme = darkMode) {
                if (token.isBlank()) {
                    var loading by remember { mutableStateOf(false) }
                    var error by remember { mutableStateOf<String?>(null) }
                    val scope = rememberCoroutineScope()

                    LoginScreen(
                        initialEmail = store.email,
                        loading = loading,
                        error = error,
                        onLogin = { email, password ->
                            scope.launch {
                                loading = true
                                error = null
                                try {
                                    val newToken = api.login(email, password)
                                    store.email = email
                                    store.token = newToken
                                    token = newToken
                                    if (bgNotify) LiveSyncService.start(this@MainActivity)
                                } catch (e: Exception) {
                                    error = e.message ?: "No se pudo iniciar sesión"
                                } finally {
                                    loading = false
                                }
                            }
                        }
                    )
                } else {
                    LaunchedEffect(token, bgNotify) {
                        if (bgNotify) LiveSyncService.start(this@MainActivity)
                        else LiveSyncService.stop(this@MainActivity)
                    }

                    MainShell(
                        api = api,
                        token = token,
                        darkMode = darkMode,
                        bgNotifyEnabled = bgNotify,
                        onToggleDarkMode = {
                            darkMode = it
                            store.darkMode = it
                        },
                        onToggleBgNotify = {
                            bgNotify = it
                            store.bgNotifyEnabled = it
                            if (it) requestNotificationsIfNeeded()
                        },
                        onInstallApk = { apkUrl ->
                            AppUpdater.downloadAndInstall(this@MainActivity, api, apkUrl)
                        },
                        onSessionExpired = {
                            LiveSyncService.stop(this@MainActivity)
                            store.clearSession()
                            token = ""
                        }
                    )
                }
            }
        }
    }

    private fun requestNotificationsIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                this,
                Manifest.permission.POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
            if (!granted) {
                notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun MainShell(
    api: MonitApi,
    token: String,
    darkMode: Boolean,
    bgNotifyEnabled: Boolean,
    onToggleDarkMode: (Boolean) -> Unit,
    onToggleBgNotify: (Boolean) -> Unit,
    onInstallApk: suspend (String) -> Unit,
    onSessionExpired: () -> Unit
) {
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var activeTab by remember { mutableStateOf(0) }
    var bookings by remember { mutableStateOf<List<BookingItem>>(emptyList()) }
    var customers by remember { mutableStateOf<List<CustomerItem>>(emptyList()) }
    var drivers by remember { mutableStateOf<List<DriverItem>>(emptyList()) }
    var health by remember { mutableStateOf<HealthInfo?>(null) }
    var settings by remember { mutableStateOf<AdminSettingsInfo?>(null) }
    var appVersion by remember { mutableStateOf<AppVersionInfo?>(null) }

    var selectedCustomer by remember { mutableStateOf<CustomerItem?>(null) }
    var activeMessages by remember { mutableStateOf<List<ChatMessageItem>>(emptyList()) }
    var refreshing by remember { mutableStateOf(false) }
    var updatingApk by remember { mutableStateOf(false) }

    suspend fun refreshAll(silent: Boolean = false) {
        if (!silent) refreshing = true
        try {
            bookings = api.getBookings(token)
            customers = api.getCustomers(token)
            drivers = api.getDrivers(token)
            health = api.getHealth()
            settings = api.getSettings(token)
            appVersion = runCatching { api.getAppVersion() }.getOrNull()
            selectedCustomer?.let { cur ->
                val (updatedCust, msgs) = api.getCustomerMessages(token, cur.id)
                selectedCustomer = updatedCust
                activeMessages = msgs
            }
        } catch (_: UnauthorizedException) {
            onSessionExpired()
        } catch (e: Exception) {
            if (!silent) snackbar.showSnackbar(e.message ?: "Error de conexión")
        } finally {
            refreshing = false
        }
    }

    LaunchedEffect(token) {
        refreshAll()
        while (true) {
            delay(20_000)
            refreshAll(silent = true)
        }
    }

    LaunchedEffect(Unit) {
        LiveEventBus.events.collect {
            refreshAll(silent = true)
        }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface
                ),
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(34.dp)
                                .background(MaterialTheme.colorScheme.primary, RoundedCornerShape(10.dp)),
                            contentAlignment = Alignment.Center
                        ) {
                            Text("MT", color = MaterialTheme.colorScheme.onPrimary, fontWeight = FontWeight.ExtraBold, fontSize = 13.sp)
                        }
                        Column {
                            Text("Monit Tour", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                                Box(
                                    modifier = Modifier
                                        .size(7.dp)
                                        .background(if (health?.waConnected == true) MonitGreen else MonitAmber, CircleShape)
                                )
                                Text(
                                    if (health?.waConnected == true) "WA en línea · 24/7" else "Central 24/7",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 11.sp
                                )
                            }
                        }
                    }
                },
                actions = {
                    IconButton(onClick = { scope.launch { refreshAll() } }) {
                        if (refreshing) {
                            CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                        } else {
                            Icon(Icons.Default.Refresh, contentDescription = "Actualizar")
                        }
                    }
                    IconButton(onClick = { onToggleDarkMode(!darkMode) }) {
                        Icon(
                            if (darkMode) Icons.Default.LightMode else Icons.Default.DarkMode,
                            contentDescription = "Cambiar tema"
                        )
                    }
                }
            )
        },
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                NavigationBarItem(
                    selected = activeTab == 0,
                    onClick = { activeTab = 0 },
                    icon = { Icon(Icons.Default.Dashboard, contentDescription = null) },
                    label = { Text("Acción") }
                )
                NavigationBarItem(
                    selected = activeTab == 1,
                    onClick = { activeTab = 1 },
                    icon = { Icon(Icons.Default.Forum, contentDescription = null) },
                    label = { Text("Bandeja") }
                )
                NavigationBarItem(
                    selected = activeTab == 2,
                    onClick = { activeTab = 2 },
                    icon = { Icon(Icons.Default.DirectionsCar, contentDescription = null) },
                    label = { Text("Choferes") }
                )
                NavigationBarItem(
                    selected = activeTab == 3,
                    onClick = { activeTab = 3 },
                    icon = { Icon(Icons.Default.Settings, contentDescription = null) },
                    label = { Text("Ajustes") }
                )
            }
        }
    ) { padding ->
        Column(modifier = Modifier.padding(padding).fillMaxSize()) {
            val ver = appVersion
            if (ver != null && ver.available && ver.versionCode > BuildConfig.VERSION_CODE) {
                Surface(
                    color = MaterialTheme.colorScheme.primaryContainer,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            "Nueva versión v${ver.versionName}",
                            color = MaterialTheme.colorScheme.onPrimaryContainer,
                            fontWeight = FontWeight.Bold,
                            fontSize = 13.sp
                        )
                        TextButton(
                            enabled = !updatingApk,
                            onClick = {
                                scope.launch {
                                    updatingApk = true
                                    try {
                                        onInstallApk(ver.apkUrl)
                                    } catch (e: Exception) {
                                        snackbar.showSnackbar(e.message ?: "Error al actualizar")
                                    } finally {
                                        updatingApk = false
                                    }
                                }
                            }
                        ) {
                            Text(if (updatingApk) "Bajando…" else "Actualizar")
                        }
                    }
                }
            }

            when (activeTab) {
                0 -> BookingsScreen(
                    bookings = bookings,
                    drivers = drivers,
                    onApprove = { id, price, note ->
                        scope.launch {
                            runCatching { api.approveBooking(token, id, price, note) }
                                .onSuccess {
                                    snackbar.showSnackbar("Presupuesto enviado al pasajero")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al aprobar") }
                        }
                    },
                    onReject = { id ->
                        scope.launch {
                            runCatching { api.rejectBooking(token, id) }
                                .onSuccess {
                                    snackbar.showSnackbar("Solicitud rechazada")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al rechazar") }
                        }
                    },
                    onDispatch = { id, drvId ->
                        scope.launch {
                            runCatching { api.dispatchDriver(token, id, drvId) }
                                .onSuccess {
                                    snackbar.showSnackbar("Chofer notificado")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al despachar") }
                        }
                    },
                    onOpenCustomerChat = { custId ->
                        activeTab = 1
                        scope.launch {
                            runCatching { api.getCustomerMessages(token, custId) }
                                .onSuccess { (c, msgs) ->
                                    selectedCustomer = c
                                    activeMessages = msgs
                                }
                        }
                    }
                )

                1 -> InboxScreen(
                    customers = customers,
                    selectedCustomer = selectedCustomer,
                    messages = activeMessages,
                    onSelectCustomer = { cust ->
                        selectedCustomer = cust
                        scope.launch {
                            runCatching { api.getCustomerMessages(token, cust.id) }
                                .onSuccess { (c, msgs) ->
                                    selectedCustomer = c
                                    activeMessages = msgs
                                }
                        }
                    },
                    onBackToList = { selectedCustomer = null },
                    onSendReply = { custId, text ->
                        scope.launch {
                            runCatching { api.replyCustomer(token, custId, text) }
                                .onSuccess {
                                    val (c, msgs) = api.getCustomerMessages(token, custId)
                                    selectedCustomer = c
                                    activeMessages = msgs
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al enviar") }
                        }
                    },
                    onToggleAi = { custId ->
                        scope.launch {
                            runCatching { api.toggleCustomerAi(token, custId) }
                                .onSuccess { updated ->
                                    selectedCustomer = updated
                                    snackbar.showSnackbar(if (updated.aiPaused) "IA pausada" else "IA activada")
                                    refreshAll(silent = true)
                                }
                        }
                    }
                )

                2 -> DriversScreen(
                    drivers = drivers,
                    onCreateDriver = { name, phone, vt, model, plate ->
                        scope.launch {
                            runCatching { api.createDriver(token, name, phone, vt, model, plate) }
                                .onSuccess {
                                    snackbar.showSnackbar("Chofer agregado")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar chofer") }
                        }
                    }
                )

                3 -> SettingsScreen(
                    health = health,
                    settings = settings,
                    darkMode = darkMode,
                    bgNotifyEnabled = bgNotifyEnabled,
                    appVersion = appVersion,
                    updatingApk = updatingApk,
                    onToggleDarkMode = onToggleDarkMode,
                    onToggleBgNotify = onToggleBgNotify,
                    onToggleCentral = { enabled ->
                        scope.launch {
                            runCatching { api.updateSettings(token, centralEnabled = enabled) }
                                .onSuccess { refreshAll(silent = true) }
                        }
                    },
                    onTogglePreapproval = { enabled ->
                        scope.launch {
                            runCatching { api.updateSettings(token, requirePreapprovalAll = enabled) }
                                .onSuccess { refreshAll(silent = true) }
                        }
                    },
                    onInstallUpdate = {
                        val url = appVersion?.apkUrl ?: return@SettingsScreen
                        scope.launch {
                            updatingApk = true
                            try {
                                onInstallApk(url)
                            } catch (e: Exception) {
                                snackbar.showSnackbar(e.message ?: "Error al descargar")
                            } finally {
                                updatingApk = false
                            }
                        }
                    },
                    onLogout = onSessionExpired
                )
            }
        }
    }
}
