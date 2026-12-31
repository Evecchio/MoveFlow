package ar.com.monittour.central.ui

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.*

private val PRESET_TAGS = listOf("VIP", "Corporativo", "Hotel", "Recurrente", "Aeropuerto")

@Composable
fun CrmScreen(
    customers: List<CustomerItem>,
    selectedChatCustomer: CustomerItem?,
    activeMessages: List<ChatMessageItem>,
    crmCustomers: List<CrmCustomerItem>,
    crmOverview: CrmOverviewInfo?,
    selectedProfile: CrmCustomerDetail?,
    onSelectChatCustomer: (CustomerItem) -> Unit,
    onBackFromChat: () -> Unit,
    onSendReply: (customerId: Int, text: String) -> Unit,
    onToggleAi: (customerId: Int) -> Unit,
    onDeleteCustomer: (customerId: Int) -> Unit,
    onOpenProfile: (customerId: Int) -> Unit,
    onCloseProfile: () -> Unit,
    onSaveProfile: (
        customerId: Int,
        name: String,
        phone: String,
        email: String,
        company: String,
        tags: List<String>,
        notes: String
    ) -> Unit,
    onOpenChatById: (customerId: Int) -> Unit
) {
    var subTab by remember { mutableStateOf("chats") } // chats | clients | overview

    // Si hay un chat abierto, mostrar pantalla completa de chat
    if (selectedChatCustomer != null) {
        InboxScreen(
            customers = customers,
            selectedCustomer = selectedChatCustomer,
            messages = activeMessages,
            onSelectCustomer = onSelectChatCustomer,
            onBackToList = onBackFromChat,
            onSendReply = onSendReply,
            onToggleAi = onToggleAi,
            onDeleteCustomer = onDeleteCustomer
        )
        return
    }

    // Si hay una ficha de cliente abierta, mostrar Ficha de Cliente
    if (selectedProfile != null) {
        CustomerProfileScreen(
            detail = selectedProfile,
            onBack = onCloseProfile,
            onSave = { name, phone, email, company, tags, notes ->
                onSaveProfile(selectedProfile.customer.id, name, phone, email, company, tags, notes)
            },
            onOpenChat = {
                onCloseProfile()
                onOpenChatById(selectedProfile.customer.id)
            },
            onDelete = {
                val id = selectedProfile.customer.id
                onCloseProfile()
                onDeleteCustomer(id)
            }
        )
        return
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // Barra segmentada simétrica 33% / 33% / 33%
        SegmentedBar(
            items = listOf(
                "chats" to "Chats (${customers.size})",
                "clients" to "Clientes (${crmCustomers.size})",
                "overview" to "Resumen"
            ),
            selectedId = subTab,
            onSelect = { subTab = it },
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
        )

        when (subTab) {
            "chats" -> InboxScreen(
                customers = customers,
                selectedCustomer = null,
                messages = emptyList(),
                onSelectCustomer = onSelectChatCustomer,
                onBackToList = onBackFromChat,
                onSendReply = onSendReply,
                onToggleAi = onToggleAi,
                onDeleteCustomer = onDeleteCustomer
            )

            "clients" -> CrmDirectoryView(
                crmCustomers = crmCustomers,
                onOpenProfile = onOpenProfile,
                onDeleteCustomer = onDeleteCustomer
            )

            "overview" -> CrmOverviewView(
                overview = crmOverview,
                onOpenChat = onOpenChatById,
                onOpenProfile = onOpenProfile
            )
        }
    }
}

