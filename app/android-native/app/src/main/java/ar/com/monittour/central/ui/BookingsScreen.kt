package ar.com.monittour.central.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.BookingItem
import ar.com.monittour.central.DriverItem

private fun bookingStageIndex(status: String): Int = when (status) {
    "nueva", "nueva_consulta", "cotizada", "esperando_aprobacion" -> 0 // Nuevos
    "presupuesto_enviado", "pendiente_despacho", "chofer_notificado" -> 1 // En gestión
    else -> 2 // Confirmados / en curso / finalizada
}

@Composable
fun BookingsScreen(
    bookings: List<BookingItem>,
    drivers: List<DriverItem>,
    onApprove: (bookingId: Int, price: Double?, note: String?) -> Unit,
    onReject: (bookingId: Int) -> Unit,
    onDispatch: (bookingId: Int, driverId: Int?) -> Unit,
    onDeleteBooking: (bookingId: Int) -> Unit,
    onDeleteCustomer: (customerId: Int) -> Unit,
    onOpenCustomerChat: (customerId: Int) -> Unit
) {
    var activeTab by remember { mutableStateOf("nuevos") } // nuevos | gestion | confirmados
    var approveTarget by remember { mutableStateOf<BookingItem?>(null) }
    var dispatchTarget by remember { mutableStateOf<BookingItem?>(null) }
    var deleteTarget by remember { mutableStateOf<BookingItem?>(null) }

    val activeBookings = remember(bookings) { bookings.filter { it.status != "cancelada" } }
    val cNuevos = remember(activeBookings) { activeBookings.count { bookingStageIndex(it.status) == 0 } }
    val cGestion = remember(activeBookings) { activeBookings.count { bookingStageIndex(it.status) == 1 } }
    val cConf = remember(activeBookings) { activeBookings.count { bookingStageIndex(it.status) == 2 } }

    val filtered = remember(activeBookings, activeTab) {
        val targetIdx = when (activeTab) {
            "nuevos" -> 0
            "gestion" -> 1
            else -> 2
        }
        activeBookings.filter { bookingStageIndex(it.status) == targetIdx }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // Barra segmentada simétrica 33% / 33% / 33%
        SegmentedBar(
            items = listOf(
                "nuevos" to "Nuevos ($cNuevos)",
                "gestion" to "En gestión ($cGestion)",
                "confirmados" to "Confirmados ($cConf)"
            ),
            selectedId = activeTab,
            onSelect = { activeTab = it },
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
        )

        if (filtered.isEmpty()) {
            val (title, sub) = when (activeTab) {
                "nuevos" -> "Sin pedidos nuevos" to "Cuando entre una consulta por WhatsApp o Web aparecerá aquí para revisar."
                "gestion" -> "Nada en gestión" to "Aquí verás los presupuestos enviados y los traslados esperando chofer."
                else -> "Sin viajes confirmados" to "Los traslados confirmados y en curso aparecerán en esta lista."
            }
            EmptyStateView(
                icon = Icons.Default.CheckCircle,
                title = title,
                subtitle = sub
            )
        } else {
            LazyColumn(
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                items(filtered, key = { it.id }) { booking ->
                    BookingCard(
                        booking = booking,
                        onApproveClick = { approveTarget = booking },
                        onRejectClick = { onReject(booking.id) },
                        onDispatchClick = { dispatchTarget = booking },
                        onDeleteClick = { deleteTarget = booking },
                        onChatClick = { onOpenCustomerChat(booking.customerId) }
                    )
                }
            }
        }
    }

    approveTarget?.let { b ->
        ApproveBookingDialog(
            booking = b,
            onDismiss = { approveTarget = null },
            onConfirm = { price, note ->
                approveTarget = null
                onApprove(b.id, price, note)
            }
        )
    }

    dispatchTarget?.let { b ->
        DispatchDriverDialog(
            booking = b,
            drivers = drivers.filter { it.active },
            onDismiss = { dispatchTarget = null },
            onConfirm = { drvId ->
                dispatchTarget = null
                onDispatch(b.id, drvId)
            }
        )
    }

    // Borrado rápido desde el primer nivel: elegir viaje o conversación completa del cliente
    deleteTarget?.let { b ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("Eliminar · ${b.customerName}") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "Elegí si querés borrar solo el traslado #${b.id} o eliminar al cliente junto con toda su conversación.",
                        fontSize = 13.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    OutlinedButton(
                        onClick = {
                            deleteTarget = null
                            onDeleteBooking(b.id)
                        },
                        modifier = Modifier.fillMaxWidth().height(44.dp),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Text("Borrar solo el traslado #${b.id}")
                    }
                    Button(
                        onClick = {
                            deleteTarget = null
                            onDeleteCustomer(b.customerId)
                        },
                        modifier = Modifier.fillMaxWidth().height(44.dp),
                        shape = RoundedCornerShape(10.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                    ) {
                        Text("Borrar cliente y conversación", fontWeight = FontWeight.Bold)
                    }
                }
            },
            confirmButton = {},
            dismissButton = {
                TextButton(onClick = { deleteTarget = null }) { Text("Cancelar") }
            }
        )
    }
}

