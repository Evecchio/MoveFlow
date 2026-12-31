package ar.com.monittour.central.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.*
import kotlinx.coroutines.launch

@Composable
fun DriversScreen(
    drivers: List<DriverItem>,
    onCreateDriver: (name: String, phone: String, vehicleType: String, model: String, plate: String) -> Unit,
    onDeleteDriver: (driverId: Int) -> Unit
) {
    val context = LocalContext.current
    var showAdd by remember { mutableStateOf(false) }
    var deleteTarget by remember { mutableStateOf<DriverItem?>(null) }

    Box(modifier = Modifier.fillMaxSize()) {
        if (drivers.isEmpty()) {
            EmptyStateView(
                icon = Icons.Default.DirectionsCar,
                title = "Sin choferes cargados",
                subtitle = "Sumá los choferes de tu flota para asignar traslados en 1 toque.",
                actionLabel = "Agregar chofer",
                onAction = { showAdd = true }
            )
        } else {
            LazyColumn(
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                items(drivers, key = { it.id }) { drv ->
                    MoveFlowCard {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            BrandLogoBox(companyName = drv.name, logoUrl = null, size = 40.dp, cornerRadius = 12.dp)
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(drv.name, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                                Text(
                                    "${drv.vehicleType.replace("_", " ")} · ${drv.vehicleModel ?: "Vehículo"} ${drv.licensePlate ?: ""}".trim(),
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 13.sp
                                )
                                drv.phone?.let {
                                    Text("+$it", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                                }
                            }
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                if (!drv.phone.isNullOrBlank()) {
                                    IconButton(onClick = {
                                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/${drv.phone}")))
                                    }) {
                                        Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "WhatsApp")
                                    }
                                }
                                IconButton(onClick = { deleteTarget = drv }) {
                                    Icon(Icons.Default.DeleteOutline, contentDescription = "Eliminar chofer", tint = MaterialTheme.colorScheme.error)
                                }
                            }
                        }
                    }
                }
                item { Spacer(Modifier.height(72.dp)) }
            }
        }

        FloatingActionButton(
            onClick = { showAdd = true },
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(18.dp),
            containerColor = MaterialTheme.colorScheme.primary,
            contentColor = MaterialTheme.colorScheme.onPrimary
        ) {
            Icon(Icons.Default.Add, contentDescription = "Nuevo chofer")
        }
    }

    deleteTarget?.let { d ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("Eliminar chofer") },
            text = { Text("¿Querés eliminar a ${d.name} de tu flota?") },
            confirmButton = {
                Button(
                    onClick = {
                        deleteTarget = null
                        onDeleteDriver(d.id)
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                ) { Text("Eliminar") }
            },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("Cancelar") } }
        )
    }

    if (showAdd) {
        var name by remember { mutableStateOf("") }
        var phone by remember { mutableStateOf("") }
        var model by remember { mutableStateOf("") }
        var plate by remember { mutableStateOf("") }
        var vehicleType by remember { mutableStateOf("auto") }

        AlertDialog(
            onDismissRequest = { showAdd = false },
            title = { Text("Nuevo chofer") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Nombre") }, singleLine = true)
                    OutlinedTextField(value = phone, onValueChange = { phone = it }, label = { Text("WhatsApp (ej. 54911...)") }, singleLine = true)
                    OutlinedTextField(value = model, onValueChange = { model = it }, label = { Text("Vehículo (ej. Toyota Corolla)") }, singleLine = true)
                    OutlinedTextField(value = plate, onValueChange = { plate = it }, label = { Text("Patente") }, singleLine = true)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("auto", "minivan", "combi_19").forEach { vt ->
                            FilterChip(
                                selected = vehicleType == vt,
                                onClick = { vehicleType = vt },
                                label = { Text(vt.replace("_", " ")) }
                            )
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        showAdd = false
                        onCreateDriver(name.trim(), phone.trim(), vehicleType, model.trim(), plate.trim())
                    },
                    enabled = name.isNotBlank()
                ) { Text("Guardar") }
            },
            dismissButton = { TextButton(onClick = { showAdd = false }) { Text("Cancelar") } }
        )
    }
}

