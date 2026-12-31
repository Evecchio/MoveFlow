package ar.com.monittour.central.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.ChatMessageItem
import ar.com.monittour.central.CustomerItem

@Composable
fun InboxScreen(
    customers: List<CustomerItem>,
    selectedCustomer: CustomerItem?,
    messages: List<ChatMessageItem>,
    onSelectCustomer: (CustomerItem) -> Unit,
    onBackToList: () -> Unit,
    onSendReply: (customerId: Int, text: String) -> Unit,
    onToggleAi: (customerId: Int) -> Unit,
    onDeleteCustomer: (customerId: Int) -> Unit
) {
    if (selectedCustomer != null) {
        CustomerChatView(
            customer = selectedCustomer,
            messages = messages,
            onBack = onBackToList,
            onSend = { text -> onSendReply(selectedCustomer.id, text) },
            onToggleAi = { onToggleAi(selectedCustomer.id) },
            onDelete = { onDeleteCustomer(selectedCustomer.id) }
        )
        return
    }

    if (customers.isEmpty()) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Text("Todavía no hay conversaciones.", color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        return
    }

    LazyColumn(
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        items(customers, key = { it.id }) { cust ->
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onSelectCustomer(cust) },
                shape = RoundedCornerShape(14.dp),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface)
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(cust.name, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                        val badgeColor = if (cust.aiPaused) MonitAmber else MonitGreen
                        Text(
                            if (cust.aiPaused) "IA pausada" else "IA activa",
                            color = badgeColor,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                    Text(
                        cust.lastMessage?.content ?: "Sin mensajes",
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 13.sp
                    )
                }
            }
        }
    }
}

@Composable
private fun CustomerChatView(
    customer: CustomerItem,
    messages: List<ChatMessageItem>,
    onBack: () -> Unit,
    onSend: (String) -> Unit,
    onToggleAi: () -> Unit,
    onDelete: () -> Unit
) {
    var draft by remember { mutableStateOf("") }
    var confirmDelete by remember { mutableStateOf(false) }
    val listState = rememberLazyListState()

    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) {
            listState.animateScrollToItem(messages.size - 1)
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(MaterialTheme.colorScheme.surface)
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver")
                }
                Column {
                    Text(customer.name, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Text(
                        customer.phone ?: customer.channel,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp
                    )
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = onToggleAi) {
                    Text(
                        if (customer.aiPaused) "Reanudar IA" else "Pausar IA",
                        color = if (customer.aiPaused) MonitGreen else MonitAmber,
                        fontWeight = FontWeight.Bold,
                        fontSize = 12.sp
                    )
                }
                IconButton(onClick = { confirmDelete = true }) {
                    Icon(Icons.Default.DeleteOutline, contentDescription = "Borrar chat", tint = MaterialTheme.colorScheme.error)
                }
            }
        }

        if (confirmDelete) {
            AlertDialog(
                onDismissRequest = { confirmDelete = false },
                title = { Text("Eliminar conversación") },
                text = { Text("Se borrará a ${customer.name}, sus mensajes y reservas asociadas. Esta acción no se puede deshacer.") },
                confirmButton = {
                    Button(
                        onClick = {
                            confirmDelete = false
                            onDelete()
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)
                    ) { Text("Eliminar") }
                },
                dismissButton = {
                    TextButton(onClick = { confirmDelete = false }) { Text("Cancelar") }
                }
            )
        }

        LazyColumn(
            state = listState,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
            contentPadding = PaddingValues(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(messages, key = { it.id }) { msg ->
                val outgoing = msg.sender != "customer"
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = if (outgoing) Arrangement.End else Arrangement.Start
                ) {
                    val bubbleBg = when {
                        msg.sender == "sergio" -> Color(0xFF0C4A6E)
                        outgoing -> Color(0xFF134E2A)
                        else -> MaterialTheme.colorScheme.surfaceVariant
                    }
                    val bubbleFg = if (outgoing) Color.White else MaterialTheme.colorScheme.onSurface
                    Column(
                        modifier = Modifier
                            .widthIn(max = 290.dp)
                            .background(bubbleBg, RoundedCornerShape(14.dp))
                            .padding(horizontal = 12.dp, vertical = 9.dp)
                    ) {
                        if (outgoing) {
                            Text(
                                if (msg.sender == "sergio") "Sergio" else "Asistente IA",
                                color = Color.White.copy(alpha = 0.72f),
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                        Text(msg.content, color = bubbleFg, fontSize = 14.sp)
                    }
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(MaterialTheme.colorScheme.surface)
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = draft,
                onValueChange = { draft = it },
                placeholder = { Text("Responder al pasajero…") },
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(14.dp),
                maxLines = 3
            )
            IconButton(
                onClick = {
                    val text = draft.trim()
                    if (text.isNotEmpty()) {
                        draft = ""
                        onSend(text)
                    }
                }
            ) {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Enviar", tint = MaterialTheme.colorScheme.primary)
            }
        }
    }
}
