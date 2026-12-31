package ar.com.monittour.central

import org.json.JSONArray
import org.json.JSONObject

data class TenantBranding(
    val id: Int = 1,
    val slug: String = "moveflow",
    val name: String = "MoveFlow",
    val logoUrl: String? = null,
    val accentColor: String = "#22C55E",
    val currency: String = "ARS",
    val planStatus: String = "active"
)

data class IntegrationItem(
    val provider: String,
    val enabled: Boolean,
    val configured: Boolean,
    val config: Map<String, String>
)

data class BookingItem(
    val id: Int,
    val customerId: Int,
    val customerName: String,
    val customerPhone: String?,
    val customerChannel: String,
    val status: String,
    val pickupAddress: String?,
    val destination: String?,
    val pickupDatetime: String?,
    val passengers: Int,
    val vehicleType: String?,
    val estimatedPrice: Double?,
    val formattedPrice: String,
    val requiresApproval: Boolean,
    val approvalReason: String?,
    val driverId: Int?,
    val driverName: String?,
    val driverVehicleModel: String?,
    val driverLicensePlate: String?,
    val driverProgress: String?,
    val recommendedDriverId: Int?,
    val recommendedDriverName: String?,
    val waMeUrl: String?,
    val driverWaMeUrl: String?,
    val createdAt: String?
)

data class ChatMessageItem(
    val id: Int,
    val customerId: Int,
    val sender: String,
    val channel: String,
    val content: String,
    val createdAt: String?
)

data class CustomerItem(
    val id: Int,
    val name: String,
    val phone: String?,
    val channel: String,
    val language: String,
    val aiPaused: Boolean,
    val waMeUrl: String?,
    val lastMessage: ChatMessageItem?
)

data class DriverItem(
    val id: Int,
    val name: String,
    val phone: String?,
    val preferredChannel: String,
    val vehicleType: String,
    val vehicleModel: String?,
    val licensePlate: String?,
    val active: Boolean
)

data class HealthInfo(
    val status: String,
    val centralEnabled: Boolean,
    val waConnected: Boolean,
    val waPhone: String?,
    val telegramConfigured: Boolean,
    val telegramBot: String?,
    val aiMode: String
)

data class AdminSettingsInfo(
    val centralEnabled: Boolean,
    val aiAutoReplyEnabled: Boolean,
    val requirePreapprovalAll: Boolean,
    val companyName: String,
    val sergioPhone: String
)

data class AppVersionInfo(
    val available: Boolean,
    val versionCode: Int,
    val versionName: String,
    val notes: String,
    val apkUrl: String
)

data class CrmCustomerItem(
    val id: Int,
    val name: String,
    val phone: String?,
    val email: String,
    val company: String,
    val tags: List<String>,
    val notes: String,
    val channel: String,
    val aiPaused: Boolean,
    val waMeUrl: String?,
    val tripsCount: Int,
    val confirmedTrips: Int,
    val totalSpent: Double,
    val formattedSpent: String,
    val avgRating: Double?
)

data class CrmTripSummary(
    val id: Int,
    val status: String,
    val pickupAddress: String?,
    val destination: String?,
    val pickupDatetime: String?,
    val passengers: Int,
    val formattedPrice: String,
    val rating: Int?
)

data class CrmCustomerDetail(
    val customer: CrmCustomerItem,
    val bookings: List<CrmTripSummary>
)

data class CrmFollowupItem(
    val bookingId: Int,
    val customerId: Int,
    val customerName: String,
    val destination: String,
    val formattedPrice: String,
    val waMeUrl: String?
)

data class CrmOverviewInfo(
    val totalCustomers: Int,
    val totalInquiries: Int,
    val confirmedTrips: Int,
    val conversionRate: Double,
    val formattedRevenue: String,
    val avgRating: Double?,
    val pendingFollowups: List<CrmFollowupItem>,
    val topCustomers: List<CrmCustomerItem>
)

