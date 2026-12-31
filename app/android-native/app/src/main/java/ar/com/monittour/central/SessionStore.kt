package ar.com.monittour.central

import android.content.Context

class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("moveflow_session", Context.MODE_PRIVATE)

    var token: String
        get() = prefs.getString("token", "") ?: ""
        set(value) { prefs.edit().putString("token", value).apply() }

    var serverUrl: String
        get() = (prefs.getString("server_url", null) ?: BuildConfig.API_BASE_URL).trim().trimEnd('/')
        set(value) {
            val clean = value.trim().trimEnd('/').ifBlank { BuildConfig.API_BASE_URL }
            prefs.edit().putString("server_url", clean).apply()
        }

    var email: String
        get() = prefs.getString("email", "") ?: ""
        set(value) { prefs.edit().putString("email", value).apply() }

    var darkMode: Boolean
        get() = prefs.getBoolean("dark_mode", true)
        set(value) { prefs.edit().putBoolean("dark_mode", value).apply() }

    var bgNotifyEnabled: Boolean
        get() = prefs.getBoolean("bg_notify_enabled", true)
        set(value) { prefs.edit().putBoolean("bg_notify_enabled", value).apply() }

    var biometricAppLock: Boolean
        get() = prefs.getBoolean("biometric_app_lock", false)
        set(value) { prefs.edit().putBoolean("biometric_app_lock", value).apply() }

    var biometricConfirmActions: Boolean
        get() = prefs.getBoolean("biometric_confirm_actions", false)
        set(value) { prefs.edit().putBoolean("biometric_confirm_actions", value).apply() }

    var tenantName: String
        get() = prefs.getString("tenant_name", "MoveFlow") ?: "MoveFlow"
        set(value) { prefs.edit().putString("tenant_name", value).apply() }

    var tenantAccent: String
        get() = prefs.getString("tenant_accent", "#22C55E") ?: "#22C55E"
        set(value) { prefs.edit().putString("tenant_accent", value).apply() }

    var tenantLogoUrl: String?
        get() = prefs.getString("tenant_logo_url", null)
        set(value) { prefs.edit().putString("tenant_logo_url", value).apply() }

    var tenantId: Int
        get() = prefs.getInt("tenant_id", 1)
        set(value) { prefs.edit().putInt("tenant_id", value).apply() }

    fun saveBranding(b: TenantBranding) {
        prefs.edit()
            .putInt("tenant_id", b.id)
            .putString("tenant_name", b.name)
            .putString("tenant_accent", b.accentColor)
            .putString("tenant_logo_url", b.logoUrl)
            .apply()
    }

    fun loadCachedBranding(): TenantBranding = TenantBranding(
        id = tenantId,
        name = tenantName,
        logoUrl = tenantLogoUrl,
        accentColor = tenantAccent
    )

    fun clearSession() {
        prefs.edit()
            .remove("token")
            .remove("tenant_name")
            .remove("tenant_accent")
            .remove("tenant_logo_url")
            .remove("tenant_id")
            .apply()
    }
}
