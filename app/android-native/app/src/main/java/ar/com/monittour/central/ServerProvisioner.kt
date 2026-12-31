package ar.com.monittour.central

import com.jcraft.jsch.ChannelExec
import com.jcraft.jsch.JSch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.IOException

enum class CloudProvider(val id: String, val label: String, val tokenUrl: String) {
    HETZNER("hetzner", "Hetzner Cloud (~€4/mes)", "https://console.hetzner.cloud/"),
    DIGITALOCEAN("digitalocean", "DigitalOcean (~USD 6/mes)", "https://cloud.digitalocean.com/account/api/tokens")
}

enum class VpsScale(
    val id: String,
    val label: String,
    val spec: String,
    val hetznerType: String,
    val doSize: String
) {
    SMALL("small", "Inicial", "1–10 vehículos · 2 vCPU · 2 GB RAM", "cx22", "s-1vcpu-2gb"),
    MEDIUM("medium", "Crecimiento", "10–30 vehículos · 2–4 vCPU · 4 GB RAM", "cx32", "s-2vcpu-4gb"),
    LARGE("large", "Flota Grande", "30+ vehículos · 4–8 vCPU · 8 GB RAM", "cx42", "s-4vcpu-8gb")
}

object ServerProvisioner {
    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    fun buildInstallOneLiner(customDomain: String = ""): String {
        val domPrefix = if (customDomain.isNotBlank()) "VPS_DOMAIN=\"${customDomain.trim()}\" " else ""
        return "curl -fsSL ${BuildConfig.INSTALLER_SCRIPT_URL} | sudo ${domPrefix}bash"
    }

    fun buildCloudInitScript(customDomain: String = ""): String {
        val cmd = buildInstallOneLiner(customDomain)
        return """
            #cloud-config
            package_update: true
            packages:
              - curl
              - git
              - openssl
            runcmd:
              - $cmd
        """.trimIndent()
    }

    /**
     * Instala MoveFlow en cualquier VPS Ubuntu/Debian vacío vía SSH directo desde el celular.
     * La contraseña SSH nunca se guarda en disco.
     */
    suspend fun installViaSsh(
        api: MonitApi,
        host: String,
        port: Int,
        username: String,
        password: String,
        customDomain: String,
        onProgress: (String) -> Unit
    ): String = withContext(Dispatchers.IO) {
        val cleanHost = host.trim()
        onProgress("Conectando por SSH a $username@$cleanHost:$port…")

        val jsch = JSch()
        val session = jsch.getSession(username.trim(), cleanHost, port)
        session.setPassword(password)
        session.setConfig("StrictHostKeyChecking", "no")
        session.connect(15_000)

        try {
            onProgress("Instalando Docker, MoveFlow y HTTPS automático…")
            val channel = session.openChannel("exec") as ChannelExec
            channel.setCommand(buildInstallOneLiner(customDomain))
            val input = channel.inputStream
            val errStream = channel.errStream
            channel.connect(15_000)

            val output = StringBuilder()
            val buf = ByteArray(2048)
            while (!channel.isClosed) {
                while (input.available() > 0) {
                    val n = input.read(buf)
                    if (n > 0) output.append(String(buf, 0, n))
                }
                delay(400)
            }
            val errText = errStream.bufferedReader().readText()
            val exitCode = channel.exitStatus
            channel.disconnect()
            if (exitCode != 0) {
                throw IOException("Falló la instalación SSH (código $exitCode): ${errText.take(200)}")
            }

            val detectedUrl = Regex("MOVEFLOW_READY_URL=(https://\\S+)")
                .find(output.toString())
                ?.groupValues?.getOrNull(1)
                ?: if (customDomain.isNotBlank()) "https://${customDomain.trim()}" else "https://$cleanHost.nip.io"

            onProgress("Verificando servidor en $detectedUrl…")
            waitForHealth(api, detectedUrl, onProgress)
            detectedUrl
        } finally {
            session.disconnect()
        }
    }

