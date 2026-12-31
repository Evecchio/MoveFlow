package ar.com.monittour.central.ui

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.QrCode2
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.PricingRuleItem
import ar.com.monittour.central.WaStatusInfo

@Composable
fun WhatsappQrDialog(
    waStatus: WaStatusInfo?,
    loading: Boolean,
    onRefresh: () -> Unit,
    onLogoutWa: () -> Unit,
    onDismiss: () -> Unit
) {
    val qrBitmap = remember(waStatus?.qrDataUrl) {
        val raw = waStatus?.qrDataUrl ?: return@remember null
        val b64 = raw.substringAfter("base64,", raw)
        runCatching {
            val bytes = Base64.decode(b64, Base64.DEFAULT)
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
        }.getOrNull()
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Default.QrCode2, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                Text("WhatsApp QR")
            }
        },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (loading) {
                    CircularProgressIndicator()
                } else if (waStatus?.connected == true) {
                    Text(
                        "Conectado como +${waStatus.phone ?: "OK"}",
                        color = MonitGreen,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        textAlign = TextAlign.Center
                    )
                    Text(
                        "Tu línea de WhatsApp está activa y respondiendo 24/7.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 13.sp,
                        textAlign = TextAlign.Center
                    )
                    OutlinedButton(
                        onClick = onLogoutWa,
                        modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Text("Desvincular línea actual", color = MaterialTheme.colorScheme.error)
                    }
                } else if (qrBitmap != null) {
                    Text(
                        "En WhatsApp → Dispositivos vinculados → Vincular dispositivo y escaneá este QR:",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                        textAlign = TextAlign.Center
                    )
                    Box(
                        modifier = Modifier
                            .size(220.dp)
                            .background(Color.White, RoundedCornerShape(12.dp))
                            .padding(10.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Image(
                            bitmap = qrBitmap.asImageBitmap(),
                            contentDescription = "QR de WhatsApp",
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                } else {
                    Text(
                        "Esperando código QR del servidor… Tocá Actualizar en unos segundos.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 13.sp,
                        textAlign = TextAlign.Center
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onRefresh) {
                Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Actualizar")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cerrar") }
        }
    )
}

@Composable
fun ChangePasswordDialog(
    onDismiss: () -> Unit,
    onSubmit: (current: String, next: String) -> Unit
) {
    var current by remember { mutableStateOf("") }
    var next by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Cambiar contraseña") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = current,
                    onValueChange = { current = it },
                    label = { Text("Contraseña actual") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = next,
                    onValueChange = { next = it },
                    label = { Text("Nueva contraseña (mín. 6)") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = confirm,
                    onValueChange = { confirm = it },
                    label = { Text("Repetir nueva contraseña") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth()
                )
                if (confirm.isNotEmpty() && confirm != next) {
                    Text("Las contraseñas no coinciden.", color = MaterialTheme.colorScheme.error, fontSize = 12.sp)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSubmit(current, next) },
                enabled = current.isNotBlank() && next.length >= 6 && next == confirm
            ) { Text("Guardar") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

@Composable
fun PricingManagerScreen(
    rules: List<PricingRuleItem>,
    currency: String,
    onBack: () -> Unit,
    onSaveRule: (id: Int?, zone: String, vehicle: String, base: Double, perKm: Double, currency: String) -> Unit,
    onDeleteRule: (id: Int) -> Unit
) {
    var editTarget by remember { mutableStateOf<PricingRuleItem?>(null) }
    var showCreate by remember { mutableStateOf(false) }

    Scaffold(
        topBar = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surface)
                    .statusBarsPadding()
                    .padding(horizontal = 8.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver")
                }
                Column {
                    Text("Tarifario de tu empresa", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                    Text("Editá precios base y extras por km en vivo", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
            }
        },
        floatingActionButton = {
            FloatingActionButton(
                onClick = { showCreate = true },
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary
            ) {
                Icon(Icons.Default.Add, contentDescription = "Nueva tarifa")
            }
        }
    ) { padding ->
        if (rules.isEmpty()) {
            Box(modifier = Modifier.padding(padding).fillMaxSize()) {
                EmptyStateView(
                    icon = Icons.Default.Add,
                    title = "Sin tarifas cargadas",
                    subtitle = "Agregá zonas y precios para cotizar automáticamente.",
                    actionLabel = "Agregar tarifa",
                    onAction = { showCreate = true }
                )
            }
        } else {
            LazyColumn(
                modifier = Modifier.padding(padding).fillMaxSize(),
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 84.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(rules, key = { it.id }) { rule ->
                    MoveFlowCard {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(modifier = Modifier.weight(1f).padding(end = 8.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(rule.zoneOrService, fontWeight = FontWeight.Bold, fontSize = 14.sp, lineHeight = 18.sp)
                                Text(
                                    "${rule.vehicleType.replace("_", " ")} · Base: ${rule.currency} ${rule.basePrice.toLong()}" +
                                        if (rule.perKmExtra > 0) " · +${rule.perKmExtra.toLong()}/km" else "",
                                    color = MaterialTheme.colorScheme.primary,
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 12.sp
                                )
                            }
                            Row {
                                IconButton(onClick = { editTarget = rule }, modifier = Modifier.size(38.dp)) {
                                    Icon(Icons.Default.Edit, contentDescription = "Editar", modifier = Modifier.size(18.dp))
                                }
                                IconButton(onClick = { onDeleteRule(rule.id) }, modifier = Modifier.size(38.dp)) {
                                    Icon(Icons.Default.DeleteOutline, contentDescription = "Eliminar", tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(18.dp))
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreate || editTarget != null) {
        val cur = editTarget
        var zone by remember(cur) { mutableStateOf(cur?.zoneOrService ?: "") }
        var vehicle by remember(cur) { mutableStateOf(cur?.vehicleType ?: "auto") }
        var base by remember(cur) { mutableStateOf(cur?.basePrice?.toLong()?.toString() ?: "") }
        var perKm by remember(cur) { mutableStateOf(cur?.perKmExtra?.toLong()?.toString() ?: "0") }

        AlertDialog(
            onDismissRequest = { showCreate = false; editTarget = null },
            title = { Text(if (cur == null) "Nueva tarifa" else "Editar tarifa") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = zone, onValueChange = { zone = it }, label = { Text("Zona o servicio") }, singleLine = true)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("auto", "minivan", "combi_19").forEach { vt ->
                            FilterChip(
                                selected = vehicle == vt,
                                onClick = { vehicle = vt },
                                label = { Text(vt.replace("_", " "), fontSize = 12.sp) }
                            )
                        }
                    }
                    OutlinedTextField(
                        value = base,
                        onValueChange = { base = it.filter { c -> c.isDigit() || c == '.' } },
                        label = { Text("Precio base ($currency)") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        singleLine = true
                    )
                    OutlinedTextField(
                        value = perKm,
                        onValueChange = { perKm = it.filter { c -> c.isDigit() || c == '.' } },
                        label = { Text("Extra por km ($currency)") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        singleLine = true
                    )
                }
            },
            confirmButton = {
                Button(
                    enabled = zone.isNotBlank() && (base.toDoubleOrNull() ?: -1.0) >= 0.0,
                    onClick = {
                        val id = cur?.id
                        showCreate = false
                        editTarget = null
                        onSaveRule(id, zone.trim(), vehicle, base.toDoubleOrNull() ?: 0.0, perKm.toDoubleOrNull() ?: 0.0, cur?.currency ?: currency)
                    }
                ) { Text("Guardar") }
            },
            dismissButton = { TextButton(onClick = { showCreate = false; editTarget = null }) { Text("Cancelar") } }
        )
    }
}