@Composable
private fun BookingCard(
    booking: BookingItem,
    onApproveClick: () -> Unit,
    onRejectClick: () -> Unit,
    onDispatchClick: () -> Unit,
    onDeleteClick: () -> Unit,
    onChatClick: () -> Unit
) {
    val context = LocalContext.current
    val stage = bookingStageIndex(booking.status)

    MoveFlowCard {
        // Cabecera simétrica: avatar + cliente/estado + precio + papelera rápida
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            BrandLogoBox(companyName = booking.customerName, logoUrl = null, size = 38.dp, cornerRadius = 11.dp)
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    booking.customerName,
                    fontWeight = FontWeight.Bold,
                    fontSize = 15.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    "#${booking.id} · ${statusLabel(booking.status)}",
                    color = statusColor(booking.status),
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 12.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Text(
                booking.formattedPrice,
                fontWeight = FontWeight.ExtraBold,
                fontSize = 15.sp,
                color = MaterialTheme.colorScheme.primary
            )
            IconButton(onClick = onDeleteClick, modifier = Modifier.size(36.dp)) {
                Icon(
                    Icons.Default.DeleteOutline,
                    contentDescription = "Eliminar",
                    tint = MaterialTheme.colorScheme.error,
                    modifier = Modifier.size(20.dp)
                )
            }
        }

        // Indicador visual simétrico de 3 etapas
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            repeat(3) { idx ->
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(4.dp)
                        .clip(RoundedCornerShape(2.dp))
                        .background(
                            if (idx <= stage) MaterialTheme.colorScheme.primary
                            else MaterialTheme.colorScheme.outline.copy(alpha = 0.4f)
                        )
                )
            }
        }

        // Recorrido y metadatos
        Text(
            "${booking.pickupAddress ?: "Origen a definir"} → ${booking.destination ?: "Destino a definir"}",
            fontWeight = FontWeight.Medium,
            fontSize = 14.sp
        )

        val meta = listOfNotNull(
            booking.pickupDatetime,
            "${booking.passengers} pax",
            booking.vehicleType?.replace("_", " ")
        ).joinToString(" · ")
        if (meta.isNotBlank()) {
            Text(meta, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        }

        if (!booking.approvalReason.isNullOrBlank()) {
            Text(
                "Nota: ${booking.approvalReason}",
                color = MonitAmber,
                fontSize = 12.sp,
                fontWeight = FontWeight.Medium
            )
        }

        if (!booking.driverName.isNullOrBlank()) {
            Text(
                "Chofer: ${booking.driverName}" +
                    (booking.driverLicensePlate?.let { " ($it)" } ?: "") +
                    (booking.driverProgress?.let { " · $it" } ?: ""),
                color = MonitBlue,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold
            )
        }

        // Fila inferior de acciones con altura uniforme (42dp)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (stage == 0) {
                Button(
                    onClick = onApproveClick,
                    modifier = Modifier.weight(1f).height(42.dp),
                    shape = RoundedCornerShape(10.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp)
                ) {
                    Text("Aprobar", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                }
                OutlinedButton(
                    onClick = onRejectClick,
                    modifier = Modifier.height(42.dp),
                    shape = RoundedCornerShape(10.dp),
                    contentPadding = PaddingValues(horizontal = 14.dp)
                ) {
                    Text("Rechazar", fontSize = 13.sp)
                }
            } else {
                Button(
                    onClick = onDispatchClick,
                    modifier = Modifier.weight(1f).height(42.dp),
                    shape = RoundedCornerShape(10.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp)
                ) {
                    Icon(Icons.Default.DirectionsCar, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (booking.driverName == null) "Asignar chofer" else "Cambiar chofer", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                }
            }

            FilledTonalIconButton(onClick = onChatClick, modifier = Modifier.size(42.dp)) {
                Icon(Icons.AutoMirrored.Filled.Chat, contentDescription = "Abrir chat", modifier = Modifier.size(18.dp))
            }

            booking.waMeUrl?.let { url ->
                FilledTonalIconButton(
                    onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) },
                    modifier = Modifier.size(42.dp)
                ) {
                    Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "WhatsApp", modifier = Modifier.size(18.dp))
                }
            }
        }
    }
}