    /**
     * Crea automáticamente un VPS en Hetzner Cloud o DigitalOcean con cloud-init directo desde el celular.
     * El API Token nunca se guarda en disco.
     */
    suspend fun provisionCloudVps(
        api: MonitApi,
        provider: CloudProvider,
        apiToken: String,
        scale: VpsScale,
        customDomain: String,
        onProgress: (String) -> Unit
    ): String = withContext(Dispatchers.IO) {
        val token = apiToken.trim()
        val userData = buildCloudInitScript(customDomain)
        val serverName = "moveflow-${System.currentTimeMillis() / 1000}"

        val ip: String = when (provider) {
            CloudProvider.HETZNER -> {
                onProgress("Creando servidor ${scale.label} en Hetzner Cloud…")
                val payload = JSONObject()
                    .put("name", serverName)
                    .put("server_type", scale.hetznerType)
                    .put("image", "ubuntu-24.04")
                    .put("user_data", userData)
                val req = Request.Builder()
                    .url("https://api.hetzner.cloud/v1/servers")
                    .header("Authorization", "Bearer $token")
                    .post(payload.toString().toRequestBody(jsonMedia))
                    .build()
                api.httpClient.newCall(req).execute().use { resp ->
                    val raw = resp.body?.string().orEmpty()
                    if (!resp.isSuccessful) {
                        val msg = runCatching { JSONObject(raw).getJSONObject("error").optString("message") }.getOrNull()
                        throw IOException(msg ?: "Error Hetzner HTTP ${resp.code}")
                    }
                    JSONObject(raw)
                        .getJSONObject("server")
                        .getJSONObject("public_net")
                        .getJSONObject("ipv4")
                        .getString("ip")
                }
            }

            CloudProvider.DIGITALOCEAN -> {
                onProgress("Creando Droplet ${scale.label} en DigitalOcean…")
                val payload = JSONObject()
                    .put("name", serverName)
                    .put("region", "nyc3")
                    .put("size", scale.doSize)
                    .put("image", "ubuntu-24-04-x64")
                    .put("user_data", userData)
                val req = Request.Builder()
                    .url("https://api.digitalocean.com/v2/droplets")
                    .header("Authorization", "Bearer $token")
                    .post(payload.toString().toRequestBody(jsonMedia))
                    .build()
                val dropletId = api.httpClient.newCall(req).execute().use { resp ->
                    val raw = resp.body?.string().orEmpty()
                    if (!resp.isSuccessful) {
                        val msg = runCatching { JSONObject(raw).optString("message") }.getOrNull()
                        throw IOException(msg ?: "Error DigitalOcean HTTP ${resp.code}")
                    }
                    JSONObject(raw).getJSONObject("droplet").getLong("id")
                }

                onProgress("Esperando IP pública asignada por DigitalOcean…")
                var assignedIp = ""
                repeat(20) {
                    delay(3000)
                    val getReq = Request.Builder()
                        .url("https://api.digitalocean.com/v2/droplets/$dropletId")
                        .header("Authorization", "Bearer $token")
                        .get()
                        .build()
                    api.httpClient.newCall(getReq).execute().use { r ->
                        if (r.isSuccessful) {
                            val v4 = JSONObject(r.body?.string().orEmpty())
                                .getJSONObject("droplet")
                                .getJSONObject("networks")
                                .optJSONArray("v4")
                            if (v4 != null) {
                                for (i in 0 until v4.length()) {
                                    val net = v4.getJSONObject(i)
                                    if (net.optString("type") == "public") {
                                        assignedIp = net.optString("ip_address")
                                    }
                                }
                            }
                        }
                    }
                    if (assignedIp.isNotBlank()) return@repeat
                }
                if (assignedIp.isBlank()) throw IOException("No se pudo obtener la IP del Droplet.")
                assignedIp
            }
        }

        val targetUrl = if (customDomain.isNotBlank()) "https://${customDomain.trim()}" else "https://$ip.nip.io"
        onProgress("IP asignada ($ip). Instalando MoveFlow y certificado HTTPS (~2 min)…")
        waitForHealth(api, targetUrl, onProgress)
        targetUrl
    }

    private suspend fun waitForHealth(api: MonitApi, url: String, onProgress: (String) -> Unit) {
        repeat(36) { attempt ->
            val ok = runCatching { api.probeServer(url) }.isSuccess
            if (ok) return
            if (attempt % 3 == 0) {
                onProgress("Esperando que $url responda (${attempt * 5}s)…")
            }
            delay(5000)
        }
        throw IOException("El servidor se creó en $url pero todavía está terminando de iniciar. Podés probar conectarte en 1 minuto.")
    }
}
