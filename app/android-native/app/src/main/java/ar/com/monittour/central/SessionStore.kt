package ar.com.monittour.central

import android.content.Context

class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("monit_tour_session", Context.MODE_PRIVATE)

    var token: String
        get() = prefs.getString("token", "") ?: ""
        set(value) { prefs.edit().putString("token", value).apply() }

    var email: String
        get() = prefs.getString("email", "sergio@monit-tour.com.ar") ?: "sergio@monit-tour.com.ar"
        set(value) { prefs.edit().putString("email", value).apply() }

    var darkMode: Boolean
        get() = prefs.getBoolean("dark_mode", true)
        set(value) { prefs.edit().putBoolean("dark_mode", value).apply() }

    var bgNotifyEnabled: Boolean
        get() = prefs.getBoolean("bg_notify_enabled", true)
        set(value) { prefs.edit().putBoolean("bg_notify_enabled", value).apply() }

    fun clearSession() {
        prefs.edit().remove("token").apply()
    }
}