data class SystemStatusInfo(
    val app: String,
    val version: String,
    val publicUrl: String,
    val diskFreeGb: Double,
    val diskTotalGb: Double,
    val dbSizeMb: Double,
    val tenantsCount: Int,
    val tenantBookings: Int,
    val tenantCustomers: Int
)

data class PricingRuleItem(
    val id: Int,
    val zoneOrService: String,
    val vehicleType: String,
    val basePrice: Double,
    val perKmExtra: Double,
    val currency: String
)

data class WaStatusInfo(
    val connected: Boolean,
    val status: String,
    val phone: String?,
    val qrDataUrl: String?
)

data class GeminiModelOption(
    val id: String,
    val displayName: String
)

data class AgentThreadItem(
    val id: Int,
    val title: String,
    val updatedAt: String?
)

data class AgentThreadsResponse(
    val geminiConfigured: Boolean,
    val geminiModel: String,
    val threads: List<AgentThreadItem>
)

data class AgentPreviewRow(
    val label: String,
    val value: String,
    val before: String? = null,
    val after: String? = null
)

data class AgentPendingActionItem(
    val id: Int,
    val toolName: String,
    val riskLevel: String,
    val summary: String,
    val status: String,
    val previewType: String,
    val previewRows: List<AgentPreviewRow>,
    val simTurn1: String? = null,
    val simTurn2: String? = null,
    val resultDetail: String? = null
)

data class AgentUiActionItem(
    val type: String,
    val label: String
)

data class AgentMessageItem(
    val id: Int,
    val threadId: Int,
    val role: String,
    val content: String,
    val toolsUsed: List<String>,
    val pendingAction: AgentPendingActionItem?,
    val uiAction: AgentUiActionItem?,
    val createdAt: String?
)

private fun JSONObject.strOrNull(key: String): String? {
    if (!has(key) || isNull(key)) return null
    val v = optString(key, "").trim()
    return v.ifEmpty { null }
}

private fun JSONObject.intOrNull(key: String): Int? =
    if (!has(key) || isNull(key)) null else optInt(key)

private fun JSONObject.doubleOrNull(key: String): Double? =
    if (!has(key) || isNull(key)) null else optDouble(key).takeIf { !it.isNaN() }

object JsonParsers {
    fun parseMessage(obj: JSONObject): ChatMessageItem = ChatMessageItem(
        id = obj.optInt("id"),
        customerId = obj.optInt("customer_id"),
        sender = obj.optString("sender", "customer"),
        channel = obj.optString("channel", "whatsapp"),
        content = obj.optString("content", ""),
        createdAt = obj.strOrNull("created_at")
    )

    fun parseCustomer(obj: JSONObject): CustomerItem = CustomerItem(
        id = obj.optInt("id"),
        name = obj.optString("name", "Cliente"),
        phone = obj.strOrNull("phone"),
        channel = obj.optString("channel", "whatsapp"),
        language = obj.optString("language", "es"),
        aiPaused = obj.optBoolean("ai_paused", false),
        waMeUrl = obj.strOrNull("wa_me_url"),
        lastMessage = obj.optJSONObject("last_message")?.let { parseMessage(it) }
    )

