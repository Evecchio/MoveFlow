package ar.com.monittour.central.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.AdminSettingsInfo
import ar.com.monittour.central.AppVersionInfo
import ar.com.monittour.central.BuildConfig
import ar.com.monittour.central.DriverItem
import ar.com.monittour.central.HealthInfo

@Composable
fun DriversScreen(
    drivers: List<DriverItem>,
    onCreateDriver: (name: String, phone: String, vehicleType: String, model: String, plate: String) -> Unit
) {
    val context = LocalContext.current
    var showAdd by remember { mutableStateOf(false) }

    Box(modifier = Modifier.fillMaxSize()) {
        if (drivers.isEmpty()) {
            Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("No hay choferes cargados.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        } else {
            LazyColumn(
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(drivers, key = { it.id }) { drv ->
                    Card(
                        shape = RoundedCornerShape(14.dp),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(14.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text(drv.name, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                                Text(
                                    "${drv.vehicleType} · ${drv.vehicleModel ?: "Vehículo"} ${drv.licensePlate ?: ""}".trim(),
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 13.sp
                                )
                                drv.phone?.let {
                                    Text("+$it", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                                }
                            }
                            if (!drv.phone.isNullOrBlank()) {
                                IconButton(onClick = {
                                    val url = "https://wa.me/${drv.phone}"
                                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                                }) {
                                    Icon(Icons.Default.OpenInNew, contentDescription = "WhatsApp")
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
                ) {
                    Text("Guardar")
                }
            },
            dismissButton = {
                TextButton(onClick = { showAdd = false }) { Text("Cancelar") }
            }
        )
    }
}

@Composable
fun SettingsScreen(
    health: HealthInfo?,
    settings: AdminSettingsInfo?,
    darkMode: Boolean,
    bgNotifyEnabled: Boolean,
    appVersion: AppVersionInfo?,
    updatingApk: Boolean,
    onToggleDarkMode: (Boolean) -> Unit,
    onToggleBgNotify: (Boolean) -> Unit,
    onToggleCentral: (Boolean) -> Unit,
    onTogglePreapproval: (Boolean) -> Unit,
    onInstallUpdate: () -> Unit,
    onLogout: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Estado del servidor 24/7", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Text(
                    "WhatsApp: " + if (health?.waConnected == true) "Conectado (${health.waPhone ?: "OK"})" else "Desconectado",
                    color = if (health?.waConnected == true) MonitGreen else MonitAmber,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    "Telegram: " + if (health?.telegramConfigured == true) "@${health.telegramBot ?: "activo"}" else "Sin configurar",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 13.sp
                )
                Text(
                    "Servidor: ${BuildConfig.API_BASE_URL}",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp
                )
            }
        }

        Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Operación", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                SettingSwitchRow(
                    title = "Central 24/7 activa",
                    subtitle = "Atiende consultas entrantes automáticamente",
                    checked = settings?.centralEnabled ?: true,
                    onCheckedChange = onToggleCentral
                )
                SettingSwitchRow(
                    title = "Doble Control (preaprobación)",
                    subtitle = "Pide tu OK antes de enviar presupuestos",
                    checked = settings?.requirePreapprovalAll ?: true,
                    onCheckedChange = onTogglePreapproval
                )
                SettingSwitchRow(
                    title = "Notificaciones 24/7 sin Google Play",
                    subtitle = "Mantiene conexión en vivo con alertas en barra",
                    checked = bgNotifyEnabled,
                    onCheckedChange = onToggleBgNotify
                )
                SettingSwitchRow(
                    title = "Modo oscuro",
                    subtitle = "Tema nocturno nativo",
                    checked = darkMode,
                    onCheckedChange = onToggleDarkMode
                )
            }
        }

        Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("App Android nativa", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                Text(
                    "Versión instalada: v${BuildConfig.VERSION_NAME} (código ${BuildConfig.VERSION_CODE})",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 13.sp
                )
                val hasUpdate = appVersion != null && appVersion.available && appVersion.versionCode > BuildConfig.VERSION_CODE
                if (hasUpdate && appVersion != null) {
                    Button(
                        onClick = onInstallUpdate,
                        enabled = !updatingApk,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Text(if (updatingApk) "Descargando actualización…" else "Instalar v${appVersion.versionName}")
                    }
                } else {
                    Text("Tenés la última versión instalada.", color = MonitGreen, fontSize = 12.sp)
                }
            }
        }

        OutlinedButton(
            onClick = onLogout,
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(12.dp)
        ) {
            Text("Cerrar sesión", color = MaterialTheme.colorScheme.error, fontWeight = FontWeight.Bold)
        }
    }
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
