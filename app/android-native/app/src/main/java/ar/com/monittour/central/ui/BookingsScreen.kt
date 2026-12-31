package ar.com.monittour.central.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.BookingItem
import ar.com.monittour.central.DriverItem

private data class StageFilter(val id: String, val label: String, val matcher: (BookingItem) -> Boolean)

private val FILTERS = listOf(
    StageFilter("action", "Acción") {
        it.status in setOf("esperando_aprobacion", "pendiente_despacho", "chofer_notificado")
    },
    StageFilter("consultas", "Consultas") { it.status == "nueva" || it.status == "cotizada" },
    StageFilter("aprob", "1ª Aprob.") { it.status == "esperando_aprobacion" },
    StageFilter("presup", "Presup.") { it.status == "presupuesto_enviado" },
    StageFilter("despacho", "Despacho") { it.status in setOf("pendiente_despacho", "chofer_notificado") },
    StageFilter("confirmadas", "Confirmadas") { it.status in setOf("confirmada", "en_curso") },
    StageFilter("todas", "Todas") { true }
)

@Composable
fun BookingsScreen(
    bookings: List<BookingItem>,
    drivers: List<DriverItem>,
    onApprove: (bookingId: Int, price: Double?, note: String?) -> Unit,
    onReject: (bookingId: Int) -> Unit,
    onDispatch: (bookingId: Int, driverId: Int?) -> Unit,
    onDeleteBooking: (bookingId: Int) -> Unit,
    onOpenCustomerChat: (customerId: Int) -> Unit
) {
    var activeFilter by remember { mutableStateOf("action") }
    var approveTarget by remember { mutableStateOf<BookingItem?>(null) }
    var dispatchTarget by remember { mutableStateOf<BookingItem?>(null) }
    var deleteTarget by remember { mutableStateOf<BookingItem?>(null) }

    val selected = FILTERS.firstOrNull { it.id == activeFilter } ?: FILTERS.first()
    val filtered = remember(bookings, activeFilter) { bookings.filter(selected.matcher) }

    Column(modifier = Modifier.fillMaxSize()) {
        LazyRow(
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(FILTERS) { f ->
                val count = bookings.count(f.matcher)
                FilterChip(
                    selected = f.id == activeFilter,
                    onClick = { activeFilter = f.id },
                    label = { Text("${f.label} ($count)", fontWeight = FontWeight.SemiBold) }
                )
            }
        }

        if (filtered.isEmpty()) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(32.dp),
                contentAlignment = Alignment.Center
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(
                        Icons.Default.CheckCircle,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(44.dp)
                    )
                    Text("Todo al día", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                    Text(
                        "No hay traslados pendientes en esta etapa.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 14.sp
                    )
                }
            }
        } else {
            LazyColumn(
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 6.dp),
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
                item { Spacer(Modifier.height(16.dp)) }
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

    deleteTarget?.let { b ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("Eliminar traslado #${b.id}") },
            text = { Text("¿Querés borrar permanentemente esta reserva de ${b.customerName}?") },
            confirmButton = {
                Button(
                    onClick = {
                        deleteTarget = null
                        onDeleteBooking(b.id)
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                ) { Text("Eliminar") }
            },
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
    Card(
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        "#${booking.id} · ${booking.customerName}",
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp
                    )
                    Text(
                        statusLabel(booking.status),
                        color = statusColor(booking.status),
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 12.sp
                    )
                }
                Text(
                    booking.formattedPrice,
                    fontWeight = FontWeight.ExtraBold,
                    fontSize = 16.sp,
                    color = MaterialTheme.colorScheme.primary
                )
            }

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
                    "Motivo: ${booking.approvalReason}",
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

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                if (booking.status == "esperando_aprobacion" || booking.status == "nueva" || booking.status == "cotizada") {
                    Button(
                        onClick = onApproveClick,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(10.dp),
                        contentPadding = PaddingValues(vertical = 8.dp)
                    ) {
                        Text("Aprobar", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                    OutlinedButton(
                        onClick = onRejectClick,
                        shape = RoundedCornerShape(10.dp),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                    ) {
                        Text("Rechazar", fontSize = 13.sp)
                    }
                }

                if (booking.status in setOf("pendiente_despacho", "presupuesto_enviado", "chofer_notificado", "confirmada")) {
                    Button(
                        onClick = onDispatchClick,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(10.dp),
                        contentPadding = PaddingValues(vertical = 8.dp)
                    ) {
                        Icon(Icons.Default.DirectionsCar, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        Text("Despachar", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                    }
                }

                IconButton(onClick = onChatClick) {
                    Icon(Icons.AutoMirrored.Filled.Chat, contentDescription = "Abrir chat")
                }

                booking.waMeUrl?.let { url ->
                    IconButton(onClick = {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    }) {
                        Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "WhatsApp")
                    }
                }

                IconButton(onClick = onDeleteClick) {
                    Icon(Icons.Default.DeleteOutline, contentDescription = "Eliminar traslado", tint = MaterialTheme.colorScheme.error)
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
                    label = { Text("Tarifa final (ARS)") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = noteText,
                    onValueChange = { noteText = it },
                    label = { Text("Nota opcional para el pasajero") },
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(onClick = {
                onConfirm(priceText.toDoubleOrNull(), noteText.ifBlank { null })
            }) {
                Text("Enviar presupuesto")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        }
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
        title = { Text("Despachar chofer · #${booking.id}") },
        text = {
            if (drivers.isEmpty()) {
                Text("No hay choferes activos cargados.")
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    drivers.forEach { d ->
                        val isRec = d.id == booking.recommendedDriverId
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            RadioButton(
                                selected = selectedId == d.id,
                                onClick = { selectedId = d.id }
                            )
                            Column {
                                Text(
                                    d.name + if (isRec) " ★" else "",
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 14.sp
                                )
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
            Button(
                onClick = { onConfirm(selectedId) },
                enabled = selectedId != null
            ) {
                Text("Asignar y notificar")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancelar") }
        }
    )
}

private fun statusLabel(status: String): String = when (status) {
    "nueva" -> "Consulta nueva"
    "cotizada" -> "Cotizada"
    "esperando_aprobacion" -> "Esperando 1ª aprobación"
    "presupuesto_enviado" -> "Presupuesto enviado"
    "pendiente_despacho" -> "Pendiente de despacho"
    "chofer_notificado" -> "Chofer notificado"
    "confirmada" -> "Confirmada"
    "en_curso" -> "En curso"
    "finalizada" -> "Finalizada"
    "cancelada" -> "Cancelada"
    else -> status
}

private fun statusColor(status: String) = when (status) {
    "esperando_aprobacion", "pendiente_despacho" -> MonitAmber
    "confirmada", "en_curso", "finalizada" -> MonitGreen
    "cancelada" -> MonitRed
    else -> MonitBlue
}
