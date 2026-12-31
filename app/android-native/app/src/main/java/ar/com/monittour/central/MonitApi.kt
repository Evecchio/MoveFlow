package ar.com.monittour.central

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

class UnauthorizedException : IOException("Sesión expirada")

class MonitApi(private val baseUrlProvider: () -> String = { BuildConfig.API_BASE_URL }) {
    private val baseUrl: String
        get() = baseUrlProvider().trim().trimEnd('/')

    val httpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(20, TimeUnit.SECONDS)
        .pingInterval(25, TimeUnit.SECONDS)
        .build()

    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    private suspend fun requestJson(
        method: String,
        path: String,
        token: String? = null,
        body: JSONObject? = null
    ): JSONObject = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url("$baseUrl$path")
        if (!token.isNullOrBlank()) {
            builder.header("Authorization", "Bearer $token")
        }
        val reqBody = body?.toString()?.toRequestBody(jsonMedia)
            ?: if (method == "POST" || method == "PUT") "{}".toRequestBody(jsonMedia) else null
        when (method) {
            "GET" -> builder.get()
            "POST" -> builder.post(reqBody!!)
            "PUT" -> builder.put(reqBody!!)
            "DELETE" -> builder.delete(reqBody)
            else -> builder.method(method, reqBody)
        }
        httpClient.newCall(builder.build()).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (resp.code == 401 && path != "/api/auth/login") {
                throw UnauthorizedException()
            }
            if (!resp.isSuccessful) {
                val detail = try {
                    JSONObject(raw).optString("detail").ifBlank { "Error HTTP ${resp.code}" }
                } catch (_: Exception) {
                    "Error HTTP ${resp.code}"
                }
                throw IOException(detail)
            }
            if (raw.isBlank()) JSONObject() else JSONObject(raw)
        }
    }

    suspend fun login(email: String, password: String): Pair<String, TenantBranding> {
        val payload = JSONObject().put("email", email).put("password", password)
        val res = requestJson("POST", "/api/auth/login", body = payload)
        val tok = res.getString("access_token")
        val tenant = JsonParsers.parseTenant(res.optJSONObject("tenant"))
        return tok to tenant
    }

    suspend fun registerTenant(
        companyName: String,
        email: String,
        password: String,
        accentColor: String,
        currency: String = "ARS"
    ): Pair<String, TenantBranding> {
        val payload = JSONObject()
            .put("company_name", companyName)
            .put("email", email)
            .put("password", password)
            .put("accent_color", accentColor)
            .put("currency", currency)
        val res = requestJson("POST", "/api/auth/register-tenant", body = payload)
        val tok = res.getString("access_token")
        val tenant = JsonParsers.parseTenant(res.optJSONObject("tenant"))
        return tok to tenant
    }

    suspend fun getBranding(token: String): TenantBranding =
        JsonParsers.parseTenant(requestJson("GET", "/api/admin/branding", token = token))

    suspend fun updateBranding(token: String, name: String?, accentColor: String?, currency: String? = null): TenantBranding {
        val payload = JSONObject()
        if (!name.isNullOrBlank()) payload.put("name", name.trim())
        if (!accentColor.isNullOrBlank()) payload.put("accent_color", accentColor.trim())
        if (!currency.isNullOrBlank()) payload.put("currency", currency.trim())
        return JsonParsers.parseTenant(requestJson("PUT", "/api/admin/branding", token = token, body = payload))
    }

    suspend fun uploadLogo(token: String, bytes: ByteArray, fileName: String = "logo.png"): TenantBranding =
        withContext(Dispatchers.IO) {
            val body = MultipartBody.Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("file", fileName, bytes.toRequestBody("image/png".toMediaType()))
                .build()
            val req = Request.Builder()
                .url("$baseUrl/api/admin/branding/logo")
                .header("Authorization", "Bearer $token")
                .post(body)
                .build()
            httpClient.newCall(req).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) throw IOException("No se pudo subir el logo (HTTP ${resp.code})")
                JsonParsers.parseTenant(JSONObject(raw))
            }
        }

    suspend fun getIntegrations(token: String): List<IntegrationItem> {
        val res = requestJson("GET", "/api/admin/integrations", token = token)
        return JsonParsers.mapArray(res.optJSONArray("integrations"), JsonParsers::parseIntegration)
    }

    suspend fun saveIntegration(token: String, provider: String, enabled: Boolean, config: Map<String, String>): IntegrationItem {
        val cfgObj = JSONObject()
        config.forEach { (k, v) -> cfgObj.put(k, v) }
        val payload = JSONObject()
            .put("provider", provider)
            .put("enabled", enabled)
            .put("config", cfgObj)
        return JsonParsers.parseIntegration(requestJson("PUT", "/api/admin/integrations", token = token, body = payload))
    }

    suspend fun testIntegration(token: String, provider: String): Pair<Boolean, String> {
        val res = requestJson("POST", "/api/admin/integrations/test/$provider", token = token)
        return res.optBoolean("ok", false) to res.optString("detail", "")
    }

    suspend fun fetchGeminiModels(token: String, apiKey: String = ""): List<GeminiModelOption> {
        val payload = JSONObject().put("api_key", apiKey.trim())
        val res = requestJson("POST", "/api/admin/integrations/gemini/models", token = token, body = payload)
        return JsonParsers.mapArray(res.optJSONArray("models"), JsonParsers::parseGeminiModel)
    }

    suspend fun deleteIntegration(token: String, provider: String) {
        requestJson("DELETE", "/api/admin/integrations/$provider", token = token)
    }

    suspend fun deleteBooking(token: String, bookingId: Int) {
        requestJson("DELETE", "/api/admin/bookings/$bookingId", token = token)
    }

    suspend fun deleteCustomer(token: String, customerId: Int) {
        requestJson("DELETE", "/api/admin/customers/$customerId", token = token)
    }

    suspend fun deleteDriver(token: String, driverId: Int) {
        requestJson("DELETE", "/api/admin/drivers/$driverId", token = token)
    }

    suspend fun purgeData(token: String, scope: String, days: Int = 30, confirmName: String = ""): JSONObject {
        val payload = JSONObject()
            .put("scope", scope)
            .put("days", days)
            .put("confirm_name", confirmName)
        return requestJson("POST", "/api/admin/data/purge", token = token, body = payload)
    }

    suspend fun deleteTenant(token: String, confirmName: String) {
        val payload = JSONObject().put("confirm_name", confirmName)
        requestJson("DELETE", "/api/admin/tenant", token = token, body = payload)
    }

    suspend fun downloadExportZip(token: String, destFile: File): File = withContext(Dispatchers.IO) {
        val req = Request.Builder()
            .url("$baseUrl/api/admin/data/export")
            .header("Authorization", "Bearer $token")
            .get()
            .build()
        httpClient.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IOException("No se pudo exportar (HTTP ${resp.code})")
            val body = resp.body ?: throw IOException("Respuesta vacía")
            destFile.outputStream().use { out -> body.byteStream().copyTo(out) }
        }
        destFile
    }

    suspend fun getHealth(): HealthInfo =
        JsonParsers.parseHealth(requestJson("GET", "/api/health"))

    suspend fun getBookings(token: String): List<BookingItem> {
        val res = requestJson("GET", "/api/admin/bookings", token = token)
        return JsonParsers.mapArray(res.optJSONArray("bookings"), JsonParsers::parseBooking)
    }

    suspend fun approveBooking(token: String, bookingId: Int, price: Double?, note: String?) {
        val payload = JSONObject()
        if (price != null && price > 0) payload.put("estimated_price", price)
        if (!note.isNullOrBlank()) payload.put("note", note.trim())
        requestJson("POST", "/api/admin/bookings/$bookingId/approve", token = token, body = payload)
    }

    suspend fun rejectBooking(token: String, bookingId: Int) {
        requestJson("POST", "/api/admin/bookings/$bookingId/reject", token = token)
    }

    suspend fun dispatchDriver(token: String, bookingId: Int, driverId: Int?) {
        val payload = JSONObject()
        if (driverId != null) payload.put("driver_id", driverId)
        requestJson("POST", "/api/admin/bookings/$bookingId/dispatch-driver", token = token, body = payload)
    }

    suspend fun getCustomers(token: String): List<CustomerItem> {
        val res = requestJson("GET", "/api/admin/customers", token = token)
        return JsonParsers.mapArray(res.optJSONArray("customers"), JsonParsers::parseCustomer)
    }

    suspend fun getCustomerMessages(token: String, customerId: Int): Pair<CustomerItem, List<ChatMessageItem>> {
        val res = requestJson("GET", "/api/admin/customers/$customerId/messages", token = token)
        val cust = JsonParsers.parseCustomer(res.getJSONObject("customer"))
        val msgs = JsonParsers.mapArray(res.optJSONArray("messages"), JsonParsers::parseMessage)
        return cust to msgs
    }

    suspend fun replyCustomer(token: String, customerId: Int, content: String) {
        val payload = JSONObject().put("content", content)
        requestJson("POST", "/api/admin/customers/$customerId/reply", token = token, body = payload)
    }

    suspend fun toggleCustomerAi(token: String, customerId: Int): CustomerItem {
        val res = requestJson("POST", "/api/admin/customers/$customerId/toggle-ai", token = token)
        return JsonParsers.parseCustomer(res)
    }

    suspend fun getDrivers(token: String): List<DriverItem> {
        val res = requestJson("GET", "/api/admin/drivers", token = token)
        return JsonParsers.mapArray(res.optJSONArray("drivers"), JsonParsers::parseDriver)
    }

    suspend fun createDriver(
        token: String,
        name: String,
        phone: String,
        vehicleType: String,
        vehicleModel: String,
        licensePlate: String
    ): DriverItem {
        val payload = JSONObject()
            .put("name", name)
            .put("phone", phone)
            .put("vehicle_type", vehicleType)
            .put("vehicle_model", vehicleModel)
            .put("license_plate", licensePlate)
            .put("active", true)
        val res = requestJson("POST", "/api/admin/drivers", token = token, body = payload)
        return JsonParsers.parseDriver(res)
    }

    suspend fun getSettings(token: String): AdminSettingsInfo =
        JsonParsers.parseSettings(requestJson("GET", "/api/admin/settings", token = token))

    suspend fun updateSettings(
        token: String,
        centralEnabled: Boolean? = null,
        requirePreapprovalAll: Boolean? = null
    ) {
        val payload = JSONObject()
        if (centralEnabled != null) payload.put("central_enabled", centralEnabled)
        if (requirePreapprovalAll != null) payload.put("require_sergio_preapproval_all", requirePreapprovalAll)
        requestJson("PUT", "/api/admin/settings", token = token, body = payload)
    }

    suspend fun getAppVersion(): AppVersionInfo =
        JsonParsers.parseAppVersion(requestJson("GET", "/api/app/version"))

    suspend fun getCrmCustomers(token: String, query: String = "", tag: String = ""): List<CrmCustomerItem> {
        val q = java.net.URLEncoder.encode(query, "UTF-8")
        val t = java.net.URLEncoder.encode(tag, "UTF-8")
        val res = requestJson("GET", "/api/admin/crm/customers?q=$q&tag=$t", token = token)
        return JsonParsers.mapArray(res.optJSONArray("customers"), JsonParsers::parseCrmCustomer)
    }

    suspend fun getCrmCustomerDetail(token: String, customerId: Int): CrmCustomerDetail =
        JsonParsers.parseCrmDetail(requestJson("GET", "/api/admin/crm/customers/$customerId", token = token))

    suspend fun updateCrmCustomer(
        token: String,
        customerId: Int,
        name: String,
        phone: String,
        email: String,
        company: String,
        tags: List<String>,
        notes: String
    ): CrmCustomerItem {
        val arr = org.json.JSONArray()
        tags.forEach { arr.put(it) }
        val payload = JSONObject()
            .put("name", name)
            .put("phone", phone)
            .put("email", email)
            .put("company", company)
            .put("tags", arr)
            .put("notes", notes)
        val res = requestJson("PUT", "/api/admin/crm/customers/$customerId", token = token, body = payload)
        return JsonParsers.parseCrmCustomer(res.getJSONObject("customer"))
    }

    suspend fun getCrmOverview(token: String): CrmOverviewInfo =
        JsonParsers.parseCrmOverview(requestJson("GET", "/api/admin/crm/overview", token = token))

    suspend fun getSystemStatus(token: String): SystemStatusInfo =
        JsonParsers.parseSystemStatus(requestJson("GET", "/api/admin/system/status", token = token))

    suspend fun getWhatsappStatus(token: String): WaStatusInfo =
        JsonParsers.parseWaStatus(requestJson("GET", "/api/whatsapp/status", token = token))

    suspend fun logoutWhatsapp(token: String) {
        requestJson("POST", "/api/whatsapp/logout", token = token)
    }

    suspend fun changePassword(token: String, currentPassword: String, newPassword: String) {
        val payload = JSONObject()
            .put("current_password", currentPassword)
            .put("new_password", newPassword)
        requestJson("POST", "/api/auth/change-password", token = token, body = payload)
    }

    suspend fun getPricing(token: String): List<PricingRuleItem> {
        val res = requestJson("GET", "/api/admin/pricing", token = token)
        return JsonParsers.mapArray(res.optJSONArray("pricing_rules"), JsonParsers::parsePricingRule)
    }

    suspend fun savePricingRule(
        token: String,
        id: Int?,
        zoneOrService: String,
        vehicleType: String,
        basePrice: Double,
        perKmExtra: Double,
        currency: String
    ) = withContext(Dispatchers.IO) {
        val item = JSONObject()
            .put("zone_or_service", zoneOrService)
            .put("vehicle_type", vehicleType)
            .put("base_price", basePrice)
            .put("per_km_extra", perKmExtra)
            .put("currency", currency)
        if (id != null && id > 0) item.put("id", id)
        val arr = org.json.JSONArray().put(item)
        val req = Request.Builder()
            .url("$baseUrl/api/admin/pricing")
            .header("Authorization", "Bearer $token")
            .put(arr.toString().toRequestBody(jsonMedia))
            .build()
        httpClient.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IOException("No se pudo guardar la tarifa (HTTP ${resp.code})")
        }
    }

    suspend fun deletePricingRule(token: String, ruleId: Int) {
        requestJson("DELETE", "/api/admin/pricing/$ruleId", token = token)
    }

    // ------------------------------------------------------------------
    // Asistente Agéntico MoveFlow
    // ------------------------------------------------------------------
    suspend fun getAgentThreads(token: String): AgentThreadsResponse {
        val res = requestJson("GET", "/api/admin/agent/threads", token = token)
        return AgentThreadsResponse(
            geminiConfigured = res.optBoolean("gemini_configured", false),
            geminiModel = res.optString("gemini_model", "gemini-2.5-flash"),
            threads = JsonParsers.mapArray(res.optJSONArray("threads"), JsonParsers::parseAgentThread)
        )
    }

    suspend fun createAgentThread(token: String, title: String = "Nueva charla"): AgentThreadItem {
        val payload = JSONObject().put("title", title)
        val res = requestJson("POST", "/api/admin/agent/threads", token = token, body = payload)
        return JsonParsers.parseAgentThread(res)
    }

    suspend fun deleteAgentThread(token: String, threadId: Int) {
        requestJson("DELETE", "/api/admin/agent/threads/$threadId", token = token)
    }

    suspend fun getAgentMessages(token: String, threadId: Int): List<AgentMessageItem> {
        val res = requestJson("GET", "/api/admin/agent/threads/$threadId/messages", token = token)
        return JsonParsers.mapArray(res.optJSONArray("messages"), JsonParsers::parseAgentMessage)
    }

    suspend fun sendAgentMessage(token: String, threadId: Int, message: String): Pair<AgentThreadItem, AgentMessageItem> {
        val payload = JSONObject().put("message", message)
        val res = requestJson("POST", "/api/admin/agent/threads/$threadId/chat", token = token, body = payload)
        val thread = JsonParsers.parseAgentThread(res.getJSONObject("thread"))
        val msg = JsonParsers.parseAgentMessage(res.getJSONObject("message"))
        return thread to msg
    }

    suspend fun confirmAgentAction(token: String, actionId: Int): Pair<Boolean, String> {
        val res = requestJson("POST", "/api/admin/agent/actions/$actionId/confirm", token = token)
        return res.optBoolean("ok", false) to res.optString("detail", "")
    }

    suspend fun cancelAgentAction(token: String, actionId: Int) {
        requestJson("POST", "/api/admin/agent/actions/$actionId/cancel", token = token)
    }

    suspend fun probeServer(url: String): Pair<Long, HealthInfo> = withContext(Dispatchers.IO) {
        val clean = url.trim().trimEnd('/').let { if (it.startsWith("http")) it else "https://$it" }
        val t0 = System.currentTimeMillis()
        val req = Request.Builder().url("$clean/api/health").get().build()
        httpClient.newCall(req).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) throw IOException("Servidor respondió HTTP ${resp.code}")
            val ms = System.currentTimeMillis() - t0
            ms to JsonParsers.parseHealth(JSONObject(raw))
        }
    }

    fun buildAdminWsUrl(token: String): String {
        val wsBase = baseUrl.replaceFirst("https://", "wss://").replaceFirst("http://", "ws://")
        return "$wsBase/ws/admin?token=${java.net.URLEncoder.encode(token, "UTF-8")}"
    }
}
