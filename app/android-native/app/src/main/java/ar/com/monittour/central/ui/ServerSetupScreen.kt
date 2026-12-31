package ar.com.monittour.central.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Cloud
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ar.com.monittour.central.*
import kotlinx.coroutines.launch

@Composable
fun ServerSetupScreen(
    currentUrl: String,
    api: MonitApi,
    onBack: () -> Unit,
    onServerSelected: (String) -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }

    var mode by remember { mutableStateOf("connect") } // connect | ssh | cloud
    var busy by remember { mutableStateOf(false) }
    var statusMsg by remember { mutableStateOf<String?>(null) }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    // Modo 1: Conectar a servidor existente
    var urlDraft by remember(currentUrl) { mutableStateOf(currentUrl) }

    // Modo 2: Instalar en VPS propio vía SSH
    var sshIp by remember { mutableStateOf("") }
    var sshPort by remember { mutableStateOf("22") }
    var sshUser by remember { mutableStateOf("root") }
    var sshPass by remember { mutableStateOf("") }
    var showSshPass by remember { mutableStateOf(false) }
    var sshDomain by remember { mutableStateOf("") }

    // Modo 3: Crear VPS automático en nube (Hetzner / DigitalOcean)
    var provider by remember { mutableStateOf(CloudProvider.HETZNER) }
    var scale by remember { mutableStateOf(VpsScale.SMALL) }
    var cloudToken by remember { mutableStateOf("") }
    var cloudDomain by remember { mutableStateOf("") }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.surface)
                    .statusBarsPadding()
                    .padding(horizontal = 8.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onBack, enabled = !busy) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver")
                }
                Column {
                    Text("Servidor de operaciones", fontWeight = FontWeight.Bold, fontSize = 17.sp)
                    Text("Infraestructura 100% propia y autónoma", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                }
            }
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize()
                .imePadding()
        ) {
            SegmentedBar(
                items = listOf(
                    "connect" to "Conectar",
                    "ssh" to "Mi VPS (SSH)",
                    "cloud" to "Crear VPS"
                ),
                selectedId = mode,
                onSelect = { if (!busy) { mode = it; errorMsg = null; statusMsg = null } },
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
            )

            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (!statusMsg.isNullOrBlank()) {
                    MoveFlowCard {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            if (busy) CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                            Text(statusMsg!!, color = MaterialTheme.colorScheme.primary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
                if (!errorMsg.isNullOrBlank()) {
                    MoveFlowCard {
                        Text(errorMsg!!, color = MaterialTheme.colorScheme.error, fontSize = 13.sp)
                    }
                }

                when (mode) {
                    "connect" -> {
                        MoveFlowCard {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Icon(Icons.Default.Dns, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                                Text("Conectar a un servidor MoveFlow", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            }
                            Text(
                                "Ingresá la dirección HTTPS de tu servidor propio (o el de tu empresa) para conectar esta app.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )
                            OutlinedTextField(
                                value = urlDraft,
                                onValueChange = { urlDraft = it },
                                label = { Text("URL del servidor (https://...)") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )
                            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                OutlinedButton(
                                    enabled = !busy && urlDraft.isNotBlank(),
                                    onClick = {
                                        scope.launch {
                                            busy = true; errorMsg = null; statusMsg = "Probando conexión…"
                                            runCatching { api.probeServer(urlDraft) }
                                                .onSuccess { (ms, h) ->
                                                    val wa = if (h.waConnected) "WA online" else "WA sin vincular"
                                                    statusMsg = "Conexión exitosa (${ms} ms · $wa)"
                                                }
                                                .onFailure { statusMsg = null; errorMsg = it.message ?: "No responde" }
                                            busy = false
                                        }
                                    },
                                    modifier = Modifier.weight(1f).height(46.dp),
                                    shape = RoundedCornerShape(12.dp)
                                ) { Text("Probar") }

                                Button(
                                    enabled = !busy && urlDraft.isNotBlank(),
                                    onClick = {
                                        val clean = urlDraft.trim().trimEnd('/').let {
                                            if (it.startsWith("http")) it else "https://$it"
                                        }
                                        onServerSelected(clean)
                                    },
                                    modifier = Modifier.weight(1f).height(46.dp),
                                    shape = RoundedCornerShape(12.dp)
                                ) { Text("Usar servidor", fontWeight = FontWeight.Bold) }
                            }
                        }

                        MoveFlowCard {
                            Text("¿Preferís instalar por consola en tu VPS?", fontWeight = FontWeight.Bold, fontSize = 14.sp)
                            Text(
                                "Pegá este comando único en cualquier Ubuntu/Debian (Hostinger, Contabo, AWS, GCP, DonWeb):",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )
                            val oneLiner = ServerProvisioner.buildInstallOneLiner()
                            Text(oneLiner, fontSize = 11.sp, color = MaterialTheme.colorScheme.primary)
                            OutlinedButton(
                                onClick = {
                                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                    cm.setPrimaryClip(ClipData.newPlainText("MoveFlow Installer", oneLiner))
                                    scope.launch { snackbar.showSnackbar("Comando copiado al portapapeles") }
                                },
                                modifier = Modifier.fillMaxWidth().height(42.dp),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Icon(Icons.Default.ContentCopy, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(8.dp))
                                Text("Copiar comando de instalación")
                            }
                        }
                    }

                    "ssh" -> {
                        MoveFlowCard {
                            Text("Instalar en mi VPS existente (SSH)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            Text(
                                "Ingresá los 3 datos que te dio tu proveedor de VPS (Ubuntu/Debian). La app instala MoveFlow directo desde tu celular y borra la contraseña al terminar.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedTextField(
                                    value = sshIp,
                                    onValueChange = { sshIp = it },
                                    label = { Text("IP del VPS") },
                                    singleLine = true,
                                    modifier = Modifier.weight(2f),
                                    shape = RoundedCornerShape(12.dp)
                                )
                                OutlinedTextField(
                                    value = sshPort,
                                    onValueChange = { sshPort = it.filter { c -> c.isDigit() } },
                                    label = { Text("Puerto") },
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                                    modifier = Modifier.weight(1f),
                                    shape = RoundedCornerShape(12.dp)
                                )
                            }
                            OutlinedTextField(
                                value = sshUser,
                                onValueChange = { sshUser = it },
                                label = { Text("Usuario SSH (ej. root o ubuntu)") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )
                            OutlinedTextField(
                                value = sshPass,
                                onValueChange = { sshPass = it },
                                label = { Text("Contraseña SSH") },
                                singleLine = true,
                                visualTransformation = if (showSshPass) VisualTransformation.None else PasswordVisualTransformation(),
                                trailingIcon = {
                                    IconButton(onClick = { showSshPass = !showSshPass }) {
                                        Icon(if (showSshPass) Icons.Default.VisibilityOff else Icons.Default.Visibility, contentDescription = null)
                                    }
                                },
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )
                            OutlinedTextField(
                                value = sshDomain,
                                onValueChange = { sshDomain = it },
                                label = { Text("Dominio propio (opcional)") },
                                placeholder = { Text("Vacío = HTTPS automático <IP>.nip.io") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )
                            Button(
                                enabled = !busy && sshIp.isNotBlank() && sshUser.isNotBlank() && sshPass.isNotBlank(),
                                onClick = {
                                    scope.launch {
                                        busy = true; errorMsg = null
                                        runCatching {
                                            ServerProvisioner.installViaSsh(
                                                api = api,
                                                host = sshIp,
                                                port = sshPort.toIntOrNull() ?: 22,
                                                username = sshUser,
                                                password = sshPass,
                                                customDomain = sshDomain,
                                                onProgress = { statusMsg = it }
                                            )
                                        }.onSuccess { readyUrl ->
                                            sshPass = ""
                                            statusMsg = "¡Servidor instalado y en línea!"
                                            onServerSelected(readyUrl)
                                        }.onFailure {
                                            statusMsg = null
                                            errorMsg = it.message ?: "Error en instalación SSH"
                                        }
                                        busy = false
                                    }
                                },
                                modifier = Modifier.fillMaxWidth().height(48.dp),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text(if (busy) "Instalando en el VPS…" else "Instalar y conectar automáticamente", fontWeight = FontWeight.Bold)
                            }
                        }
                    }

                    "cloud" -> {
                        MoveFlowCard {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Icon(Icons.Default.Cloud, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                                Text("Crear VPS automático (cloud-init)", fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            }
                            Text(
                                "MoveFlow crea un VPS nuevo directo en tu cuenta de nube usando cloud-init desde tu celular (sin intermediarios). El API Token se descarta al finalizar.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 12.sp
                            )

                            Text("1. Elegí tu proveedor de nube", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                CloudProvider.entries.forEach { p ->
                                    FilterChip(
                                        selected = provider == p,
                                        onClick = { provider = p },
                                        label = { Text(if (p == CloudProvider.HETZNER) "Hetzner" else "DigitalOcean", fontSize = 12.sp) },
                                        modifier = Modifier.weight(1f)
                                    )
                                }
                            }

                            Text("2. Escala de tu operación", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                VpsScale.entries.forEach { sc ->
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        RadioButton(selected = scale == sc, onClick = { scale = sc })
                                        Column {
                                            Text(sc.label, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                                            Text(sc.spec, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                                        }
                                    }
                                }
                            }

                            OutlinedButton(
                                onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(provider.tokenUrl))) },
                                modifier = Modifier.fillMaxWidth().height(42.dp),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(8.dp))
                                Text("Abrir panel de ${if (provider == CloudProvider.HETZNER) "Hetzner" else "DigitalOcean"} para generar Token")
                            }

                            OutlinedTextField(
                                value = cloudToken,
                                onValueChange = { cloudToken = it },
                                label = { Text("API Token (Lectura + Escritura)") },
                                singleLine = true,
                                visualTransformation = PasswordVisualTransformation(),
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )

                            OutlinedTextField(
                                value = cloudDomain,
                                onValueChange = { cloudDomain = it },
                                label = { Text("Dominio propio (opcional)") },
                                placeholder = { Text("Vacío = HTTPS automático <IP>.nip.io") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(12.dp)
                            )

                            Button(
                                enabled = !busy && cloudToken.trim().length >= 16,
                                onClick = {
                                    scope.launch {
                                        busy = true; errorMsg = null
                                        runCatching {
                                            ServerProvisioner.provisionCloudVps(
                                                api = api,
                                                provider = provider,
                                                apiToken = cloudToken,
                                                scale = scale,
                                                customDomain = cloudDomain,
                                                onProgress = { statusMsg = it }
                                            )
                                        }.onSuccess { readyUrl ->
                                            cloudToken = ""
                                            statusMsg = "¡VPS creado y en línea!"
                                            onServerSelected(readyUrl)
                                        }.onFailure {
                                            statusMsg = null
                                            errorMsg = it.message ?: "Error creando VPS"
                                        }
                                        busy = false
                                    }
                                },
                                modifier = Modifier.fillMaxWidth().height(48.dp),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Text(if (busy) "Creando VPS…" else "Crear mi servidor ahora", fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    }
}