@Composable
private fun ApproveBookingDialog(
    booking: BookingItem,
    onDismiss: () -> Unit,
    onConfirm: (Double?, String?) -> Unit
) {
    var priceText by remember { mutableStateOf(booking.estimatedPrice?.toLong()?.toString() ?: "") }
    var noteText by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Aprobar traslado #${booking.id}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("${booking.customerName} · ${booking.destination ?: "Destino"}", fontSize = 13.sp)
                OutlinedTextField(
                    value = priceText,
                    onValueChange = { priceText = it.filter { c -> c.isDigit() || c == '.' } },
                    label = { Text("Tarifa final") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = noteText,
                    onValueChange = { noteText = it },
                    label = { Text("Nota opcional para el cliente") },
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(onClick = { onConfirm(priceText.toDoubleOrNull(), noteText.ifBlank { null }) }) {
                Text("Enviar presupuesto")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

@Composable
private fun DispatchDriverDialog(
    booking: BookingItem,
    drivers: List<DriverItem>,
    onDismiss: () -> Unit,
    onConfirm: (Int?) -> Unit
) {
    var selectedId by remember {
        mutableStateOf(booking.driverId ?: booking.recommendedDriverId ?: drivers.firstOrNull()?.id)
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Asignar chofer · #${booking.id}") },
        text = {
            if (drivers.isEmpty()) {
                Text("No hay choferes activos cargados.")
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    drivers.forEach { d ->
                        val isRec = d.id == booking.recommendedDriverId
                        Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            RadioButton(selected = selectedId == d.id, onClick = { selectedId = d.id })
                            Column {
                                Text(d.name + if (isRec) " ★" else "", fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                                Text(
                                    "${d.vehicleType} · ${d.vehicleModel ?: ""} ${d.licensePlate ?: ""}".trim(),
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 12.sp
                                )
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(onClick = { onConfirm(selectedId) }, enabled = selectedId != null) {
                Text("Asignar y notificar")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } }
    )
}

private fun statusLabel(status: String): String = when (status) {
    "nueva", "nueva_consulta" -> "Nuevo pedido"
    "cotizada" -> "Cotizado"
    "esperando_aprobacion" -> "Por aprobar"
    "presupuesto_enviado" -> "Presupuesto enviado"
    "pendiente_despacho" -> "Por asignar chofer"
    "chofer_notificado" -> "Esperando chofer"
    "confirmada" -> "Confirmado"
    "en_curso" -> "En curso"
    "finalizada" -> "Finalizado"
    "cancelada" -> "Cancelado"
    else -> status
}

private fun statusColor(status: String) = when (bookingStageIndex(status)) {
    0 -> MonitAmber
    1 -> MonitBlue
    else -> MonitGreen
}
