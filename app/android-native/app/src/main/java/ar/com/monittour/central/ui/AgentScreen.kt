package ar.com.monittour.central.ui

import android.app.Activity
import android.content.Intent
import android.speech.RecognizerIntent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.*
import java.util.Locale

private val QUICK_PROMPTS = listOf(
    "Resumen de hoy" to "Dame un resumen operativo de hoy: reservas, presupuestos pendientes y estado de WhatsApp.",
    "Viajes sin chofer" to "Mostrame los traslados confirmados o pendientes que todavía no tienen chofer asignado.",
    "Ajustar estilo del bot" to "Quiero que cuando el bot ya se presentó y saludó, en las próximas respuestas sea más conciso y directo al grano sin sonar lejano. Simulame cómo quedaría.",
    "Subir tarifas 10%" to "Mostrame cómo quedarían las tarifas si subimos un 10% todo el tarifario redondeando a $500.",
    "Estado del servidor" to "Revisá el estado del servidor, espacio en disco, WhatsApp y Gemini."
)

@Composable
fun AgentScreen(
    companyName: String,
    geminiConfigured: Boolean,
    threads: List<AgentThreadItem>,
    activeThread: AgentThreadItem?,
    messages: List<AgentMessageItem>,
    sending: Boolean,
    processingActionId: Int?,
    biometricConfirmEnabled: Boolean,
    onSelectThread: (AgentThreadItem) -> Unit,
    onNewThread: () -> Unit,
    onDeleteThread: (Int) -> Unit,
    onSendMessage: (String) -> Unit,
    onConfirmAction: (AgentPendingActionItem) -> Unit,
    onCancelAction: (AgentPendingActionItem) -> Unit,
    onUiAction: (AgentUiActionItem) -> Unit,
    onOpenGeminiSettings: () -> Unit
) {
    var draft by remember { mutableStateOf("") }
    var showThreadsDialog by remember { mutableStateOf(false) }
    val listState = rememberLazyListState()

    val voiceLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == Activity.RESULT_OK) {
            val spoken = res.data
                ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                ?.firstOrNull()
                ?.trim()
            if (!spoken.isNullOrBlank()) {
                draft = if (draft.isBlank()) spoken else "$draft $spoken"
            }
        }
    }

    LaunchedEffect(messages.size, sending) {
        if (messages.isNotEmpty()) {
            listState.animateScrollToItem(messages.size - 1)
        }
    }

    if (showThreadsDialog) {
        AlertDialog(
            onDismissRequest = { showThreadsDialog = false },
            title = { Text("Conversaciones del Asistente", fontWeight = FontWeight.Bold, fontSize = 16.sp) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (threads.isEmpty()) {
                        Text(
                            "Todavía no hay conversaciones guardadas.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 13.sp
                        )
                    } else {
                        threads.take(12).forEach { t ->
                            val isSelected = activeThread?.id == t.id
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = if (isSelected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        onSelectThread(t)
                                        showThreadsDialog = false
                                    }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text(
                                        t.title,
                                        modifier = Modifier.weight(1f),
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                        fontSize = 13.sp
                                    )
                                    IconButton(
                                        onClick = { onDeleteThread(t.id) },
                                        modifier = Modifier.size(28.dp)
                                    ) {
                                        Icon(
                                            Icons.Default.DeleteOutline,
                                            contentDescription = "Borrar charla",
                                            tint = MaterialTheme.colorScheme.error,
                                            modifier = Modifier.size(18.dp)
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    showThreadsDialog = false
                    onNewThread()
                }) { Text("Nueva charla") }
            },
            dismissButton = {
                TextButton(onClick = { showThreadsDialog = false }) { Text("Cerrar") }
            }
        )
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // Barra superior del Asistente (charla activa + historial + nueva)
        Surface(
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 1.dp,
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier
                        .weight(1f)
                        .clickable { showThreadsDialog = true }
                ) {
                    Box(
                        modifier = Modifier
                            .size(30.dp)
                            .clip(CircleShape)
                            .background(MaterialTheme.colorScheme.primaryContainer),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            Icons.Default.AutoAwesome,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.size(16.dp)
                        )
                    }
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            activeThread?.title ?: "Asistente $companyName",
                            fontWeight = FontWeight.Bold,
                            fontSize = 14.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        Text(
                            if (biometricConfirmEnabled) "Confirmación con huella/PIN activa" else "Copiloto de gestión total",
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 11.sp
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    IconButton(onClick = { showThreadsDialog = true }, modifier = Modifier.size(36.dp)) {
                        Icon(Icons.Default.History, contentDescription = "Historial", modifier = Modifier.size(20.dp))
                    }
                    IconButton(onClick = onNewThread, modifier = Modifier.size(36.dp)) {
                        Icon(Icons.Default.AddComment, contentDescription = "Nueva charla", modifier = Modifier.size(20.dp))
                    }
                }
            }
        }

        if (!geminiConfigured) {
            Surface(
                color = MaterialTheme.colorScheme.errorContainer.copy(alpha = 0.7f),
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpenGeminiSettings() }
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        "Cargá tu clave BYOK de Gemini para activar el modo agéntico completo.",
                        color = MaterialTheme.colorScheme.onErrorContainer,
                        fontSize = 12.sp,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        "Configurar",
                        color = MaterialTheme.colorScheme.primary,
                        fontWeight = FontWeight.Bold,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(start = 8.dp)
                    )
                }
            }
        }

        // Lista de mensajes o estado vacío
        if (messages.isEmpty()) {
            Column(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                MoveFlowCard {
                    Text(
                        "Asistente de gestión de $companyName",
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp
                    )
                    Text(
                        "Pedime cualquier acción sobre tu operación: reservas, despachos, CRM, mensajes, tarifario, reglas de estilo del bot o estado del servidor. Siempre te muestro un resumen antes de aplicar cambios.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 13.sp,
                        lineHeight = 18.sp
                    )
                }

                Text(
                    "Sugerencias rápidas",
                    fontWeight = FontWeight.SemiBold,
                    fontSize = 13.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    QUICK_PROMPTS.forEach { (label, prompt) ->
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = MaterialTheme.colorScheme.surface,
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable(enabled = !sending) { onSendMessage(prompt) }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Text(label, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                Icon(
                                    Icons.Default.ArrowForward,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(16.dp)
                                )
                            }
                        }
                    }
                }
            }
        } else {
            LazyColumn(
                state = listState,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                items(messages, key = { it.id }) { msg ->
                    AgentMessageBubble(
                        message = msg,
                        processingActionId = processingActionId,
                        biometricConfirmEnabled = biometricConfirmEnabled,
                        onConfirmAction = onConfirmAction,
                        onCancelAction = onCancelAction,
                        onUiAction = onUiAction
                    )
                }
                if (sending) {
                    item(key = "typing_indicator") {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.padding(vertical = 6.dp)
                        ) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                            Text(
                                "Analizando datos de $companyName…",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )
                        }
                    }
                }
            }
        }

        // Chips compactos horizontales cuando ya hay conversación
        if (messages.isNotEmpty() && !sending) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 12.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                QUICK_PROMPTS.take(4).forEach { (label, prompt) ->
                    AssistChip(
                        onClick = { onSendMessage(prompt) },
                        label = { Text(label, fontSize = 11.sp) }
                    )
                }
            }
        }

        // Barra de entrada (texto + dictado por voz + enviar)
        Surface(
            color = MaterialTheme.colorScheme.surface,
            tonalElevation = 2.dp,
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                IconButton(
                    enabled = !sending,
                    onClick = {
                        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                            putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale("es", "AR"))
                            putExtra(RecognizerIntent.EXTRA_PROMPT, "Decile al Asistente qué necesitás…")
                        }
                        runCatching { voiceLauncher.launch(intent) }
                    }
                ) {
                    Icon(
                        Icons.Default.Mic,
                        contentDescription = "Dictar por voz",
                        tint = MaterialTheme.colorScheme.primary
                    )
                }

                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    placeholder = { Text("Pedile algo al Asistente…", fontSize = 13.sp) },
                    modifier = Modifier.weight(1f),
                    maxLines = 4,
                    shape = RoundedCornerShape(14.dp)
                )

                FilledIconButton(
                    enabled = !sending && draft.isNotBlank(),
                    onClick = {
                        val txt = draft.trim()
                        draft = ""
                        onSendMessage(txt)
                    }
                ) {
                    Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Enviar")
                }
            }
        }
    }
}