@Composable
private fun CrmDirectoryView(
    crmCustomers: List<CrmCustomerItem>,
    onOpenProfile: (Int) -> Unit,
    onDeleteCustomer: (Int) -> Unit
) {
    var query by remember { mutableStateOf("") }
    var activeTag by remember { mutableStateOf("") }
    var deleteTarget by remember { mutableStateOf<CrmCustomerItem?>(null) }

    val filtered = remember(crmCustomers, query, activeTag) {
        val q = query.trim().lowercase()
        crmCustomers.filter { c ->
            val matchQ = q.isEmpty() ||
                c.name.lowercase().contains(q) ||
                (c.phone ?: "").contains(q) ||
                c.company.lowercase().contains(q) ||
                c.email.lowercase().contains(q) ||
                c.tags.any { it.lowercase().contains(q) }
            val matchTag = activeTag.isEmpty() || c.tags.any { it.equals(activeTag, ignoreCase = true) }
            matchQ && matchTag
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("Buscar por nombre, teléfono o empresa…") },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { query = "" }) {
                        Icon(Icons.Default.Close, contentDescription = "Limpiar")
                    }
                }
            },
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp)
        )

        LazyRow(
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            item {
                FilterChip(
                    selected = activeTag.isEmpty(),
                    onClick = { activeTag = "" },
                    label = { Text("Todos", fontSize = 12.sp) }
                )
            }
            items(PRESET_TAGS) { tag ->
                FilterChip(
                    selected = activeTag == tag,
                    onClick = { activeTag = if (activeTag == tag) "" else tag },
                    label = { Text(tag, fontSize = 12.sp) }
                )
            }
        }

        if (filtered.isEmpty()) {
            EmptyStateView(
                icon = Icons.Default.People,
                title = "Sin clientes",
                subtitle = if (query.isNotBlank() || activeTag.isNotBlank()) "No hay coincidencias para ese filtro." else "Los clientes aparecerán automáticamente al consultar o reservar."
            )
        } else {
            LazyColumn(
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                items(filtered, key = { it.id }) { cust ->
                    MoveFlowCard(modifier = Modifier.clickable { onOpenProfile(cust.id) }) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            BrandLogoBox(companyName = cust.name, logoUrl = null, size = 42.dp, cornerRadius = 12.dp)
                            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(cust.name, fontWeight = FontWeight.Bold, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                val sub = listOfNotNull(
                                    cust.company.ifBlank { null },
                                    cust.phone?.let { "+$it" }
                                ).joinToString(" · ")
                                if (sub.isNotBlank()) {
                                    Text(sub, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                }
                                Text(
                                    "${cust.tripsCount} viajes · ${cust.formattedSpent}" + (cust.avgRating?.let { " · ★$it" } ?: ""),
                                    color = MaterialTheme.colorScheme.primary,
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 12.sp
                                )
                            }
                            IconButton(onClick = { deleteTarget = cust }, modifier = Modifier.size(38.dp)) {
                                Icon(Icons.Default.DeleteOutline, contentDescription = "Eliminar", tint = MaterialTheme.colorScheme.error, modifier = Modifier.size(20.dp))
                            }
                        }
                        if (cust.tags.isNotEmpty()) {
                            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                cust.tags.take(4).forEach { tg ->
                                    Box(
                                        modifier = Modifier
                                            .background(MaterialTheme.colorScheme.primaryContainer, RoundedCornerShape(6.dp))
                                            .padding(horizontal = 8.dp, vertical = 3.dp)
                                    ) {
                                        Text(tg, color = MaterialTheme.colorScheme.onPrimaryContainer, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    deleteTarget?.let { c ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("Eliminar cliente") },
            text = { Text("¿Querés borrar a ${c.name}, sus mensajes y traslados asociados?") },
            confirmButton = {
                Button(
                    onClick = {
                        deleteTarget = null
                        onDeleteCustomer(c.id)
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                ) { Text("Eliminar") }
            },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("Cancelar") } }
        )
    }
}

@Composable
private fun CustomerProfileScreen(
    detail: CrmCustomerDetail,
    onBack: () -> Unit,
    onSave: (String, String, String, String, List<String>, String) -> Unit,
    onOpenChat: () -> Unit,
    onDelete: () -> Unit
) {
    val context = LocalContext.current
    val c = detail.customer
    var name by remember(c.id, c.name) { mutableStateOf(c.name) }
    var phone by remember(c.id, c.phone) { mutableStateOf(c.phone ?: "") }
    var email by remember(c.id, c.email) { mutableStateOf(c.email) }
    var company by remember(c.id, c.company) { mutableStateOf(c.company) }
    var selectedTags by remember(c.id, c.tags) { mutableStateOf(c.tags.toSet()) }
    var notes by remember(c.id, c.notes) { mutableStateOf(c.notes) }
    var confirmDelete by remember { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(MaterialTheme.colorScheme.surface)
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver")
                }
                Text("Ficha del cliente", fontWeight = FontWeight.Bold, fontSize = 16.sp)
            }
            Row {
                IconButton(onClick = onOpenChat) {
                    Icon(Icons.AutoMirrored.Filled.Chat, contentDescription = "Chat")
                }
                c.waMeUrl?.let { url ->
                    IconButton(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }) {
                        Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "WhatsApp")
                    }
                }
                IconButton(onClick = { confirmDelete = true }) {
                    Icon(Icons.Default.DeleteOutline, contentDescription = "Eliminar", tint = MaterialTheme.colorScheme.error)
                }
            }
        }

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // KPIs simétricos 33% / 33% / 33%
            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                KpiMiniCard("Viajes", "${c.tripsCount}", Modifier.weight(1f))
                KpiMiniCard("Facturado", c.formattedSpent, Modifier.weight(1f))
                KpiMiniCard("Rating", c.avgRating?.let { "★ $it" } ?: "—", Modifier.weight(1f))
            }

            MoveFlowCard {
                Text("Datos y notas privadas", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                OutlinedTextField(value = name, onValueChange = { name = it }, label = { Text("Nombre") }, singleLine = true, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp))
                OutlinedTextField(value = phone, onValueChange = { phone = it }, label = { Text("Teléfono") }, singleLine = true, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp))
                OutlinedTextField(value = company, onValueChange = { company = it }, label = { Text("Empresa / Hotel (opcional)") }, singleLine = true, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp))
                OutlinedTextField(value = email, onValueChange = { email = it }, label = { Text("Correo (opcional)") }, singleLine = true, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(12.dp))

                Text("Etiquetas", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(PRESET_TAGS) { tag ->
                        val active = selectedTags.contains(tag)
                        FilterChip(
                            selected = active,
                            onClick = { selectedTags = if (active) selectedTags - tag else selectedTags + tag },
                            label = { Text(tag, fontSize = 12.sp) }
                        )
                    }
                }

                OutlinedTextField(
                    value = notes,
                    onValueChange = { notes = it },
                    label = { Text("Notas internas (solo las ves vos)") },
                    minLines = 2,
                    maxLines = 4,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp)
                )

                Button(
                    onClick = { onSave(name.trim(), phone.trim(), email.trim(), company.trim(), selectedTags.toList(), notes.trim()) },
                    modifier = Modifier.fillMaxWidth().height(46.dp),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Text("Guardar ficha", fontWeight = FontWeight.Bold)
                }
            }

            MoveFlowCard {
                Text("Historial de viajes (${detail.bookings.size})", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                if (detail.bookings.isEmpty()) {
                    Text("Todavía no registró viajes.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
                } else {
                    detail.bookings.forEach { b ->
                        HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    "#${b.id} · ${b.pickupAddress ?: "Origen"} → ${b.destination ?: "Destino"}",
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 13.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Text(
                                    "${b.status} · ${b.pickupDatetime ?: "Sin fecha"}",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 12.sp
                                )
                            }
                            Text(b.formattedPrice, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                        }
                    }
                }
            }
            Spacer(Modifier.height(20.dp))
        }
    }

    if (confirmDelete) {
        AlertDialog(
            onDismissRequest = { confirmDelete = false },
            title = { Text("Eliminar cliente") },
            text = { Text("Se borrará a ${c.name}, sus conversaciones y viajes.") },
            confirmButton = {
                Button(
                    onClick = {
                        confirmDelete = false
                        onDelete()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                ) { Text("Eliminar") }
            },
            dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancelar") } }
        )
    }
}

