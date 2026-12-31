package ar.com.monittour.central

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.fragment.app.FragmentActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.view.WindowCompat
import ar.com.monittour.central.ui.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File

class MainActivity : FragmentActivity() {
    private val notifPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestNotificationsIfNeeded()

        val store = SessionStore(this)
        val api = MonitApi { store.serverUrl }

        setContent {
            var darkMode by remember { mutableStateOf(store.darkMode) }
            var bgNotify by remember { mutableStateOf(store.bgNotifyEnabled) }
            var biometricAppLock by remember { mutableStateOf(store.biometricAppLock) }
            var biometricConfirmActions by remember { mutableStateOf(store.biometricConfirmActions) }
            var isAppUnlocked by remember { mutableStateOf(!store.biometricAppLock || store.token.isBlank()) }
            var lockError by remember { mutableStateOf<String?>(null) }
            var serverUrl by remember { mutableStateOf(store.serverUrl) }
            var showServerSetup by remember { mutableStateOf(false) }
            var token by remember { mutableStateOf(store.token) }
            var branding by remember { mutableStateOf(store.loadCachedBranding()) }

            // Actualizar color e íconos de la barra de estado y navegación según Modo Oscuro / Claro
            SideEffect {
                val barColor = if (darkMode) 0xFF0B1120.toInt() else 0xFFFFFFFF.toInt()
                window.statusBarColor = barColor
                window.navigationBarColor = barColor
                val controller = WindowCompat.getInsetsController(window, window.decorView)
                controller.isAppearanceLightStatusBars = !darkMode
                controller.isAppearanceLightNavigationBars = !darkMode
            }

            MoveFlowTheme(darkTheme = darkMode, accentHex = branding.accentColor) {
                if (showServerSetup) {
                    ServerSetupScreen(
                        currentUrl = serverUrl,
                        api = api,
                        onBack = { showServerSetup = false },
                        onServerSelected = { newUrl ->
                            val changed = !newUrl.equals(serverUrl, ignoreCase = true)
                            store.serverUrl = newUrl
                            serverUrl = newUrl
                            showServerSetup = false
                            if (changed) {
                                LiveSyncService.stop(this@MainActivity)
                                store.clearSession()
                                branding = TenantBranding()
                                token = ""
                            }
                        }
                    )
                } else if (token.isBlank()) {
                    var loading by remember { mutableStateOf(false) }
                    var error by remember { mutableStateOf<String?>(null) }
                    val scope = rememberCoroutineScope()

                    LoginScreen(
                        initialEmail = store.email,
                        serverUrl = serverUrl,
                        loading = loading,
                        error = error,
                        onPreviewAccent = { hex -> branding = branding.copy(accentColor = hex) },
                        onOpenServerSetup = { showServerSetup = true },
                        onLogin = { email, password ->
                            scope.launch {
                                loading = true
                                error = null
                                try {
                                    val (newToken, tenant) = api.login(email, password)
                                    store.email = email
                                    store.token = newToken
                                    store.saveBranding(tenant)
                                    branding = tenant
                                    isAppUnlocked = true
                                    token = newToken
                                    if (bgNotify) LiveSyncService.start(this@MainActivity)
                                } catch (e: Exception) {
                                    error = e.message ?: "No se pudo iniciar sesión"
                                } finally {
                                    loading = false
                                }
                            }
                        },
                        onRegister = { company, email, password, accent ->
                            scope.launch {
                                loading = true
                                error = null
                                try {
                                    val (newToken, tenant) = api.registerTenant(company, email, password, accent)
                                    store.email = email
                                    store.token = newToken
                                    store.saveBranding(tenant)
                                    branding = tenant
                                    isAppUnlocked = true
                                    token = newToken
                                    if (bgNotify) LiveSyncService.start(this@MainActivity)
                                } catch (e: Exception) {
                                    error = e.message ?: "No se pudo crear la empresa"
                                } finally {
                                    loading = false
                                }
                            }
                        }
                    )
                } else if (biometricAppLock && !isAppUnlocked) {
                    LaunchedEffect(Unit) {
                        BiometricHelper.authenticate(
                            activity = this@MainActivity,
                            title = "Desbloquear ${branding.name}",
                            subtitle = "Usá tu huella, rostro o PIN del dispositivo",
                            onSuccess = {
                                lockError = null
                                isAppUnlocked = true
                            },
                            onError = { msg -> lockError = msg }
                        )
                    }
                    Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                        Column(
                            modifier = Modifier.fillMaxSize().padding(28.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.Center
                        ) {
                            BrandLogoBox(companyName = branding.name, logoUrl = branding.logoUrl, size = 64.dp, cornerRadius = 18.dp)
                            Spacer(Modifier.height(16.dp))
                            Text(branding.name, fontWeight = FontWeight.Bold, fontSize = 20.sp)
                            Spacer(Modifier.height(6.dp))
                            Text(
                                "Acceso protegido con huella o PIN",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 13.sp
                            )
                            lockError?.let {
                                Spacer(Modifier.height(12.dp))
                                Text(it, color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                            }
                            Spacer(Modifier.height(24.dp))
                            Button(
                                onClick = {
                                    BiometricHelper.authenticate(
                                        activity = this@MainActivity,
                                        title = "Desbloquear ${branding.name}",
                                        subtitle = "Usá tu huella, rostro o PIN del dispositivo",
                                        onSuccess = {
                                            lockError = null
                                            isAppUnlocked = true
                                        },
                                        onError = { msg -> lockError = msg }
                                    )
                                },
                                modifier = Modifier.fillMaxWidth().height(48.dp)
                            ) {
                                Icon(Icons.Default.Fingerprint, contentDescription = null)
                                Spacer(Modifier.width(8.dp))
                                Text("Desbloquear con huella o PIN", fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                } else {
                    LaunchedEffect(token, bgNotify) {
                        if (bgNotify) LiveSyncService.start(this@MainActivity)
                        else LiveSyncService.stop(this@MainActivity)
                    }

                    MainShell(
                        activity = this@MainActivity,
                        api = api,
                        token = token,
                        serverUrl = serverUrl,
                        branding = branding,
                        onOpenServerSetup = { showServerSetup = true },
                        onBrandingUpdated = {
                            branding = it
                            store.saveBranding(it)
                        },
                        darkMode = darkMode,
                        bgNotifyEnabled = bgNotify,
                        biometricAppLock = biometricAppLock,
                        biometricConfirmActions = biometricConfirmActions,
                        onToggleDarkMode = {
                            darkMode = it
                            store.darkMode = it
                        },
                        onToggleBgNotify = {
                            bgNotify = it
                            store.bgNotifyEnabled = it
                            if (it) requestNotificationsIfNeeded()
                        },
                        onToggleBiometricAppLock = { enabled ->
                            if (!enabled) {
                                biometricAppLock = false
                                store.biometricAppLock = false
                                isAppUnlocked = true
                            } else {
                                BiometricHelper.authenticate(
                                    activity = this@MainActivity,
                                    title = "Activar bloqueo con huella o PIN",
                                    subtitle = "Confirmá tu identidad para proteger el acceso a la app",
                                    onSuccess = {
                                        biometricAppLock = true
                                        store.biometricAppLock = true
                                    }
                                )
                            }
                        },
                        onToggleBiometricConfirmActions = { enabled ->
                            if (!enabled) {
                                biometricConfirmActions = false
                                store.biometricConfirmActions = false
                            } else {
                                BiometricHelper.authenticate(
                                    activity = this@MainActivity,
                                    title = "Proteger acciones del Asistente",
                                    subtitle = "Confirmá tu identidad para exigir huella o PIN en cambios",
                                    onSuccess = {
                                        biometricConfirmActions = true
                                        store.biometricConfirmActions = true
                                    }
                                )
                            }
                        },
                        onInstallApk = { apkUrl ->
                            AppUpdater.downloadAndInstall(this@MainActivity, api, apkUrl)
                        },
                        onSessionExpired = {
                            LiveSyncService.stop(this@MainActivity)
                            store.clearSession()
                            branding = TenantBranding()
                            isAppUnlocked = true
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
    activity: FragmentActivity,
    api: MonitApi,
    token: String,
    serverUrl: String,
    branding: TenantBranding,
    onOpenServerSetup: () -> Unit,
    onBrandingUpdated: (TenantBranding) -> Unit,
    darkMode: Boolean,
    bgNotifyEnabled: Boolean,
    biometricAppLock: Boolean,
    biometricConfirmActions: Boolean,
    onToggleDarkMode: (Boolean) -> Unit,
    onToggleBgNotify: (Boolean) -> Unit,
    onToggleBiometricAppLock: (Boolean) -> Unit,
    onToggleBiometricConfirmActions: (Boolean) -> Unit,
    onInstallApk: suspend (String) -> Unit,
    onSessionExpired: () -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var activeTab by remember { mutableStateOf(0) }
    var bookings by remember { mutableStateOf<List<BookingItem>>(emptyList()) }
    var customers by remember { mutableStateOf<List<CustomerItem>>(emptyList()) }
    var crmCustomers by remember { mutableStateOf<List<CrmCustomerItem>>(emptyList()) }
    var crmOverview by remember { mutableStateOf<CrmOverviewInfo?>(null) }
    var selectedProfile by remember { mutableStateOf<CrmCustomerDetail?>(null) }
    var drivers by remember { mutableStateOf<List<DriverItem>>(emptyList()) }
    var pricingRules by remember { mutableStateOf<List<PricingRuleItem>>(emptyList()) }
    var integrations by remember { mutableStateOf<List<IntegrationItem>>(emptyList()) }
    var showPricingScreen by remember { mutableStateOf(false) }
    var showWaQrDialog by remember { mutableStateOf(false) }
    var waStatus by remember { mutableStateOf<WaStatusInfo?>(null) }
    var waLoading by remember { mutableStateOf(false) }
    var health by remember { mutableStateOf<HealthInfo?>(null) }
    var systemStatus by remember { mutableStateOf<SystemStatusInfo?>(null) }
    var settings by remember { mutableStateOf<AdminSettingsInfo?>(null) }
    var appVersion by remember { mutableStateOf<AppVersionInfo?>(null) }

    var selectedCustomer by remember { mutableStateOf<CustomerItem?>(null) }
    var activeMessages by remember { mutableStateOf<List<ChatMessageItem>>(emptyList()) }
    var agentGeminiConfigured by remember { mutableStateOf(true) }
    var agentThreads by remember { mutableStateOf<List<AgentThreadItem>>(emptyList()) }
    var activeAgentThread by remember { mutableStateOf<AgentThreadItem?>(null) }
    var agentMessages by remember { mutableStateOf<List<AgentMessageItem>>(emptyList()) }
    var agentSending by remember { mutableStateOf(false) }
    var processingAgentActionId by remember { mutableStateOf<Int?>(null) }
    var refreshing by remember { mutableStateOf(false) }
    var updatingApk by remember { mutableStateOf(false) }

    suspend fun refreshAgent() {
        runCatching { api.getAgentThreads(token) }.getOrNull()?.let { res ->
            agentGeminiConfigured = res.geminiConfigured
            agentThreads = res.threads
            val cur = activeAgentThread?.let { prev -> res.threads.find { it.id == prev.id } }
                ?: res.threads.firstOrNull()
            if (cur != null) {
                activeAgentThread = cur
                runCatching { api.getAgentMessages(token, cur.id) }.getOrNull()?.let { agentMessages = it }
            }
        }
    }

    val logoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
        if (uri != null) {
            scope.launch {
                runCatching {
                    val bytes = context.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                        ?: throw IllegalStateException("No se pudo leer la imagen")
                    api.uploadLogo(token, bytes)
                }.onSuccess { updated ->
                    onBrandingUpdated(updated)
                    snackbar.showSnackbar("Logo actualizado")
                }.onFailure {
                    snackbar.showSnackbar(it.message ?: "Error al subir logo")
                }
            }
        }
    }

    suspend fun refreshAll(silent: Boolean = false) {
        if (!silent) refreshing = true
        try {
            bookings = api.getBookings(token)
            customers = api.getCustomers(token)
            runCatching { api.getCrmCustomers(token) }.getOrNull()?.let { crmCustomers = it }
            runCatching { api.getCrmOverview(token) }.getOrNull()?.let { crmOverview = it }
            drivers = api.getDrivers(token)
            runCatching { api.getPricing(token) }.getOrNull()?.let { pricingRules = it }
            health = api.getHealth()
            runCatching { api.getSystemStatus(token) }.getOrNull()?.let { systemStatus = it }
            settings = api.getSettings(token)
            runCatching { api.getBranding(token) }.getOrNull()?.let { onBrandingUpdated(it) }
            runCatching { api.getIntegrations(token) }.getOrNull()?.let { integrations = it }
            refreshAgent()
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
        LiveEventBus.events.collect { refreshAll(silent = true) }
    }

    if (showPricingScreen) {
        PricingManagerScreen(
            rules = pricingRules,
            currency = branding.currency,
            onBack = { showPricingScreen = false },
            onSaveRule = { id, zone, vt, base, perKm, cur ->
                scope.launch {
                    runCatching { api.savePricingRule(token, id, zone, vt, base, perKm, cur) }
                        .onSuccess {
                            snackbar.showSnackbar("Tarifa guardada")
                            runCatching { api.getPricing(token) }.getOrNull()?.let { pricingRules = it }
                        }
                        .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar tarifa") }
                }
            },
            onDeleteRule = { ruleId ->
                scope.launch {
                    runCatching { api.deletePricingRule(token, ruleId) }
                        .onSuccess {
                            snackbar.showSnackbar("Tarifa eliminada")
                            runCatching { api.getPricing(token) }.getOrNull()?.let { pricingRules = it }
                        }
                        .onFailure { snackbar.showSnackbar(it.message ?: "Error al eliminar tarifa") }
                }
            }
        )
        return
    }

    if (showWaQrDialog) {
        LaunchedEffect(Unit) {
            waLoading = true
            waStatus = runCatching { api.getWhatsappStatus(token) }.getOrNull()
            waLoading = false
        }
        WhatsappQrDialog(
            waStatus = waStatus,
            loading = waLoading,
            onRefresh = {
                scope.launch {
                    waLoading = true
                    waStatus = runCatching { api.getWhatsappStatus(token) }.getOrNull()
                    waLoading = false
                }
            },
            onLogoutWa = {
                scope.launch {
                    waLoading = true
                    runCatching { api.logoutWhatsapp(token) }
                    delay(1500)
                    waStatus = runCatching { api.getWhatsappStatus(token) }.getOrNull()
                    waLoading = false
                    refreshAll(silent = true)
                }
            },
            onDismiss = { showWaQrDialog = false }
        )
    }

    val imeVisible = WindowInsets.ime.getBottom(LocalDensity.current) > 0

    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surface),
                title = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        BrandLogoBox(companyName = branding.name, logoUrl = branding.logoUrl, size = 34.dp, cornerRadius = 10.dp)
                        Column {
                            Text(
                                branding.name,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                lineHeight = 18.sp
                            )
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
                        if (refreshing) CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                        else Icon(Icons.Default.Refresh, contentDescription = "Actualizar")
                    }
                    IconButton(onClick = { onToggleDarkMode(!darkMode) }) {
                        Icon(if (darkMode) Icons.Default.LightMode else Icons.Default.DarkMode, contentDescription = "Tema")
                    }
                }
            )
        },
        bottomBar = {
            if (!imeVisible) {
                NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                    NavigationBarItem(selected = activeTab == 0, onClick = { activeTab = 0 }, icon = { Icon(Icons.Default.Dashboard, null) }, label = { Text("Acción", maxLines = 1, fontSize = 11.sp) })
                    NavigationBarItem(selected = activeTab == 1, onClick = { activeTab = 1 }, icon = { Icon(Icons.Default.People, null) }, label = { Text("CRM", maxLines = 1, fontSize = 11.sp) })
                    NavigationBarItem(selected = activeTab == 2, onClick = { activeTab = 2 }, icon = { Icon(Icons.Default.AutoAwesome, null) }, label = { Text("Asistente", maxLines = 1, fontSize = 11.sp) })
                    NavigationBarItem(selected = activeTab == 3, onClick = { activeTab = 3 }, icon = { Icon(Icons.Default.DirectionsCar, null) }, label = { Text("Choferes", maxLines = 1, fontSize = 11.sp) })
                    NavigationBarItem(selected = activeTab == 4, onClick = { activeTab = 4 }, icon = { Icon(Icons.Default.Settings, null) }, label = { Text("Ajustes", maxLines = 1, fontSize = 11.sp) })
                }
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .consumeWindowInsets(padding)
                .imePadding()
                .fillMaxSize()
        ) {
            val ver = appVersion
            if (ver != null && ver.available && ver.versionCode > BuildConfig.VERSION_CODE) {
                Surface(color = MaterialTheme.colorScheme.primaryContainer, modifier = Modifier.fillMaxWidth()) {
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
                                    runCatching { onInstallApk(ver.apkUrl) }
                                        .onFailure { snackbar.showSnackbar(it.message ?: "Error al actualizar") }
                                    updatingApk = false
                                }
                            }
                        ) { Text(if (updatingApk) "Bajando…" else "Actualizar") }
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
                                .onSuccess { snackbar.showSnackbar("Presupuesto enviado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al aprobar") }
                        }
                    },
                    onReject = { id ->
                        scope.launch {
                            runCatching { api.rejectBooking(token, id) }
                                .onSuccess { snackbar.showSnackbar("Solicitud rechazada"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al rechazar") }
                        }
                    },
                    onDispatch = { id, drvId ->
                        scope.launch {
                            runCatching { api.dispatchDriver(token, id, drvId) }
                                .onSuccess { snackbar.showSnackbar("Chofer notificado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al despachar") }
                        }
                    },
                    onDeleteBooking = { id ->
                        scope.launch {
                            runCatching { api.deleteBooking(token, id) }
                                .onSuccess { snackbar.showSnackbar("Traslado eliminado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo eliminar") }
                        }
                    },
                    onDeleteCustomer = { custId ->
                        scope.launch {
                            runCatching { api.deleteCustomer(token, custId) }
                                .onSuccess {
                                    if (selectedCustomer?.id == custId) {
                                        selectedCustomer = null
                                        activeMessages = emptyList()
                                    }
                                    snackbar.showSnackbar("Cliente y conversación eliminados")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo eliminar") }
                        }
                    },
                    onOpenCustomerChat = { custId ->
                        activeTab = 1
                        scope.launch {
                            runCatching { api.getCustomerMessages(token, custId) }
                                .onSuccess { (c, msgs) -> selectedCustomer = c; activeMessages = msgs }
                        }
                    }
                )

                1 -> CrmScreen(
                    customers = customers,
                    selectedChatCustomer = selectedCustomer,
                    activeMessages = activeMessages,
                    crmCustomers = crmCustomers,
                    crmOverview = crmOverview,
                    selectedProfile = selectedProfile,
                    onSelectChatCustomer = { cust ->
                        selectedCustomer = cust
                        scope.launch {
                            runCatching { api.getCustomerMessages(token, cust.id) }
                                .onSuccess { (c, msgs) -> selectedCustomer = c; activeMessages = msgs }
                        }
                    },
                    onBackFromChat = { selectedCustomer = null },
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
                    },
                    onDeleteCustomer = { custId ->
                        scope.launch {
                            runCatching { api.deleteCustomer(token, custId) }
                                .onSuccess {
                                    selectedCustomer = null
                                    selectedProfile = null
                                    activeMessages = emptyList()
                                    snackbar.showSnackbar("Cliente y conversación eliminados")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo eliminar") }
                        }
                    },
                    onOpenProfile = { custId ->
                        scope.launch {
                            runCatching { api.getCrmCustomerDetail(token, custId) }
                                .onSuccess { selectedProfile = it }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo abrir la ficha") }
                        }
                    },
                    onCloseProfile = { selectedProfile = null },
                    onSaveProfile = { custId, name, phone, email, company, tags, notes ->
                        scope.launch {
                            runCatching { api.updateCrmCustomer(token, custId, name, phone, email, company, tags, notes) }
                                .onSuccess {
                                    snackbar.showSnackbar("Ficha guardada")
                                    selectedProfile = runCatching { api.getCrmCustomerDetail(token, custId) }.getOrNull()
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar ficha") }
                        }
                    },
                    onOpenChatById = { custId ->
                        scope.launch {
                            runCatching { api.getCustomerMessages(token, custId) }
                                .onSuccess { (c, msgs) -> selectedCustomer = c; activeMessages = msgs }
                        }
                    }
                )

                2 -> AgentScreen(
                    companyName = branding.name,
                    geminiConfigured = agentGeminiConfigured,
                    threads = agentThreads,
                    activeThread = activeAgentThread,
                    messages = agentMessages,
                    sending = agentSending,
                    processingActionId = processingAgentActionId,
                    biometricConfirmEnabled = biometricConfirmActions,
                    onSelectThread = { t ->
                        activeAgentThread = t
                        scope.launch {
                            runCatching { api.getAgentMessages(token, t.id) }
                                .onSuccess { agentMessages = it }
                        }
                    },
                    onNewThread = {
                        scope.launch {
                            runCatching { api.createAgentThread(token) }
                                .onSuccess { created ->
                                    activeAgentThread = created
                                    agentMessages = emptyList()
                                    agentThreads = listOf(created) + agentThreads
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo crear charla") }
                        }
                    },
                    onDeleteThread = { tid ->
                        scope.launch {
                            runCatching { api.deleteAgentThread(token, tid) }
                                .onSuccess {
                                    if (activeAgentThread?.id == tid) {
                                        activeAgentThread = null
                                        agentMessages = emptyList()
                                    }
                                    refreshAgent()
                                }
                        }
                    },
                    onSendMessage = { text ->
                        scope.launch {
                            agentSending = true
                            try {
                                val thread = activeAgentThread ?: api.createAgentThread(token).also {
                                    activeAgentThread = it
                                    agentThreads = listOf(it) + agentThreads
                                }
                                // Optimistic user bubble
                                agentMessages = agentMessages + AgentMessageItem(
                                    id = -(agentMessages.size + 1),
                                    threadId = thread.id,
                                    role = "user",
                                    content = text,
                                    toolsUsed = emptyList(),
                                    pendingAction = null,
                                    uiAction = null,
                                    createdAt = null
                                )
                                val (updatedThread, _) = api.sendAgentMessage(token, thread.id, text)
                                activeAgentThread = updatedThread
                                agentMessages = api.getAgentMessages(token, updatedThread.id)
                                refreshAgent()
                            } catch (e: Exception) {
                                snackbar.showSnackbar(e.message ?: "Error al consultar al Asistente")
                            } finally {
                                agentSending = false
                            }
                        }
                    },
                    onConfirmAction = { act ->
                        val executeConfirm = {
                            scope.launch {
                                processingAgentActionId = act.id
                                runCatching { api.confirmAgentAction(token, act.id) }
                                    .onSuccess { (ok, detail) ->
                                        snackbar.showSnackbar(detail.ifBlank { if (ok) "Acción aplicada" else "No se pudo aplicar" })
                                        refreshAll(silent = true)
                                    }
                                    .onFailure { snackbar.showSnackbar(it.message ?: "Error al confirmar") }
                                processingAgentActionId = null
                            }
                        }
                        if (biometricConfirmActions) {
                            BiometricHelper.authenticate(
                                activity = activity,
                                title = "Confirmar acción del Asistente",
                                subtitle = act.summary.take(90),
                                onSuccess = { executeConfirm() },
                                onError = { err -> scope.launch { snackbar.showSnackbar(err) } }
                            )
                        } else {
                            executeConfirm()
                        }
                    },
                    onCancelAction = { act ->
                        scope.launch {
                            processingAgentActionId = act.id
                            runCatching { api.cancelAgentAction(token, act.id) }
                                .onSuccess {
                                    snackbar.showSnackbar("Acción cancelada")
                                    refreshAgent()
                                }
                            processingAgentActionId = null
                        }
                    },
                    onUiAction = { uiAct ->
                        when (uiAct.type) {
                            "server_setup" -> onOpenServerSetup()
                            "whatsapp_qr" -> showWaQrDialog = true
                            "pricing_manager" -> showPricingScreen = true
                            else -> onOpenServerSetup()
                        }
                    },
                    onOpenGeminiSettings = { activeTab = 4 }
                )

                3 -> DriversScreen(
                    drivers = drivers,
                    onCreateDriver = { name, phone, vt, model, plate ->
                        scope.launch {
                            runCatching { api.createDriver(token, name, phone, vt, model, plate) }
                                .onSuccess { snackbar.showSnackbar("Chofer agregado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar chofer") }
                        }
                    },
                    onDeleteDriver = { drvId ->
                        scope.launch {
                            runCatching { api.deleteDriver(token, drvId) }
                                .onSuccess { snackbar.showSnackbar("Chofer eliminado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo eliminar") }
                        }
                    }
                )

                4 -> SettingsScreen(
                    branding = branding,
                    serverUrl = serverUrl,
                    systemStatus = systemStatus,
                    health = health,
                    settings = settings,
                    integrations = integrations,
                    darkMode = darkMode,
                    bgNotifyEnabled = bgNotifyEnabled,
                    biometricAppLock = biometricAppLock,
                    biometricConfirmActions = biometricConfirmActions,
                    appVersion = appVersion,
                    updatingApk = updatingApk,
                    onOpenServerSetup = onOpenServerSetup,
                    onOpenPricing = { showPricingScreen = true },
                    onOpenWaQr = { showWaQrDialog = true },
                    onChangePassword = { cur, nxt ->
                        scope.launch {
                            runCatching { api.changePassword(token, cur, nxt) }
                                .onSuccess { snackbar.showSnackbar("Contraseña actualizada") }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al cambiar contraseña") }
                        }
                    },
                    onSaveBranding = { name, color ->
                        scope.launch {
                            runCatching { api.updateBranding(token, name, color) }
                                .onSuccess { onBrandingUpdated(it); snackbar.showSnackbar("Marca actualizada") }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar marca") }
                        }
                    },
                    onPickLogo = { logoPicker.launch("image/*") },
                    onCreateBrandedShortcut = {
                        scope.launch {
                            val ok = requestBrandedHomeShortcut(context, branding.name, branding.logoUrl)
                            snackbar.showSnackbar(if (ok) "Acceso directo enviado al inicio" else "Tu lanzador no admite accesos directos fijados")
                        }
                    },
                    onSaveIntegration = { provider, enabled, cfg ->
                        scope.launch {
                            runCatching { api.saveIntegration(token, provider, enabled, cfg) }
                                .onSuccess { snackbar.showSnackbar("Integración guardada cifrada"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al guardar") }
                        }
                    },
                    onFetchGeminiModels = { apiKey -> api.fetchGeminiModels(token, apiKey) },
                    onTestIntegration = { provider ->
                        scope.launch {
                            runCatching { api.testIntegration(token, provider) }
                                .onSuccess { (_, detail) -> snackbar.showSnackbar(detail.ifBlank { "Prueba completada" }) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al probar") }
                        }
                    },
                    onDeleteIntegration = { provider ->
                        scope.launch {
                            runCatching { api.deleteIntegration(token, provider) }
                                .onSuccess { snackbar.showSnackbar("Credencial eliminada"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al quitar") }
                        }
                    },
                    onExportData = {
                        scope.launch {
                            runCatching {
                                val dir = File(context.cacheDir, "updates").apply { mkdirs() }
                                val zipFile = api.downloadExportZip(token, File(dir, "moveflow_export.zip"))
                                val uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", zipFile)
                                val share = Intent(Intent.ACTION_SEND).apply {
                                    type = "application/zip"
                                    putExtra(Intent.EXTRA_STREAM, uri)
                                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                }
                                context.startActivity(Intent.createChooser(share, "Guardar respaldo MoveFlow"))
                            }.onFailure { snackbar.showSnackbar(it.message ?: "Error al exportar") }
                        }
                    },
                    onPurgeOlder = { days ->
                        scope.launch {
                            runCatching { api.purgeData(token, "older_than_days", days = days) }
                                .onSuccess { snackbar.showSnackbar("Historial antiguo eliminado"); refreshAll(silent = true) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al purgar") }
                        }
                    },
                    onPurgeAllActivity = { confirm ->
                        scope.launch {
                            runCatching { api.purgeData(token, "all_activity", confirmName = confirm) }
                                .onSuccess {
                                    selectedCustomer = null
                                    activeMessages = emptyList()
                                    snackbar.showSnackbar("Actividad vaciada correctamente")
                                    refreshAll(silent = true)
                                }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al vaciar") }
                        }
                    },
                    onDeleteTenant = { confirm ->
                        scope.launch {
                            runCatching { api.deleteTenant(token, confirm) }
                                .onSuccess { onSessionExpired() }
                                .onFailure { snackbar.showSnackbar(it.message ?: "No se pudo eliminar") }
                        }
                    },
                    onToggleDarkMode = onToggleDarkMode,
                    onToggleBgNotify = onToggleBgNotify,
                    onToggleBiometricAppLock = onToggleBiometricAppLock,
                    onToggleBiometricConfirmActions = onToggleBiometricConfirmActions,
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
                            runCatching { onInstallApk(url) }
                                .onFailure { snackbar.showSnackbar(it.message ?: "Error al descargar") }
                            updatingApk = false
                        }
                    },
                    onLogout = onSessionExpired
                )
            }
        }
    }
}