@Composable
private fun AgentMessageBubble(
    message: AgentMessageItem,
    processingActionId: Int?,
    biometricConfirmEnabled: Boolean,
    onConfirmAction: (AgentPendingActionItem) -> Unit,
    onCancelAction: (AgentPendingActionItem) -> Unit,
    onUiAction: (AgentUiActionItem) -> Unit
) {
    val isUser = message.role == "user"
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = if (isUser) Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        if (!isUser && message.toolsUsed.isNotEmpty()) {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                message.toolsUsed.forEach { toolLabel ->
                    Surface(
                        shape = RoundedCornerShape(999.dp),
                        color = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.65f)
                    ) {
                        Text(
                            toolLabel,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Medium,
                            color = MaterialTheme.colorScheme.onSecondaryContainer,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                        )
                    }
                }
            }
        }

        Surface(
            shape = RoundedCornerShape(
                topStart = 14.dp,
                topEnd = 14.dp,
                bottomStart = if (isUser) 14.dp else 4.dp,
                bottomEnd = if (isUser) 4.dp else 14.dp
            ),
            color = if (isUser) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface,
            border = if (isUser) null else BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.widthIn(max = 320.dp)
        ) {
            Text(
                text = message.content,
                color = if (isUser) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface,
                fontSize = 13.5.sp,
                lineHeight = 19.sp,
                modifier = Modifier.padding(horizontal = 13.dp, vertical = 10.dp)
            )
        }

        // Botón seguro para pantallas nativas (ej. ServerSetupScreen / WhatsApp QR)
        message.uiAction?.let { uiAct ->
            OutlinedButton(
                onClick = { onUiAction(uiAct) },
                shape = RoundedCornerShape(10.dp)
            ) {
                Icon(Icons.Default.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(6.dp))
                Text(uiAct.label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            }
        }

        // Tarjeta de Confirmación (Human-in-the-Loop)
        message.pendingAction?.let { act ->
            PendingActionCard(
                action = act,
                busy = processingActionId == act.id,
                biometricConfirmEnabled = biometricConfirmEnabled,
                onConfirm = { onConfirmAction(act) },
                onCancel = { onCancelAction(act) }
            )
        }
    }
}