@Composable
private fun CrmOverviewView(
    overview: CrmOverviewInfo?,
    onOpenChat: (Int) -> Unit,
    onOpenProfile: (Int) -> Unit
) {
    val context = LocalContext.current
    if (overview == null) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator()
        }
        return
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // Grilla simétrica 2×2 de KPIs comerciales
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            KpiMiniCard("Consultas", "${overview.totalInquiries}", Modifier.weight(1f))
            KpiMiniCard("Confirmados", "${overview.confirmedTrips}", Modifier.weight(1f))
        }
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            KpiMiniCard("Conversión", "${overview.conversionRate}%", Modifier.weight(1f))
            KpiMiniCard("Facturación est.", overview.formattedRevenue, Modifier.weight(1f))
        }

        // Seguimiento de presupuestos enviados sin respuesta
        MoveFlowCard {
            Text("Seguimiento de presupuestos (${overview.pendingFollowups.size})", fontWeight = FontWeight.Bold, fontSize = 15.sp)
            if (overview.pendingFollowups.isEmpty()) {
                Text("No hay presupuestos pendientes de respuesta.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
            } else {
                overview.pendingFollowups.forEach { f ->
                    HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(f.customerName, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                            Text("${f.destination} · ${f.formattedPrice}", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                        }
                        Row {
                            IconButton(onClick = { onOpenChat(f.customerId) }) {
                                Icon(Icons.AutoMirrored.Filled.Chat, contentDescription = "Escribir")
                            }
                            f.waMeUrl?.let { url ->
                                IconButton(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }) {
                                    Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = "WhatsApp")
                                }
                            }
                        }
                    }
                }
            }
        }

        // Top clientes
        MoveFlowCard {
            Text("Top clientes", fontWeight = FontWeight.Bold, fontSize = 15.sp)
            if (overview.topCustomers.isEmpty()) {
                Text("Aún no hay actividad registrada.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
            } else {
                overview.topCustomers.forEach { tc ->
                    HorizontalDivider(color = MaterialTheme.colorScheme.outline.copy(alpha = 0.4f))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onOpenProfile(tc.id) }
                            .padding(vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.weight(1f)) {
                            BrandLogoBox(companyName = tc.name, logoUrl = null, size = 34.dp, cornerRadius = 10.dp)
                            Column {
                                Text(tc.name, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text("${tc.tripsCount} viajes", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                            }
                        }
                        Text(tc.formattedSpent, color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    }
                }
            }
        }
        Spacer(Modifier.height(20.dp))
    }
}

@Composable
private fun KpiMiniCard(label: String, value: String, modifier: Modifier = Modifier) {
    MoveFlowCard(modifier = modifier) {
        Text(label, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(value, fontWeight = FontWeight.ExtraBold, fontSize = 18.sp, color = MaterialTheme.colorScheme.primary, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}