@Composable
fun SettingsScreen(
    branding: TenantBranding,
    serverUrl: String,
    systemStatus: SystemStatusInfo?,
    health: HealthInfo?,
    settings: AdminSettingsInfo?,
    integrations: List<IntegrationItem>,
    darkMode: Boolean,
    bgNotifyEnabled: Boolean,
    biometricAppLock: Boolean,
    biometricConfirmActions: Boolean,
    appVersion: AppVersionInfo?,
    updatingApk: Boolean,
    onOpenServerSetup: () -> Unit,
    onOpenPricing: () -> Unit,
    onOpenWaQr: () -> Unit,
    onChangePassword: (current: String, next: String) -> Unit,
    onSaveBranding: (name: String, accentHex: String) -> Unit,
    onPickLogo: () -> Unit,
    onCreateBrandedShortcut: () -> Unit,
    onSaveIntegration: (provider: String, enabled: Boolean, config: Map<String, String>) -> Unit,
    onFetchGeminiModels: suspend (apiKey: String) -> List<GeminiModelOption>,
    onTestIntegration: (provider: String) -> Unit,
    onDeleteIntegration: (provider: String) -> Unit,
    onExportData: () -> Unit,
    onPurgeOlder: (days: Int) -> Unit,
    onPurgeAllActivity: (confirmName: String) -> Unit,
    onDeleteTenant: (confirmName: String) -> Unit,
    onToggleDarkMode: (Boolean) -> Unit,
    onToggleBgNotify: (Boolean) -> Unit,
    onToggleBiometricAppLock: (Boolean) -> Unit,
    onToggleBiometricConfirmActions: (Boolean) -> Unit,
    onToggleCentral: (Boolean) -> Unit,
    onTogglePreapproval: (Boolean) -> Unit,
    onInstallUpdate: () -> Unit,
    onLogout: () -> Unit
) {
    var section by remember { mutableStateOf("general") } // general | brand | integrations | privacy
    var editProvider by remember { mutableStateOf<IntegrationItem?>(null) }
    var showPurgeAllDialog by remember { mutableStateOf(false) }
    var showDeleteAccountDialog by remember { mutableStateOf(false) }
    var showChangePassDialog by remember { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize()) {
        // Barra segmentada simétrica 25% / 25% / 25% / 25%
        SegmentedBar(
            items = listOf(
                "general" to "General",
                "brand" to "Mi Marca",
                "integrations" to "Servicios",
                "privacy" to "Datos"
            ),
            selectedId = section,
            onSelect = { section = it },
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
        )

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            when (section) {
                "general" -> {
                    MoveFlowCard {
                        Text("Servidor e infraestructura 24/7", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text(
                            serverUrl.removePrefix("https://").removePrefix("http://"),
                            color = MaterialTheme.colorScheme.primary,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                        Text(
                            "WhatsApp: " + if (health?.waConnected == true) "Conectado (${health.waPhone ?: "OK"})" else "Desconectado",
                            color = if (health?.waConnected == true) MonitGreen else MonitAmber,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                        systemStatus?.let { st ->
                            Text(
                                "Disco libre: ${st.diskFreeGb} GB / ${st.diskTotalGb} GB · Base: ${st.dbSizeMb} MB",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )
                        }
                        OutlinedButton(
                            onClick = onOpenServerSetup,
                            modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            Icon(Icons.Default.Dns, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Configurar, migrar o crear VPS propio", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        }
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = onOpenWaQr,
                                modifier = Modifier.weight(1f).heightIn(min = 42.dp),
                                shape = RoundedCornerShape(10.dp),
                                contentPadding = PaddingValues(horizontal = 8.dp)
                            ) {
                                Icon(Icons.Default.QrCode2, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("WhatsApp QR", fontSize = 12.sp)
                            }
                            OutlinedButton(
                                onClick = onOpenPricing,
                                modifier = Modifier.weight(1f).heightIn(min = 42.dp),
                                shape = RoundedCornerShape(10.dp),
                                contentPadding = PaddingValues(horizontal = 8.dp)
                            ) {
                                Icon(Icons.Default.AttachMoney, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                                Text("Tarifario", fontSize = 12.sp)
                            }
                        }
                    }

                    MoveFlowCard {
                        Text("Operación", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        SettingSwitchRow("Central 24/7 activa", "Atiende consultas entrantes automáticamente", settings?.centralEnabled ?: true, onToggleCentral)
                        SettingSwitchRow("Doble Control (preaprobación)", "Pide tu OK antes de enviar presupuestos", settings?.requirePreapprovalAll ?: true, onTogglePreapproval)
                        SettingSwitchRow("Notificaciones 24/7 sin Google Play", "Alertas en vivo desde el servidor", bgNotifyEnabled, onToggleBgNotify)
                        SettingSwitchRow("Modo oscuro", "Tema nocturno nativo", darkMode, onToggleDarkMode)
                    }

                    MoveFlowCard {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Icon(Icons.Default.Fingerprint, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(20.dp))
                            Text("Seguridad (Huella o PIN)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        }
                        SettingSwitchRow(
                            "Bloquear app al abrir",
                            "Pide huella, rostro o PIN del teléfono para ingresar",
                            biometricAppLock,
                            onToggleBiometricAppLock
                        )
                        SettingSwitchRow(
                            "Confirmar acciones del Asistente",
                            "Pide huella o PIN antes de ejecutar cambios desde el chat agéntico",
                            biometricConfirmActions,
                            onToggleBiometricConfirmActions
                        )
                    }

                    MoveFlowCard {
                        Text("MoveFlow · App Nativa", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        Text(
                            "Versión instalada: v${BuildConfig.VERSION_NAME} (código ${BuildConfig.VERSION_CODE})",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 13.sp
                        )
                        val ver = appVersion
                        if (ver != null && ver.available && ver.versionCode > BuildConfig.VERSION_CODE) {
                            Button(
                                onClick = onInstallUpdate,
                                enabled = !updatingApk,
                                modifier = Modifier.fillMaxWidth().height(44.dp),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Text(if (updatingApk) "Descargando actualización…" else "Instalar v${ver.versionName}", fontWeight = FontWeight.Bold)
                            }
                        } else {
                            Text("Tenés la última versión instalada.", color = MonitGreen, fontSize = 12.sp)
                        }
                    }

                    OutlinedButton(
                        onClick = { showChangePassDialog = true },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 46.dp),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        Icon(Icons.Default.Lock, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Cambiar contraseña", fontWeight = FontWeight.SemiBold)
                    }

                    OutlinedButton(onClick = onLogout, modifier = Modifier.fillMaxWidth().heightIn(min = 46.dp), shape = RoundedCornerShape(12.dp)) {
                        Text("Cerrar sesión", color = MaterialTheme.colorScheme.error, fontWeight = FontWeight.Bold)
                    }
                }

                "brand" -> {
                    var nameDraft by remember(branding.name) { mutableStateOf(branding.name) }
                    var colorDraft by remember(branding.accentColor) { mutableStateOf(branding.accentColor) }

                    MoveFlowCard {
                        Text("Personalización de tu empresa", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                        Text(
                            "El nombre, logo y color que elijas reemplazan la apariencia diaria de MoveFlow para que la app sea 100% tuya.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp
                        )

                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            BrandLogoBox(companyName = nameDraft, logoUrl = branding.logoUrl, size = 56.dp, cornerRadius = 14.dp)
                            OutlinedButton(onClick = onPickLogo, shape = RoundedCornerShape(10.dp), modifier = Modifier.height(44.dp)) {
                                Icon(Icons.Default.Image, contentDescription = null, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("Subir logo")
                            }
                        }

                        OutlinedTextField(
                            value = nameDraft,
                            onValueChange = { nameDraft = it },
                            label = { Text("Nombre visible de tu empresa") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp)
                        )

                        Text("Color principal", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            BrandPresetColors.forEach { (hex, _) ->
                                val c = parseHexColor(hex)
                                val isSel = colorDraft.equals(hex, ignoreCase = true)
                                Box(
                                    modifier = Modifier
                                        .size(40.dp)
                                        .clip(CircleShape)
                                        .background(c)
                                        .then(if (isSel) Modifier.border(2.5.dp, MaterialTheme.colorScheme.onSurface, CircleShape) else Modifier)
                                        .clickable { colorDraft = hex },
                                    contentAlignment = Alignment.Center
                                ) {
                                    if (isSel) Icon(Icons.Default.Check, contentDescription = null, tint = Color.White, modifier = Modifier.size(18.dp))
                                }
                            }
                        }

                        Button(
                            onClick = { onSaveBranding(nameDraft.trim(), colorDraft) },
                            enabled = nameDraft.isNotBlank(),
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(12.dp)
                        ) { Text("Guardar apariencia", fontWeight = FontWeight.Bold) }

                        OutlinedButton(
                            onClick = onCreateBrandedShortcut,
                            modifier = Modifier.fillMaxWidth().height(46.dp),
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            Icon(Icons.Default.AppShortcut, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Acceso directo en inicio con mi logo", textAlign = TextAlign.Center)
                        }
                    }
                }

                "integrations" -> {
                    Text(
                        "Cargá tus propias credenciales de servicios consumibles (BYOK). Se guardan cifradas solo para tu empresa.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp
                    )
                    val providers = listOf(
                        "gemini" to ("IA Gemini (Audios y Chat)" to "Clave de Google AI Studio. Sin clave usa reglas locales gratis."),
                        "whatsapp" to ("WhatsApp (QR o Meta Cloud)" to "Conectá tu línea propia por QR o credenciales Meta Cloud API."),
                        "telegram" to ("Telegram Bot" to "Notificaciones y gestión por bot propio de Telegram."),
                        "flights" to ("Seguimiento de Vuelos" to "API opcional de vuelos para detectar demoras."),
                        "reviews" to ("Reseñas de Google" to "Link de Google Reviews enviado tras calificaciones 5★.")
                    )
                    providers.forEach { (key, info) ->
                        val item = integrations.firstOrNull { it.provider == key }
                            ?: IntegrationItem(key, false, false, emptyMap())
                        MoveFlowCard {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(info.first, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.weight(1f))
                                Text(
                                    if (item.configured) "Configurado" else "Sin configurar",
                                    color = if (item.configured) MonitGreen else MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                            Text(info.second, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Button(
                                    onClick = { editProvider = item },
                                    modifier = Modifier.heightIn(min = 40.dp),
                                    shape = RoundedCornerShape(10.dp),
                                    contentPadding = PaddingValues(horizontal = 14.dp)
                                ) { Text("Configurar", fontSize = 12.sp, fontWeight = FontWeight.Bold) }
                                if (key == "whatsapp") {
                                    OutlinedButton(
                                        onClick = onOpenWaQr,
                                        modifier = Modifier.heightIn(min = 40.dp),
                                        shape = RoundedCornerShape(10.dp),
                                        contentPadding = PaddingValues(horizontal = 12.dp)
                                    ) { Text("Ver QR", fontSize = 12.sp) }
                                }
                                if (item.configured) {
                                    OutlinedButton(
                                        onClick = { onTestIntegration(key) },
                                        modifier = Modifier.height(40.dp),
                                        shape = RoundedCornerShape(10.dp),
                                        contentPadding = PaddingValues(horizontal = 14.dp)
                                    ) { Text("Probar", fontSize = 12.sp) }
                                    TextButton(onClick = { onDeleteIntegration(key) }, modifier = Modifier.height(40.dp)) {
                                        Text("Quitar", color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                                    }
                                }
                            }
                        }
                    }
                }

                "privacy" -> {
                    MoveFlowCard {
                        Text("Control total de tus datos", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                        Text(
                            "Podés exportar toda la actividad de tu empresa o eliminar registros libremente en cualquier momento.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp
                        )
                        Button(onClick = onExportData, modifier = Modifier.fillMaxWidth().height(46.dp), shape = RoundedCornerShape(12.dp)) {
                            Icon(Icons.Default.Download, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Descargar respaldo (.zip)", textAlign = TextAlign.Center, fontWeight = FontWeight.Bold)
                        }
                        OutlinedButton(onClick = { onPurgeOlder(30) }, modifier = Modifier.fillMaxWidth().height(46.dp), shape = RoundedCornerShape(12.dp)) {
                            Text("Borrar historial mayor a 30 días", textAlign = TextAlign.Center)
                        }
                        OutlinedButton(onClick = { showPurgeAllDialog = true }, modifier = Modifier.fillMaxWidth().height(46.dp), shape = RoundedCornerShape(12.dp)) {
                            Text("Vaciar toda la actividad", color = MaterialTheme.colorScheme.error, textAlign = TextAlign.Center, fontWeight = FontWeight.SemiBold)
                        }
                        if (branding.id != 1) {
                            Button(
                                onClick = { showDeleteAccountDialog = true },
                                modifier = Modifier.fillMaxWidth().height(46.dp),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                            ) { Text("Eliminar cuenta de empresa", fontWeight = FontWeight.Bold) }
                        }
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
        }
    }

    editProvider?.let { item ->
        IntegrationEditorDialog(
            item = item,
            onFetchGeminiModels = onFetchGeminiModels,
            onDismiss = { editProvider = null },
            onSave = { enabled, cfg ->
                editProvider = null
                onSaveIntegration(item.provider, enabled, cfg)
            }
        )
    }

    if (showPurgeAllDialog) {
        ConfirmNameDangerDialog(
            title = "Vaciar toda la actividad",
            description = "Se eliminarán todos los clientes, conversaciones y traslados (se conservan tu marca, tarifas y choferes). Escribí \"${branding.name}\" para confirmar:",
            expectedName = branding.name,
            actionLabel = "Vaciar actividad",
            onDismiss = { showPurgeAllDialog = false },
            onConfirm = { typed ->
                showPurgeAllDialog = false
                onPurgeAllActivity(typed)
            }
        )
    }

    if (showDeleteAccountDialog) {
        ConfirmNameDangerDialog(
            title = "Eliminar empresa",
            description = "Se eliminará permanentemente tu cuenta y todos sus datos. Escribí \"${branding.name}\" para confirmar:",
            expectedName = branding.name,
            actionLabel = "Eliminar definitivamente",
            onDismiss = { showDeleteAccountDialog = false },
            onConfirm = { typed ->
                showDeleteAccountDialog = false
                onDeleteTenant(typed)
            }
        )
    }

    if (showChangePassDialog) {
        ChangePasswordDialog(
            onDismiss = { showChangePassDialog = false },
            onSubmit = { cur, nxt ->
                showChangePassDialog = false
                onChangePassword(cur, nxt)
            }
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun IntegrationEditorDialog(
    item: IntegrationItem,
    onFetchGeminiModels: suspend (String) -> List<GeminiModelOption>,
    onDismiss: () -> Unit,
    onSave: (Boolean, Map<String, String>) -> Unit
) {
    val scope = rememberCoroutineScope()
    var enabled by remember { mutableStateOf(item.enabled || true) }
    var f1 by remember {
        mutableStateOf(
            when (item.provider) {
                "gemini" -> item.config["api_key"] ?: ""
                "whatsapp" -> item.config["phone_number_id"] ?: ""
                "telegram" -> item.config["bot_token"] ?: ""
                "flights" -> item.config["api_key"] ?: ""
                "reviews" -> item.config["google_reviews_url"] ?: ""
                else -> ""
            }
        )
    }
    var f2 by remember {
        mutableStateOf(
            when (item.provider) {
                "gemini" -> item.config["model"]?.ifBlank { "gemini-3.5-flash-lite" } ?: "gemini-3.5-flash-lite"
                "whatsapp" -> item.config["access_token"] ?: ""
                "telegram" -> item.config["owner_chat_id"] ?: ""
                else -> ""
            }
        )
    }
    var geminiModels by remember { mutableStateOf<List<GeminiModelOption>>(emptyList()) }
    var loadingModels by remember { mutableStateOf(false) }
    var modelsError by remember { mutableStateOf<String?>(null) }
    var dropdownExpanded by remember { mutableStateOf(false) }

    LaunchedEffect(item.provider) {
        if (item.provider == "gemini" && (item.configured || f1.isNotBlank())) {
            loadingModels = true
            modelsError = null
            runCatching { onFetchGeminiModels(f1) }
                .onSuccess { list ->
                    geminiModels = list
                    if (list.isNotEmpty() && list.none { it.id == f2 }) {
                        f2 = list.first().id
                    }
                }
                .onFailure { modelsError = it.message }
            loadingModels = false
        }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Configurar ${item.provider.uppercase()}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                when (item.provider) {
                    "gemini" -> {
                        OutlinedTextField(
                            value = f1,
                            onValueChange = { f1 = it },
                            label = { Text("Gemini API Key") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedButton(
                            enabled = !loadingModels && (f1.isNotBlank() || item.configured),
                            onClick = {
                                scope.launch {
                                    loadingModels = true
                                    modelsError = null
                                    runCatching { onFetchGeminiModels(f1) }
                                        .onSuccess { list ->
                                            geminiModels = list
                                            if (list.isNotEmpty() && list.none { it.id == f2 }) {
                                                f2 = list.first().id
                                            }
                                        }
                                        .onFailure { modelsError = it.message ?: "Error al consultar modelos" }
                                    loadingModels = false
                                }
                            },
                            modifier = Modifier.fillMaxWidth().heightIn(min = 42.dp),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            if (loadingModels) {
                                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                                Spacer(Modifier.width(8.dp))
                                Text("Consultando modelos…", fontSize = 12.sp)
                            } else {
                                Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("Cargar modelos disponibles", fontSize = 12.sp)
                            }
                        }
                        if (!modelsError.isNullOrBlank()) {
                            Text(modelsError!!, color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                        }
                        ExposedDropdownMenuBox(
                            expanded = dropdownExpanded,
                            onExpandedChange = { dropdownExpanded = !dropdownExpanded }
                        ) {
                            val selectedLabel = geminiModels.firstOrNull { it.id == f2 }?.displayName ?: f2
                            OutlinedTextField(
                                value = selectedLabel,
                                onValueChange = {},
                                readOnly = true,
                                label = { Text("Modelo disponible") },
                                trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded = dropdownExpanded) },
                                modifier = Modifier
                                    .menuAnchor(MenuAnchorType.PrimaryNotEditable, true)
                                    .fillMaxWidth()
                            )
                            ExposedDropdownMenu(
                                expanded = dropdownExpanded,
                                onDismissRequest = { dropdownExpanded = false }
                            ) {
                                val options = geminiModels.ifEmpty {
                                    listOf(
                                        GeminiModelOption("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite"),
                                        GeminiModelOption("gemini-2.5-flash", "Gemini 2.5 Flash"),
                                        GeminiModelOption("gemini-2.5-pro", "Gemini 2.5 Pro")
                                    )
                                }
                                options.forEach { opt ->
                                    DropdownMenuItem(
                                        text = {
                                            Column {
                                                Text(opt.displayName, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                                Text(opt.id, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
                                            }
                                        },
                                        onClick = {
                                            f2 = opt.id
                                            dropdownExpanded = false
                                        }
                                    )
                                }
                            }
                        }
                    }
                    "whatsapp" -> {
                        OutlinedTextField(value = f1, onValueChange = { f1 = it }, label = { Text("Meta Phone Number ID (opcional)") }, singleLine = true)
                        OutlinedTextField(value = f2, onValueChange = { f2 = it }, label = { Text("Meta Access Token (opcional)") }, singleLine = true)
                    }
                    "telegram" -> {
                        OutlinedTextField(value = f1, onValueChange = { f1 = it }, label = { Text("Bot Token") }, singleLine = true)
                        OutlinedTextField(value = f2, onValueChange = { f2 = it }, label = { Text("Chat ID del dueño") }, singleLine = true)
                    }
                    "flights" -> {
                        OutlinedTextField(value = f1, onValueChange = { f1 = it }, label = { Text("Flight API Key") }, singleLine = true)
                    }
                    "reviews" -> {
                        OutlinedTextField(value = f1, onValueChange = { f1 = it }, label = { Text("URL de Google Reviews") }, singleLine = true)
                    }
                }
            }
        },
        confirmButton = {
            Button(onClick = {
                val cfg = when (item.provider) {
                    "gemini" -> mapOf("api_key" to f1.trim(), "model" to f2.trim().ifBlank { "gemini-3.5-flash-lite" })
                    "whatsapp" -> mapOf("mode" to if (f1.isNotBlank() && f2.isNotBlank()) "meta_cloud" else "qr", "phone_number_id" to f1.trim(), "access_token" to f2.trim())
                    "telegram" -> mapOf("bot_token" to f1.trim(), "owner_chat_id" to f2.trim())
                    "flights" -> mapOf("api_key" to f1.trim())
                    "reviews" -> mapOf("google_reviews_url" to f1.trim())
                    else -> emptyMap()
                }
                onSave(enabled, cfg)
            }) { Text("Guardar cifrado") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

@Composable
private fun ConfirmNameDangerDialog(
    title: String,
    description: String,
    expectedName: String,
    actionLabel: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit
) {
    var typed by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(description, fontSize = 13.sp)
                OutlinedTextField(value = typed, onValueChange = { typed = it }, label = { Text("Nombre de la empresa") }, singleLine = true)
            }
        },
        confirmButton = {
            Button(
                onClick = { onConfirm(typed.trim()) },
                enabled = typed.trim().equals(expectedName.trim(), ignoreCase = true),
                colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
            ) { Text(actionLabel) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

@Composable
private fun SettingSwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(modifier = Modifier.weight(1f).padding(end = 12.dp)) {
            Text(title, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
            Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        }
        Switch(checked = checked, onCheckedChange = onCheckedChange)
    }
}