@Composable
private fun PendingActionCard(
    action: AgentPendingActionItem,
    busy: Boolean,
    biometricConfirmEnabled: Boolean,
    onConfirm: () -> Unit,
    onCancel: () -> Unit
) {
    val isPending = action.status == "pending"
    val borderColor = when (action.status) {
        "confirmed" -> MonitGreen
        "cancelled", "expired" -> MaterialTheme.colorScheme.outlineVariant
        else -> MaterialTheme.colorScheme.primary
    }

    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.5.dp, borderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Icon(
                    when (action.status) {
                        "confirmed" -> Icons.Default.CheckCircle
                        "cancelled" -> Icons.Default.Cancel
                        else -> Icons.Default.VerifiedUser
                    },
                    contentDescription = null,
                    tint = borderColor,
                    modifier = Modifier.size(18.dp)
                )
                Text(
                    when (action.status) {
                        "confirmed" -> "Acción aplicada"
                        "cancelled" -> "Acción cancelada"
                        "expired" -> "Acción expirada"
                        else -> "Confirmar acción"
                    },
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp,
                    color = borderColor
                )
            }

            Text(action.summary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)

            // Preview según tipo
            if (action.previewType == "bot_simulation") {
                action.simTurn1?.let { t1 ->
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("Simulación Turno 1 (Primer saludo)", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                            Text(t1, fontSize = 12.sp, lineHeight = 16.sp)
                        }
                    }
                }
                action.simTurn2?.let { t2 ->
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Text("Simulación Turno 2 (Seguimiento conciso)", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = MonitGreen)
                            Text(t2, fontSize = 12.sp, lineHeight = 16.sp)
                        }
                    }
                }
            } else if (action.previewRows.isNotEmpty()) {
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        action.previewRows.forEach { row ->
                            if (row.before != null && row.after != null) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text(row.label, fontSize = 11.sp, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text("${row.before} → ${row.after}", fontSize = 11.sp, fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.primary)
                                }
                            } else {
                                Text("${row.label}: ${row.value}", fontSize = 12.sp)
                            }
                        }
                    }
                }
            }

            if (isPending) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedButton(
                        enabled = !busy,
                        onClick = onCancel,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        Text("Cancelar", fontSize = 12.sp)
                    }
                    Button(
                        enabled = !busy,
                        onClick = onConfirm,
                        modifier = Modifier.weight(1f).height(42.dp),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        if (busy) {
                            CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = MaterialTheme.colorScheme.onPrimary)
                        } else {
                            if (biometricConfirmEnabled) {
                                Icon(Icons.Default.Fingerprint, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(4.dp))
                            }
                            Text("Confirmar", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}