    fun parseBooking(obj: JSONObject): BookingItem {
        val rec = obj.optJSONObject("driver_recommendation")
        val recDriver = rec?.optJSONObject("driver")
        return BookingItem(
            id = obj.optInt("id"),
            customerId = obj.optInt("customer_id"),
            customerName = obj.optString("customer_name", "Pasajero"),
            customerPhone = obj.strOrNull("customer_phone"),
            customerChannel = obj.optString("customer_channel", "whatsapp"),
            status = obj.optString("status", "nueva"),
            pickupAddress = obj.strOrNull("pickup_address"),
            destination = obj.strOrNull("destination"),
            pickupDatetime = obj.strOrNull("pickup_datetime"),
            passengers = obj.optInt("passengers", 1).coerceAtLeast(1),
            vehicleType = obj.strOrNull("vehicle_type"),
            estimatedPrice = obj.doubleOrNull("estimated_price"),
            formattedPrice = obj.optString("formatted_price", "A cotizar"),
            requiresApproval = obj.optBoolean("requires_approval", false),
            approvalReason = obj.strOrNull("approval_reason"),
            driverId = obj.intOrNull("driver_id"),
            driverName = obj.strOrNull("driver_name"),
            driverVehicleModel = obj.strOrNull("driver_vehicle_model"),
            driverLicensePlate = obj.strOrNull("driver_license_plate"),
            driverProgress = obj.strOrNull("driver_progress"),
            recommendedDriverId = recDriver?.intOrNull("id"),
            recommendedDriverName = recDriver?.strOrNull("name"),
            waMeUrl = obj.strOrNull("wa_me_url"),
            driverWaMeUrl = obj.strOrNull("driver_wa_me_url"),
            createdAt = obj.strOrNull("created_at")
        )
    }

    fun parseDriver(obj: JSONObject): DriverItem = DriverItem(
        id = obj.optInt("id"),
        name = obj.optString("name", "Chofer"),
        phone = obj.strOrNull("phone"),
        preferredChannel = obj.optString("preferred_channel", "default"),
        vehicleType = obj.optString("vehicle_type", "auto"),
        vehicleModel = obj.strOrNull("vehicle_model"),
        licensePlate = obj.strOrNull("license_plate"),
        active = obj.optBoolean("active", true)
    )

    fun parseHealth(obj: JSONObject): HealthInfo {
        val wa = obj.optJSONObject("whatsapp_bridge")
        val tg = obj.optJSONObject("telegram")
        val ai = obj.optJSONObject("ai")
        return HealthInfo(
            status = obj.optString("status", "ok"),
            centralEnabled = obj.optBoolean("central_enabled", true),
            waConnected = wa?.optBoolean("connected", false) ?: false,
            waPhone = wa?.strOrNull("phone"),
            telegramConfigured = tg?.optBoolean("configured", false) ?: false,
            telegramBot = tg?.strOrNull("bot_username"),
            aiMode = ai?.optString("mode", "deterministic") ?: "deterministic"
        )
    }

    fun parseSettings(obj: JSONObject): AdminSettingsInfo = AdminSettingsInfo(
        centralEnabled = obj.optBoolean("central_enabled", true),
        aiAutoReplyEnabled = obj.optBoolean("ai_auto_reply_enabled", true),
        requirePreapprovalAll = obj.optBoolean("require_sergio_preapproval_all", true),
        companyName = obj.optString("company_name", "Monit Tour"),
        sergioPhone = obj.optString("sergio_phone", "")
    )

    fun parseTenant(obj: JSONObject?): TenantBranding {
        if (obj == null) return TenantBranding()
        return TenantBranding(
            id = obj.optInt("id", 1),
            slug = obj.optString("slug", "moveflow"),
            name = obj.optString("name", "MoveFlow"),
            logoUrl = obj.strOrNull("logo_url"),
            accentColor = obj.optString("accent_color", "#22C55E").ifBlank { "#22C55E" },
            currency = obj.optString("currency", "ARS"),
            planStatus = obj.optString("plan_status", "active")
        )
    }

    fun parseIntegration(obj: JSONObject): IntegrationItem {
        val cfgObj = obj.optJSONObject("config")
        val map = mutableMapOf<String, String>()
        if (cfgObj != null) {
            val keys = cfgObj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                if (!cfgObj.isNull(k)) map[k] = cfgObj.optString(k, "")
            }
        }
        return IntegrationItem(
            provider = obj.optString("provider", ""),
            enabled = obj.optBoolean("enabled", false),
            configured = obj.optBoolean("configured", false),
            config = map
        )
    }

    fun parseAppVersion(obj: JSONObject): AppVersionInfo = AppVersionInfo(
        available = obj.optBoolean("available", false),
        versionCode = obj.optInt("version_code", 0),
        versionName = obj.optString("version_name", ""),
        notes = obj.optString("notes", ""),
        apkUrl = obj.optString("apk_url", "/app/monit-tour.apk")
    )

    fun parseCrmCustomer(obj: JSONObject): CrmCustomerItem {
        val tagsArr = obj.optJSONArray("tags")
        val tags = if (tagsArr != null) List(tagsArr.length()) { tagsArr.optString(it) }.filter { it.isNotBlank() } else emptyList()
        return CrmCustomerItem(
            id = obj.optInt("id"),
            name = obj.optString("name", "Cliente"),
            phone = obj.strOrNull("phone"),
            email = obj.optString("email", ""),
            company = obj.optString("company", ""),
            tags = tags,
            notes = obj.optString("notes", ""),
            channel = obj.optString("channel", "whatsapp"),
            aiPaused = obj.optBoolean("ai_paused", false),
            waMeUrl = obj.strOrNull("wa_me_url"),
            tripsCount = obj.optInt("trips_count", 0),
            confirmedTrips = obj.optInt("confirmed_trips", 0),
            totalSpent = obj.optDouble("total_spent", 0.0),
            formattedSpent = obj.optString("formatted_spent", "$0"),
            avgRating = obj.doubleOrNull("avg_rating")
        )
    }

    fun parseCrmTrip(obj: JSONObject): CrmTripSummary = CrmTripSummary(
        id = obj.optInt("id"),
        status = obj.optString("status", ""),
        pickupAddress = obj.strOrNull("pickup_address"),
        destination = obj.strOrNull("destination"),
        pickupDatetime = obj.strOrNull("pickup_datetime"),
        passengers = obj.optInt("passengers", 1),
        formattedPrice = obj.optString("formatted_price", "A cotizar"),
        rating = obj.intOrNull("rating")
    )

    fun parseCrmDetail(obj: JSONObject): CrmCustomerDetail = CrmCustomerDetail(
        customer = parseCrmCustomer(obj.getJSONObject("customer")),
        bookings = mapArray(obj.optJSONArray("bookings"), ::parseCrmTrip)
    )

    fun parseCrmFollowup(obj: JSONObject): CrmFollowupItem = CrmFollowupItem(
        bookingId = obj.optInt("booking_id"),
        customerId = obj.optInt("customer_id"),
        customerName = obj.optString("customer_name", "Cliente"),
        destination = obj.optString("destination", "Destino"),
        formattedPrice = obj.optString("formatted_price", ""),
        waMeUrl = obj.strOrNull("wa_me_url")
    )

    fun parseCrmOverview(obj: JSONObject): CrmOverviewInfo = CrmOverviewInfo(
        totalCustomers = obj.optInt("total_customers", 0),
        totalInquiries = obj.optInt("total_inquiries", 0),
        confirmedTrips = obj.optInt("confirmed_trips", 0),
        conversionRate = obj.optDouble("conversion_rate", 0.0),
        formattedRevenue = obj.optString("formatted_revenue", "$0"),
        avgRating = obj.doubleOrNull("avg_rating"),
        pendingFollowups = mapArray(obj.optJSONArray("pending_followups"), ::parseCrmFollowup),
        topCustomers = mapArray(obj.optJSONArray("top_customers"), ::parseCrmCustomer)
    )

    fun parseSystemStatus(obj: JSONObject): SystemStatusInfo = SystemStatusInfo(
        app = obj.optString("app", "MoveFlow"),
        version = obj.optString("version", "1.3.0"),
        publicUrl = obj.optString("public_url", ""),
        diskFreeGb = obj.optDouble("disk_free_gb", 0.0),
        diskTotalGb = obj.optDouble("disk_total_gb", 0.0),
        dbSizeMb = obj.optDouble("db_size_mb", 0.0),
        tenantsCount = obj.optInt("tenants_count", 1),
        tenantBookings = obj.optInt("tenant_bookings", 0),
        tenantCustomers = obj.optInt("tenant_customers", 0)
    )

    fun parsePricingRule(obj: JSONObject): PricingRuleItem = PricingRuleItem(
        id = obj.optInt("id"),
        zoneOrService = obj.optString("zone_or_service", ""),
        vehicleType = obj.optString("vehicle_type", "auto"),
        basePrice = obj.optDouble("base_price", 0.0),
        perKmExtra = obj.optDouble("per_km_extra", 0.0),
        currency = obj.optString("currency", "ARS")
    )

    fun parseWaStatus(obj: JSONObject): WaStatusInfo = WaStatusInfo(
        connected = obj.optBoolean("connected", false),
        status = obj.optString("status", "disconnected"),
        phone = obj.strOrNull("phone"),
        qrDataUrl = obj.strOrNull("qr_data_url")
    )

    fun parseGeminiModel(obj: JSONObject): GeminiModelOption = GeminiModelOption(
        id = obj.optString("id", ""),
        displayName = obj.optString("display_name", obj.optString("id", ""))
    )

    fun parseAgentThread(obj: JSONObject): AgentThreadItem = AgentThreadItem(
        id = obj.optInt("id"),
        title = obj.optString("title", "Nueva charla"),
        updatedAt = obj.strOrNull("updated_at")
    )

    fun parseAgentPendingAction(obj: JSONObject?): AgentPendingActionItem? {
        if (obj == null) return null
        val prev = obj.optJSONObject("preview")
        val prevType = prev?.optString("type", "kv") ?: "kv"
        val rowsArr = prev?.optJSONArray("rows")
        val rows = if (rowsArr != null) {
            List(rowsArr.length()) { idx ->
                val r = rowsArr.getJSONObject(idx)
                AgentPreviewRow(
                    label = r.optString("label", ""),
                    value = r.optString("value", ""),
                    before = r.strOrNull("before"),
                    after = r.strOrNull("after")
                )
            }
        } else emptyList()
        val resObj = obj.optJSONObject("result")
        return AgentPendingActionItem(
            id = obj.optInt("id"),
            toolName = obj.optString("tool_name", ""),
            riskLevel = obj.optString("risk_level", "write"),
            summary = obj.optString("summary", ""),
            status = obj.optString("status", "pending"),
            previewType = prevType,
            previewRows = rows,
            simTurn1 = prev?.strOrNull("turn_1_bot"),
            simTurn2 = prev?.strOrNull("turn_2_bot"),
            resultDetail = resObj?.strOrNull("detail")
        )
    }

    fun parseAgentMessage(obj: JSONObject): AgentMessageItem {
        val toolsArr = obj.optJSONArray("tools_used")
        val tools = if (toolsArr != null) {
            List(toolsArr.length()) { idx -> toolsArr.optString(idx, "") }.filter { it.isNotBlank() }
        } else emptyList()
        val uiObj = obj.optJSONObject("ui_action")
        val uiAction = uiObj?.let {
            AgentUiActionItem(
                type = it.optString("type", "server_setup"),
                label = it.optString("label", "Abrir pantalla")
            )
        }
        return AgentMessageItem(
            id = obj.optInt("id"),
            threadId = obj.optInt("thread_id"),
            role = obj.optString("role", "assistant"),
            content = obj.optString("content", ""),
            toolsUsed = tools,
            pendingAction = parseAgentPendingAction(obj.optJSONObject("pending_action")),
            uiAction = uiAction,
            createdAt = obj.strOrNull("created_at")
        )
    }

    fun <T> mapArray(arr: JSONArray?, mapper: (JSONObject) -> T): List<T> {
        if (arr == null) return emptyList()
        return List(arr.length()) { idx -> mapper(arr.getJSONObject(idx)) }
    }
}
