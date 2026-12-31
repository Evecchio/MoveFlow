(() => {
  const state = {
    token: localStorage.getItem("monit_admin_token") || "",
    theme: localStorage.getItem("monit_theme") || (window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"),
    styleMode: localStorage.getItem("monit_style_mode") || "action", // "action" (Vista C) | "command" (Vista A)
    mobileStageFilter: "action_needed",
    bookings: [],
    customers: [],
    pricing: [],
    drivers: [],
    activeCustomerId: null,
    pendingApproveBookingId: null,
    pendingDispatchBookingId: null,
    settings: {
      company_name: "Monit Tour",
      sergio_phone: "",
      driver_dispatch_channel: "whatsapp",
      require_sergio_preapproval_all: true,
      driver_accept_timeout_minutes: 15,
      special_trip_km_threshold: 50,
      night_surcharge_start: 22,
      night_surcharge_end: 6,
      google_reviews_url: "",
    },
    ws: null,
    qrTimer: null,
    healthInFlight: false,
    deferredInstallPrompt: null,
  };

  const $ = (id) => document.getElementById(id);

  // =========================================================================
  // Theme (Oscuro / Claro) & Vista (C / A)
  // =========================================================================
  function applyAppearance() {
    document.documentElement.setAttribute("data-theme", state.theme);
    document.documentElement.setAttribute("data-style", state.styleMode);
    localStorage.setItem("monit_theme", state.theme);
    localStorage.setItem("monit_style_mode", state.styleMode);

    const metaTheme = $("meta-theme-color");
    if (metaTheme) metaTheme.setAttribute("content", state.theme === "light" ? "#ffffff" : "#0b1120");

    if ($("svg-sun")) $("svg-sun").hidden = state.theme !== "dark";
    if ($("svg-moon")) $("svg-moon").hidden = state.theme === "dark";
    if ($("style-label")) $("style-label").textContent = state.styleMode === "action" ? "C" : "A";

    document.querySelectorAll("[data-set-theme]").forEach((b) => {
      b.classList.toggle("active", b.dataset.setTheme === state.theme);
    });
    document.querySelectorAll("[data-set-style]").forEach((b) => {
      b.classList.toggle("active", b.dataset.setStyle === state.styleMode);
    });
  }

  applyAppearance();

  $("btn-theme-toggle")?.addEventListener("click", () => {
    state.theme = state.theme === "dark" ? "light" : "dark";
    applyAppearance();
  });
  $("btn-style-toggle")?.addEventListener("click", () => {
    state.styleMode = state.styleMode === "action" ? "command" : "action";
    applyAppearance();
    toast(state.styleMode === "action" ? "Vista C (KPIs) activada" : "Vista A (Compacta) activada");
  });
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.theme = btn.dataset.setTheme;
      applyAppearance();
    });
  });
  document.querySelectorAll("[data-set-style]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.styleMode = btn.dataset.setStyle;
      applyAppearance();
    });
  });

  // =========================================================================
  // PWA Service Worker + Install Prompt (Android + iOS)
  // =========================================================================
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredInstallPrompt = e;
    if (!isStandalone && !isAndroidApp && !localStorage.getItem("monit_install_dismissed") && !$("install-banner").dataset.mode) {
      $("install-banner").hidden = false;
    }
  });

  function checkIOSInstallBanner() {
    if (isIOS && !isStandalone && !localStorage.getItem("monit_install_dismissed")) {
      $("install-banner-desc").textContent = "En iPhone (Safari): tocá Compartir (↑) → 'Agregar a pantalla de inicio'.";
      $("btn-install-pwa").textContent = "Ver pasos";
      $("install-banner").hidden = false;
    }
  }

  // =========================================================================
  // App Android nativa (TWA, sin Google Play): deteccion + aviso de version
  // La TWA abre /?app=android&v=<versionCode>; sessionStorage evita confundir
  // la app con Chrome comun (ambos comparten localStorage del mismo dominio).
  // =========================================================================
  const isAndroid = /android/i.test(navigator.userAgent);
  (() => {
    const params = new URLSearchParams(location.search);
    if (params.get("app") === "android") {
      sessionStorage.setItem("monit_android_app_v", params.get("v") || "1");
      history.replaceState(null, "", location.pathname + location.hash);
    } else if (document.referrer.startsWith("android-app://") && !sessionStorage.getItem("monit_android_app_v")) {
      sessionStorage.setItem("monit_android_app_v", "1");
    }
  })();
  const androidAppVersion = parseInt(sessionStorage.getItem("monit_android_app_v") || "0", 10) || 0;
  const isAndroidApp = androidAppVersion > 0;
  if (isAndroidApp) document.documentElement.classList.add("is-android-app");

  async function checkAndroidAppBanner() {
    if (!isAndroid) return;
    let info;
    try {
      const resp = await fetch("/api/app/version", { cache: "no-store" });
      info = await resp.json();
    } catch {
      return;
    }
    if (!info || !info.available) return;
    const banner = $("install-banner");
    const btn = $("btn-install-pwa");
    if (!banner || !btn) return;

    if (isAndroidApp) {
      const dismissedFor = localStorage.getItem("monit_update_dismissed");
      if (info.version_code > androidAppVersion && dismissedFor !== String(info.version_code)) {
        banner.querySelector("strong").textContent = `Nueva versión de la app (${info.version_name})`;
        $("install-banner-desc").textContent = info.notes || "Descargala e instalala encima de la actual. No se pierden datos.";
        btn.textContent = "Actualizar";
        btn.dataset.apkUrl = info.apk_url;
        banner.dataset.mode = "update";
        banner.dataset.versionCode = String(info.version_code);
        banner.hidden = false;
      }
      return;
    }

    if (!isStandalone && !localStorage.getItem("monit_install_dismissed")) {
      banner.querySelector("strong").textContent = "Instalá la app de Monit Tour";
      $("install-banner-desc").textContent = "App Android con notificaciones, sin pasar por Google Play.";
      btn.textContent = "Descargar App";
      btn.dataset.apkUrl = "/app";
      banner.dataset.mode = "apk";
      banner.hidden = false;
    }
  }

  $("btn-install-pwa")?.addEventListener("click", async () => {
    const apkUrl = $("btn-install-pwa").dataset.apkUrl;
    if (apkUrl) {
      window.location.href = apkUrl;
      return;
    }
    if (state.deferredInstallPrompt) {
      state.deferredInstallPrompt.prompt();
      const { outcome } = await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      if (outcome === "accepted") $("install-banner").hidden = true;
    } else if (isIOS) {
      toast("En Safari tocá Compartir (↑) y elegí 'Agregar a pantalla de inicio'.");
    } else {
      toast("Tocá el menú de Chrome (⋮) → 'Instalar aplicación'.");
    }
  });

  $("btn-dismiss-install")?.addEventListener("click", () => {
    const banner = $("install-banner");
    banner.hidden = true;
    if (banner.dataset.mode === "update") {
      localStorage.setItem("monit_update_dismissed", banner.dataset.versionCode || "");
    } else {
      localStorage.setItem("monit_install_dismissed", "1");
    }
  });

  // =========================================================================
  // Web Push Notifications
  // =========================================================================
  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    const raw = atob(base64);
    const arr = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; ++i) arr[i] = raw.charCodeAt(i);
    return arr;
  }

  async function subscribePush() {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      toast("Requiere HTTPS o abrir desde la app instalada.", "warn");
      return;
    }
    try {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        toast("Permiso de notificaciones denegado.", "warn");
        return;
      }
      const reg = await navigator.serviceWorker.ready;
      const { public_key } = await api("/api/push/public-key");
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(public_key),
      });
      const json = sub.toJSON();
      await api("/api/push/subscribe", {
        method: "POST",
        body: JSON.stringify({ endpoint: json.endpoint, keys: json.keys, user_agent: navigator.userAgent }),
      });
      $("btn-push-header")?.classList.add("active");
      if ($("push-status-text")) $("push-status-text").textContent = "Activas en este dispositivo.";
      toast("Notificaciones Push activadas.");
    } catch (err) {
      toast(`No se pudo activar Push: ${err.message}`, "err");
    }
  }

  $("btn-push-header")?.addEventListener("click", subscribePush);
  $("btn-enable-push")?.addEventListener("click", subscribePush);
  $("btn-test-push")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/push/test", { method: "POST" });
      toast(res.sent > 0 ? `Aviso enviado (${res.sent} dispositivo/s).` : "Primero tocá 'Activar' en este dispositivo.", res.sent > 0 ? "ok" : "warn");
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // =========================================================================
  // Helpers & API
  // =========================================================================
  function toast(text, variant = "ok") {
    const el = document.createElement("div");
    el.className = `toast ${variant === "warn" ? "warn" : variant === "err" ? "err" : ""}`;
    el.textContent = text;
    $("toast-bar").appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const resp = await fetch(path, { ...options, headers });
    if (resp.status === 401 && path !== "/api/auth/login") {
      logout();
      throw new Error("Sesión expirada");
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || data.error || `Error ${resp.status}`);
    return data;
  }

  function formatMoney(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return "A confirmar";
    return "$" + Number(n).toLocaleString("es-AR", { maximumFractionDigits: 0 });
  }

  function formatHour(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit", hour12: false });
    } catch {
      return "";
    }
  }

  function initials(name) {
    const parts = (name || "MT").trim().split(/\s+/);
    return ((parts[0]?.[0] || "") + (parts[1]?.[0] || parts[0]?.[1] || "")).toUpperCase() || "MT";
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function channelBadgeInfo(ch) {
    const norm = String(ch || "web").toLowerCase();
    if (norm === "whatsapp") return { short: "WA", full: "WhatsApp", cls: "badge-green" };
    if (norm === "telegram") return { short: "TG", full: "Telegram", cls: "badge-blue" };
    return { short: "WEB", full: "Web", cls: "badge-muted" };
  }

  function formatDispatchToast(res) {
    const name = res?.driver?.name || "el chofer";
    const channels = [];
    if (res?.whatsapp_sent) channels.push("WhatsApp");
    if (res?.telegram_sent) channels.push("Telegram");
    const via = channels.length ? ` por ${channels.join(" + ")}` : " (registrado en panel)";
    return `Ficha enviada a ${name}${via}.`;
  }

  // =========================================================================
  // Navigation
  // =========================================================================
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const bottomNavBtns = Array.from(document.querySelectorAll(".bnav-item"));

  function selectTab(tab) {
    if (!tab) return;
    for (const t of tabs) {
      const active = t === tab;
      t.setAttribute("aria-selected", String(active));
      const panel = $(t.dataset.panel);
      if (panel) panel.hidden = !active;
    }
    bottomNavBtns.forEach((b) => b.classList.toggle("active", b.dataset.targetTab === tab.id));
    $("btn-open-settings")?.classList.toggle("active", tab.id === "tab-settings");
    if (tab.id === "tab-settings") refreshWhatsAppAndHealth();
    if (tab.id === "tab-metrics") loadMetrics();
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  tabs.forEach((tab) => tab.addEventListener("click", () => selectTab(tab)));
  bottomNavBtns.forEach((b) => b.addEventListener("click", () => selectTab($(b.dataset.targetTab))));
  $("btn-open-settings")?.addEventListener("click", () => selectTab($("tab-settings")));

  // =========================================================================
  // Auth & WebSocket
  // =========================================================================
  function showCRM() {
    $("login-view").hidden = true;
    $("crm-shell").hidden = false;
    checkIOSInstallBanner();
    checkAndroidAppBanner();
    loadAll();
    connectAdminWS();
    if (state.qrTimer) clearInterval(state.qrTimer);
    state.qrTimer = setInterval(() => {
      if (!document.hidden) {
        loadBookings();
        refreshWhatsAppAndHealth();
      }
    }, 15000);
  }

  let lastResumeSync = 0;
  function syncOnResume() {
    if (!state.token || document.hidden) return;
    const now = Date.now();
    if (now - lastResumeSync < 1500) return;
    lastResumeSync = now;
    loadBookings();
    loadCustomers();
    if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
      connectAdminWS();
    }
  }
  document.addEventListener("visibilitychange", syncOnResume);
  window.addEventListener("focus", syncOnResume);

  function logout() {
    state.token = "";
    localStorage.removeItem("monit_admin_token");
    if (state.ws) state.ws.close();
    if (state.qrTimer) clearInterval(state.qrTimer);
    $("crm-shell").hidden = true;
    $("login-view").hidden = false;
  }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    const btn = $("login-submit");
    btn.disabled = true;
    try {
      const data = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("login-email").value.trim(),
          password: $("login-password").value,
        }),
      });
      state.token = data.access_token;
      localStorage.setItem("monit_admin_token", state.token);
      showCRM();
    } catch (err) {
      $("login-error").textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  $("btn-logout")?.addEventListener("click", logout);
  $("btn-logout-mobile")?.addEventListener("click", logout);
  $("btn-refresh")?.addEventListener("click", loadAll);

  function connectAdminWS() {
    if (state.ws) {
      state.ws.onclose = null;
      state.ws.close();
    }
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/admin?token=${encodeURIComponent(state.token)}`);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "alert") {
          toast(`${msg.title}: ${msg.detail}`, msg.level === "error" ? "err" : msg.level === "warn" ? "warn" : "ok");
        }
        if (msg.type === "booking_updated") loadBookings();
        if (msg.type === "message" || msg.type === "customer_updated") {
          loadCustomers();
          if (state.activeCustomerId && msg.customer_id === state.activeCustomerId) {
            loadMessages(state.activeCustomerId);
          }
        }
        if (msg.type === "pricing_updated") loadPricing();
        if (msg.type === "settings_updated") loadSettings();
        if (msg.type === "drivers_updated") loadDrivers();
      } catch {}
    };
    ws.onclose = () => {
      if (state.token && state.ws === ws) setTimeout(connectAdminWS, 4000);
    };
    state.ws = ws;
  }

  async function loadAll() {
    await Promise.allSettled([
      loadSettings(),
      loadBookings(),
      loadCustomers(),
      loadPricing(),
      loadDrivers(),
      loadMetrics(),
      refreshWhatsAppAndHealth(),
    ]);
  }

  // =========================================================================
  // Settings
  // =========================================================================
  async function loadSettings() {
    try {
      const s = await api("/api/admin/settings");
      state.settings = { ...state.settings, ...s };
      if ($("brand-title")) {
        const shortName = (s.company_name || "Monit Tour").split("—")[0].trim();
        $("brand-title").textContent = shortName || "Monit Tour";
      }
      const badge = $("mode-badge");
      const btn = $("btn-toggle-mode");
      if (s.require_sergio_preapproval_all) {
        badge.className = "badge badge-amber";
        badge.textContent = "Doble Control";
        btn.textContent = "Pasar a Híbrido 24/7";
      } else {
        badge.className = "badge badge-green";
        badge.textContent = "Híbrido 24/7";
        btn.textContent = "Pasar a Doble Control";
      }
      if ($("set-company")) $("set-company").value = s.company_name || "Monit Tour";
      if ($("set-inbound-channel")) $("set-inbound-channel").value = s.inbound_channel || "whatsapp";
      if ($("set-inbound-filter-mode")) $("set-inbound-filter-mode").value = s.inbound_filter_mode || "todos";
      if ($("set-inbound-keywords")) $("set-inbound-keywords").value = s.inbound_filter_keywords || "";
      if ($("set-inbound-allowed")) $("set-inbound-allowed").value = s.inbound_allowed_contacts || "";
      if ($("set-owner-channel")) $("set-owner-channel").value = s.owner_notify_channel || "solo_app";
      if ($("set-sergio-phone")) $("set-sergio-phone").value = s.sergio_phone || "";
      if ($("set-sergio-tg")) $("set-sergio-tg").value = s.sergio_telegram_chat_id || "";
      if ($("set-tg-group-enabled")) $("set-tg-group-enabled").checked = Boolean(s.telegram_group_enabled);
      if ($("set-tg-group-id")) $("set-tg-group-id").value = s.telegram_group_id || "";
      if ($("set-dispatch-channel")) $("set-dispatch-channel").value = s.driver_dispatch_channel || "whatsapp";
      if ($("set-special-km")) $("set-special-km").value = s.special_trip_km_threshold ?? 50;
      if ($("set-driver-timeout")) $("set-driver-timeout").value = s.driver_accept_timeout_minutes ?? 15;
      if ($("set-night-start")) $("set-night-start").value = s.night_surcharge_start ?? 22;
      if ($("set-night-end")) $("set-night-end").value = s.night_surcharge_end ?? 6;
      if ($("set-google-url")) $("set-google-url").value = s.google_reviews_url || "";
      if ($("set-preapproval-all")) $("set-preapproval-all").checked = Boolean(s.require_sergio_preapproval_all);
      if ($("set-gemini-model")) $("set-gemini-model").value = s.gemini_model || "gemini-2.5-flash";
      if ($("set-gemini-key")) {
        $("set-gemini-key").placeholder = s.has_gemini_api_key
          ? `Configurada (${s.gemini_api_key_hint || "••••"}) — pegá otra para reemplazar`
          : "Pegá tu AIza... para activar el LLM";
      }
      renderCentralUI(s);
      renderGlobalAiUI(s);
    } catch {}
  }

  function renderCentralUI(s) {
    const on = s.central_enabled !== false;
    document.querySelectorAll("[data-set-central]").forEach((btn) => {
      btn.classList.toggle("active", (btn.dataset.setCentral === "on") === on);
    });
    const b = $("central-status-badge");
    const h = $("central-status-hint");
    if (b) {
      b.className = `badge ${on ? "badge-green" : "badge-amber"}`;
      b.textContent = on ? "Central Activa" : "Central Apagada";
    }
    if (h) {
      h.textContent = on
        ? "Encendida: procesa clientes, reservas y alertas normalmente."
        : "Apagada: WhatsApp y Telegram funcionan libres como chat personal sin pasar por la Central.";
    }
  }

  document.querySelectorAll("[data-set-central]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const next = btn.dataset.setCentral === "on";
      try {
        const updated = await api("/api/admin/settings", {
          method: "PUT",
          body: JSON.stringify({ central_enabled: next }),
        });
        state.settings = { ...state.settings, ...updated };
        renderCentralUI(state.settings);
        toast(next ? "Central Operativa ENCENDIDA." : "Central APAGADA: chats libres en modo personal.", next ? "ok" : "warn");
        refreshWhatsAppAndHealth();
      } catch (err) {
        toast(err.message, "err");
      }
    });
  });

  function renderGlobalAiUI(s) {
    const enabled = s.ai_auto_reply_enabled !== false;
    document.querySelectorAll("[data-set-ai]").forEach((btn) => {
      btn.classList.toggle("active", (btn.dataset.setAi === "on") === enabled);
    });
    const badgeInbox = $("global-ai-badge");
    const btnInbox = $("btn-toggle-global-ai");
    if (badgeInbox) {
      badgeInbox.className = `badge ${enabled ? "badge-green" : "badge-amber"}`;
      badgeInbox.textContent = enabled ? "IA Activa" : "IA Pausada (Manual)";
    }
    if (btnInbox) {
      btnInbox.className = `btn btn-sm ${enabled ? "btn-amber" : "btn-primary"}`;
      btnInbox.textContent = enabled ? "Pausar IA" : "Activar IA";
    }
    const engBadge = $("ai-engine-badge");
    if (engBadge) {
      if (!enabled) {
        engBadge.className = "badge badge-amber";
        engBadge.textContent = "IA Pausada";
      } else if (s.has_gemini_api_key) {
        engBadge.className = "badge badge-green";
        engBadge.textContent = `Gemini (${s.gemini_model || "2.5-flash"})`;
      } else {
        engBadge.className = "badge badge-amber";
        engBadge.textContent = "Sin API Key (Reglas)";
      }
    }
  }

  async function setGlobalAiEnabled(next) {
    try {
      const updated = await api("/api/admin/settings", {
        method: "PUT",
        body: JSON.stringify({ ai_auto_reply_enabled: next }),
      });
      state.settings = { ...state.settings, ...updated };
      renderGlobalAiUI(state.settings);
      toast(next ? "IA automática activada para clientes." : "IA pausada: modo atención manual activado.", next ? "ok" : "warn");
      refreshWhatsAppAndHealth();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  document.querySelectorAll("[data-set-ai]").forEach((btn) => {
    btn.addEventListener("click", () => setGlobalAiEnabled(btn.dataset.setAi === "on"));
  });

  $("btn-toggle-global-ai")?.addEventListener("click", () => {
    setGlobalAiEnabled(!(state.settings.ai_auto_reply_enabled !== false));
  });

  $("ai-settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const payload = { gemini_model: $("set-gemini-model").value };
      const keyVal = $("set-gemini-key").value.trim();
      if (keyVal) payload.gemini_api_key = keyVal;
      await api("/api/admin/settings", { method: "PUT", body: JSON.stringify(payload) });
      $("set-gemini-key").value = "";
      toast("Configuración de IA guardada.");
      await loadSettings();
      refreshWhatsAppAndHealth();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("btn-test-ai")?.addEventListener("click", async () => {
    const btn = $("btn-test-ai");
    const out = $("ai-test-output");
    btn.disabled = true;
    btn.textContent = "Probando...";
    out.hidden = false;
    out.textContent = "Ejecutando prueba contra el motor de IA...";
    try {
      const res = await api("/api/admin/ai/test", { method: "POST", body: JSON.stringify({}) });
      out.textContent = JSON.stringify(res, null, 2);
      toast(
        res.ok ? `LLM ${res.model} respondió OK en ${res.latency_ms} ms` : (res.error || "Usando reglas locales"),
        res.ok ? "ok" : "warn"
      );
      refreshWhatsAppAndHealth();
    } catch (err) {
      out.textContent = `Error: ${err.message}`;
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Probar LLM ahora";
    }
  });

  $("btn-toggle-mode").addEventListener("click", async () => {
    const next = !state.settings.require_sergio_preapproval_all;
    try {
      await api("/api/admin/settings", {
        method: "PUT",
        body: JSON.stringify({ require_sergio_preapproval_all: next }),
      });
      toast(next ? "Doble Control activado" : "Modo Híbrido 24/7 activado");
      loadSettings();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("org-settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/admin/settings", {
        method: "PUT",
        body: JSON.stringify({
          company_name: $("set-company").value.trim(),
          inbound_channel: $("set-inbound-channel").value,
          inbound_filter_mode: $("set-inbound-filter-mode").value,
          inbound_filter_keywords: $("set-inbound-keywords").value.trim(),
          inbound_allowed_contacts: $("set-inbound-allowed").value.trim(),
          owner_notify_channel: $("set-owner-channel").value,
          sergio_phone: $("set-sergio-phone").value.trim(),
          sergio_telegram_chat_id: $("set-sergio-tg").value.trim(),
          telegram_group_enabled: $("set-tg-group-enabled").checked,
          telegram_group_id: $("set-tg-group-id").value.trim(),
          driver_dispatch_channel: $("set-dispatch-channel").value,
          special_trip_km_threshold: Number($("set-special-km").value || 50),
          driver_accept_timeout_minutes: Number($("set-driver-timeout").value || 15),
          night_surcharge_start: Number($("set-night-start").value || 22),
          night_surcharge_end: Number($("set-night-end").value || 6),
          google_reviews_url: $("set-google-url").value.trim(),
          require_sergio_preapproval_all: $("set-preapproval-all").checked,
        }),
      });
      toast("Configuración guardada.");
      loadSettings();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: $("pw-current").value, new_password: $("pw-new").value }),
      });
      $("pw-current").value = "";
      $("pw-new").value = "";
      toast("Contraseña actualizada.");
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // =========================================================================
  // 1. Operations Feed (Mobile) & Kanban (Desktop)
  // =========================================================================
  const COLUMNS = [
    { key: "nueva_consulta", label: "Nueva consulta", short: "Consultas" },
    { key: "esperando_aprobacion", label: "1ª Aprobación", short: "1ª Aprob." },
    { key: "presupuesto_enviado", label: "Presupuesto enviado", short: "Presup." },
    { key: "pendiente_despacho", label: "Despachar", short: "Despachar" },
    { key: "esperando_chofer", label: "Esperando chofer", short: "Chofer" },
    { key: "en_curso", label: "En curso", short: "En curso" },
    { key: "finalizada", label: "Finalizada", short: "Finalizadas" },
  ];

  async function loadBookings() {
    const data = await api("/api/admin/bookings");
    state.bookings = data.bookings || [];
    renderKanban();
    renderSimBookingSelect();
  }

  function isActionNeeded(b) {
    return ["esperando_aprobacion", "pendiente_despacho", "confirmada", "esperando_chofer"].includes(b.status);
  }

  function updateLiveKPIs() {
    const pending = state.bookings.filter(isActionNeeded).length;
    const active = state.bookings.filter((b) => b.status === "en_curso").length;
    const revenue = state.bookings
      .filter((b) => ["pendiente_despacho", "confirmada", "esperando_chofer", "en_curso", "finalizada"].includes(b.status))
      .reduce((acc, b) => acc + (Number(b.estimated_price) || 0), 0);

    if ($("kpi-live-pending")) $("kpi-live-pending").textContent = String(pending);
    if ($("kpi-live-active")) $("kpi-live-active").textContent = String(active);
    if ($("kpi-live-revenue")) $("kpi-live-revenue").textContent = formatMoney(revenue);

    const badge = $("count-approvals");
    const bBadge = $("bnav-badge");
    if (badge) { badge.textContent = String(pending); badge.hidden = pending === 0; }
    if (bBadge) { bBadge.textContent = String(pending); bBadge.hidden = pending === 0; }
  }

  function renderMobileChips() {
    const wrap = $("mobile-stage-chips");
    if (!wrap) return;
    wrap.replaceChildren();
    const actionCount = state.bookings.filter(isActionNeeded).length;
    const chips = [
      { key: "action_needed", label: `Acción (${actionCount})` },
      ...COLUMNS.map((c) => {
        const cnt = state.bookings.filter((b) =>
          c.key === "pendiente_despacho"
            ? b.status === "pendiente_despacho" || b.status === "confirmada"
            : b.status === c.key
        ).length;
        return { key: c.key, label: `${c.short} (${cnt})` };
      }),
    ];

    for (const ch of chips) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `stage-chip${state.mobileStageFilter === ch.key ? " active" : ""}`;
      btn.textContent = ch.label;
      btn.addEventListener("click", () => {
        state.mobileStageFilter = ch.key;
        renderKanban();
      });
      wrap.appendChild(btn);
    }
  }

  function renderKanban() {
    updateLiveKPIs();
    renderMobileChips();

    const board = $("kanban-board");
    board.replaceChildren();
    const isMobile = window.innerWidth <= 900;

    if (isMobile) {
      const filtered = state.mobileStageFilter === "action_needed"
        ? state.bookings.filter(isActionNeeded)
        : state.bookings.filter((b) =>
            state.mobileStageFilter === "pendiente_despacho"
              ? b.status === "pendiente_despacho" || b.status === "confirmada"
              : b.status === state.mobileStageFilter
          );

      if (filtered.length === 0) {
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.innerHTML = `
          <div class="empty-ico" aria-hidden="true">
            <svg class="ico" style="width:24px;height:24px;" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
          </div>
          <strong>Todo al día</strong>
          <span class="hint">No hay traslados pendientes en esta etapa.</span>
        `;
        board.appendChild(empty);
        return;
      }
      for (const b of filtered) {
        board.appendChild(buildBookingCard(b, true));
      }
      return;
    }

    for (const col of COLUMNS) {
      const items = state.bookings.filter((b) =>
        col.key === "pendiente_despacho"
          ? b.status === "pendiente_despacho" || b.status === "confirmada"
          : b.status === col.key
      );
      const colEl = document.createElement("div");
      colEl.className = "kanban-col";

      const head = document.createElement("div");
      head.className = "kanban-col-head";
      head.innerHTML = `<span>${escapeHtml(col.label)}</span><span class="badge badge-muted tabular">${items.length}</span>`;
      colEl.appendChild(head);

      if (items.length === 0) {
        const empty = document.createElement("p");
        empty.className = "hint";
        empty.textContent = "Sin traslados.";
        colEl.appendChild(empty);
      }

      for (const b of items) colEl.appendChild(buildBookingCard(b, false));
      board.appendChild(colEl);
    }
  }

  window.addEventListener("resize", () => {
    if (!$("crm-shell").hidden) renderKanban();
  });

  function buildMobilizationTimeline(b) {
    const stages = [
      { key: "asignado", label: "Aceptó", ts: b.driver_accepted_at },
      { key: "en_camino", label: "En camino", ts: b.en_camino_at },
      { key: "en_puerta", label: "En puerta", ts: b.arrived_pickup_at },
      { key: "pasajero_a_bordo", label: "A bordo", ts: b.on_board_at },
    ];
    const order = ["asignado", "en_camino", "en_puerta", "pasajero_a_bordo", "finalizado"];
    const curIdx = Math.max(0, order.indexOf(b.driver_progress || "asignado"));

    const wrap = document.createElement("div");
    wrap.className = "mob-timeline";
    stages.forEach((st, idx) => {
      const el = document.createElement("button");
      el.type = "button";
      const cls = idx < curIdx || st.ts ? "done" : idx === curIdx ? "current" : "";
      el.className = `mob-step ${cls}`;
      el.style.cssText = "background:none;border:none;cursor:pointer;padding:4px 2px;font:inherit;color:inherit;";
      el.title = `Tocá para marcar o volver a "${st.label}"`;
      el.innerHTML = `<span class="mob-dot"></span><span>${st.label}</span><span class="mob-time">${formatHour(st.ts) || "—"}</span>`;
      el.addEventListener("click", async () => {
        if (st.key === (b.driver_progress || "asignado")) return;
        try {
          await api(`/api/admin/bookings/${b.id}/driver-progress`, {
            method: "POST",
            body: JSON.stringify({ stage: st.key }),
          });
          toast(`Etapa #${b.id} actualizada a: ${st.label}`);
          loadBookings();
        } catch (err) {
          toast(err.message, "err");
        }
      });
      wrap.appendChild(el);
    });
    return wrap;
  }

  function buildBookingCard(b, showStagePill) {
    const isStep1 = b.status === "esperando_aprobacion";
    const isStep2 = b.status === "pendiente_despacho" || b.status === "confirmada";
    const isWaitingDriver = b.status === "esperando_chofer";
    const card = document.createElement("article");
    card.className = `booking-card${isStep1 ? " needs-approval" : isStep2 ? " needs-dispatch" : isWaitingDriver ? " waiting-driver" : ""}`;

    // Top row: ID + Stage + Price
    const top = document.createElement("div");
    top.className = "card-top-row";
    const leftBadges = document.createElement("div");
    leftBadges.style.cssText = "display:flex;gap:5px;align-items:center;flex-wrap:wrap;";

    const idBadge = document.createElement("span");
    const chInfo = channelBadgeInfo(b.customer_channel);
    idBadge.className = `badge ${chInfo.cls}`;
    idBadge.textContent = `#${b.id} · ${chInfo.short}`;
    leftBadges.appendChild(idBadge);

    if (showStagePill) {
      const colObj = COLUMNS.find((c) => c.key === b.status || (c.key === "pendiente_despacho" && b.status === "confirmada"));
      if (colObj) {
        const stBadge = document.createElement("span");
        stBadge.className = `badge ${isStep1 ? "badge-amber" : isStep2 ? "badge-green" : isWaitingDriver ? "badge-blue" : "badge-muted"}`;
        stBadge.textContent = colObj.short;
        leftBadges.appendChild(stBadge);
      }
    }

    const priceEl = document.createElement("strong");
    priceEl.className = "card-price tabular";
    priceEl.textContent = formatMoney(b.estimated_price);
    top.append(leftBadges, priceEl);

    // Uber/Cabify Vertical Route Stack
    const route = document.createElement("div");
    route.className = "route-stack";
    route.innerHTML = `
      <div class="route-point"><span class="route-dot origin"></span><span></span></div>
      <div class="route-point"><span class="route-dot dest"></span><span></span></div>
    `;
    route.children[0].children[1].textContent = b.pickup_address || "Origen a definir";
    route.children[1].children[1].textContent = b.destination || "Destino a definir";

    // Compact metadata pills
    const pills = document.createElement("div");
    pills.className = "meta-pills";
    const tags = [
      b.pickup_datetime || "Horario a definir",
      `${b.vehicle_type || "auto"} · ${b.passengers || "?"} pax`,
    ];
    if (b.luggage_info) tags.push(b.luggage_info);
    if (b.flight_number) tags.push(`Vuelo ${b.flight_number}`);
    if (b.customer_name) tags.push(b.customer_name);
    if (b.driver_name) {
      const v = [b.driver_vehicle_model, b.driver_license_plate].filter(Boolean).join(" · ");
      tags.push(`Chofer: ${b.driver_name}${v ? ` (${v})` : ""}`);
    }
    if (b.rating) tags.push(`Calificación ${b.rating}/5`);
    for (const t of tags) {
      const sp = document.createElement("span");
      sp.className = "meta-pill";
      sp.textContent = t;
      pills.appendChild(sp);
    }

    card.append(top, route, pills);

    const rec = b.driver_recommendation?.recommended || null;
    if (rec && (isStep1 || b.status === "presupuesto_enviado" || isStep2)) {
      const recBox = document.createElement("div");
      recBox.className = "rec-callout";
      recBox.textContent = isStep2 ? `Recomendado: ${rec.name} — ${rec.reason}` : `Chofer sugerido: ${rec.name}`;
      card.appendChild(recBox);
    }

    if (b.status === "en_curso") {
      card.appendChild(buildMobilizationTimeline(b));
    }

    const actions = document.createElement("div");
    actions.className = "booking-actions";

    if (isStep1) {
      const btnApprove = document.createElement("button");
      btnApprove.type = "button";
      btnApprove.className = "btn btn-sm btn-primary";
      btnApprove.textContent = "Aprobar y Enviar";
      btnApprove.addEventListener("click", () => openApproveDialog(b));

      const btnReject = document.createElement("button");
      btnReject.type = "button";
      btnReject.className = "btn btn-sm btn-danger";
      btnReject.textContent = "Rechazar";
      btnReject.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}/reject`, { method: "POST" });
        toast(`Reserva #${b.id} rechazada.`, "warn");
        loadBookings();
      });
      actions.append(btnApprove, btnReject);
    }

    if (isStep2) {
      if (rec) {
        const btnQuick = document.createElement("button");
        btnQuick.type = "button";
        btnQuick.className = "btn btn-sm btn-primary";
        btnQuick.textContent = `Despachar (${rec.name})`;
        btnQuick.addEventListener("click", async () => {
          btnQuick.disabled = true;
          try {
            const res = await api(`/api/admin/bookings/${b.id}/dispatch-driver`, {
              method: "POST",
              body: JSON.stringify({ driver_id: rec.driver_id }),
            });
            toast(formatDispatchToast(res));
            loadBookings();
          } catch (err) {
            toast(err.message, "err");
          } finally {
            btnQuick.disabled = false;
          }
        });
        actions.appendChild(btnQuick);
      }
      const btnEditDisp = document.createElement("button");
      btnEditDisp.type = "button";
      btnEditDisp.className = "btn btn-sm";
      btnEditDisp.textContent = "Elegir otro chofer";
      btnEditDisp.addEventListener("click", () => openDispatchDialog(b));
      actions.appendChild(btnEditDisp);
    }

    if (isWaitingDriver) {
      const btnManualAccept = document.createElement("button");
      btnManualAccept.type = "button";
      btnManualAccept.className = "btn btn-sm btn-primary";
      btnManualAccept.textContent = "Confirmar aceptación";
      btnManualAccept.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}/driver-accept`, { method: "POST" });
        toast(`Chofer confirmado en #${b.id}.`);
        loadBookings();
      });
      actions.appendChild(btnManualAccept);

      if (b.driver_wa_me_url) {
        const aDrv = document.createElement("a");
        aDrv.href = b.driver_wa_me_url;
        aDrv.target = "_blank";
        aDrv.rel = "noopener";
        aDrv.className = "btn btn-sm";
        aDrv.textContent = "WhatsApp chofer";
        actions.appendChild(aDrv);
      }

      const btnReassign = document.createElement("button");
      btnReassign.type = "button";
      btnReassign.className = "btn btn-sm btn-amber";
      btnReassign.textContent = "Reasignar";
      btnReassign.addEventListener("click", () => openDispatchDialog(b));
      actions.appendChild(btnReassign);
    }

    if (b.status === "en_curso") {
      const nextMap = {
        asignado: { stage: "en_camino", label: "Marcar En camino" },
        en_camino: { stage: "en_puerta", label: "Marcar En puerta" },
        en_puerta: { stage: "pasajero_a_bordo", label: "Marcar Pasajero a bordo" },
        pasajero_a_bordo: { stage: "finalizado", label: "Finalizar traslado" },
      };
      const nxt = nextMap[b.driver_progress || "asignado"] || nextMap.pasajero_a_bordo;
      const btnNext = document.createElement("button");
      btnNext.type = "button";
      btnNext.className = "btn btn-sm btn-primary";
      btnNext.textContent = nxt.label;
      btnNext.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}/driver-progress`, {
          method: "POST",
          body: JSON.stringify({ stage: nxt.stage }),
        });
        toast(`Avance registrado: ${nxt.label}`);
        loadBookings();
      });
      actions.appendChild(btnNext);

      if (b.driver_progress !== "pasajero_a_bordo") {
        const btnFin = document.createElement("button");
        btnFin.type = "button";
        btnFin.className = "btn btn-sm";
        btnFin.textContent = "Finalizar";
        btnFin.addEventListener("click", async () => {
          await api(`/api/admin/bookings/${b.id}/driver-progress`, {
            method: "POST",
            body: JSON.stringify({ stage: "finalizado" }),
          });
          toast(`Reserva #${b.id} finalizada.`);
          loadBookings();
        });
        actions.appendChild(btnFin);
      }
    }

    // Selector compacto para corregir / volver a cualquier estado macro si hubo error
    const stageSel = document.createElement("select");
    stageSel.className = "select";
    stageSel.style.cssText = "width:auto;min-width:130px;padding:6px 10px;font-size:0.78rem;";
    stageSel.setAttribute("aria-label", `Corregir estado reserva #${b.id}`);
    const stageOpts = [
      ["", "Corregir estado..."],
      ["esperando_aprobacion", "1ª Aprobación"],
      ["presupuesto_enviado", "Presupuesto enviado"],
      ["pendiente_despacho", "2ª Conf. / Despachar"],
      ["esperando_chofer", "Esperando chofer"],
      ["en_curso", "En curso"],
      ["finalizada", "Finalizada"],
      ["cancelada", "Cancelada"],
    ];
    for (const [val, lbl] of stageOpts) {
      if (val && val === b.status) continue;
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = lbl;
      stageSel.appendChild(opt);
    }
    stageSel.addEventListener("change", async () => {
      const target = stageSel.value;
      if (!target) return;
      try {
        await api(`/api/admin/bookings/${b.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: target }),
        });
        toast(`Reserva #${b.id} movida a ${target.replace(/_/g, " ")}.`);
        loadBookings();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        stageSel.value = "";
      }
    });
    actions.appendChild(stageSel);

    if (actions.children.length > 0) card.appendChild(actions);
    return card;
  }

  // =========================================================================
  // Bottom Sheets: Paso 1 & Paso 2
  // =========================================================================
  function openApproveDialog(b) {
    state.pendingApproveBookingId = b.id;
    $("approve-dialog-title").textContent = `Aprobar Reserva #${b.id}`;
    $("approve-dialog-desc").textContent = `${b.pickup_address || "Origen"} → ${b.destination || "Destino"} · ${b.pickup_datetime || ""}`;
    const rec = b.driver_recommendation?.recommended;
    const recEl = $("approve-dialog-rec");
    if (rec) {
      recEl.textContent = `Chofer sugerido: ${rec.name}`;
      recEl.hidden = false;
    } else {
      recEl.hidden = true;
    }
    $("approve-price").value = b.estimated_price ? String(Math.round(b.estimated_price)) : "";
    $("approve-note").value = "";
    $("approve-dialog").showModal();
  }

  $("approve-dialog").addEventListener("close", async () => {
    if ($("approve-dialog").returnValue !== "confirm" || !state.pendingApproveBookingId) return;
    const id = state.pendingApproveBookingId;
    const price = Number($("approve-price").value.replace(/[^\d.]/g, ""));
    const note = $("approve-note").value.trim() || null;
    try {
      await api(`/api/admin/bookings/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({ estimated_price: price > 0 ? price : null, note }),
      });
      toast(`Presupuesto enviado (#${id}).`);
      loadBookings();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  function openDispatchDialog(b) {
    state.pendingDispatchBookingId = b.id;
    $("dispatch-dialog-title").textContent = `Despachar Reserva #${b.id}`;
    $("dispatch-dialog-desc").textContent = `${b.pickup_address || "Origen"} → ${b.destination || "Destino"}`;
    const sel = $("dispatch-driver");
    sel.replaceChildren();
    for (const d of state.drivers.filter((x) => x.active)) {
      const opt = document.createElement("option");
      opt.value = String(d.id);
      const veh = [d.vehicle_model, d.license_plate].filter(Boolean).join(" · ");
      opt.textContent = `${d.name} (${d.vehicle_type}${veh ? ` · ${veh}` : ""})`;
      sel.appendChild(opt);
    }
    const rec = b.driver_recommendation?.recommended;
    const recEl = $("dispatch-dialog-rec");
    if (rec) {
      sel.value = String(rec.driver_id);
      recEl.textContent = `Recomendado: ${rec.name}`;
      recEl.hidden = false;
    } else {
      recEl.hidden = true;
    }
    $("dispatch-datetime").value = b.pickup_datetime || "";
    $("dispatch-price").value = b.estimated_price ? String(Math.round(b.estimated_price)) : "";
    $("dispatch-note").value = "";
    $("dispatch-dialog").showModal();
  }

  $("dispatch-dialog").addEventListener("close", async () => {
    if ($("dispatch-dialog").returnValue !== "confirm" || !state.pendingDispatchBookingId) return;
    const id = state.pendingDispatchBookingId;
    const driverId = Number($("dispatch-driver").value) || null;
    const dt = $("dispatch-datetime").value.trim() || null;
    const price = Number($("dispatch-price").value.replace(/[^\d.]/g, "")) || null;
    const note = $("dispatch-note").value.trim() || null;
    try {
      const res = await api(`/api/admin/bookings/${id}/dispatch-driver`, {
        method: "POST",
        body: JSON.stringify({ driver_id: driverId, pickup_datetime: dt, estimated_price: price, note }),
      });
      toast(formatDispatchToast(res));
      loadBookings();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // =========================================================================
  // 2. Native 2-Level Chats (WhatsApp Style)
  // =========================================================================
  async function loadCustomers() {
    const data = await api("/api/admin/customers");
    state.customers = data.customers || [];
    const list = $("customer-list");
    list.replaceChildren();
    if (state.customers.length === 0) {
      list.innerHTML = `<div class="empty-state"><strong>Sin conversaciones</strong><span class="hint">Cuando un pasajero escriba aparecerá acá.</span></div>`;
      return;
    }
    for (const c of state.customers) {
      const displayName = c.name || c.phone || c.session_id.slice(0, 8);
      const chInfo = channelBadgeInfo(c.channel);
      const lastObj = c.last_message && typeof c.last_message === "object" ? c.last_message : null;
      const lastSenderPrefix = lastObj
        ? (lastObj.sender === "sergio" ? "Sergio: " : lastObj.sender === "bot" ? "Bot: " : "")
        : "";
      const lastText = lastObj
        ? `${lastSenderPrefix}${lastObj.content || ""}`
        : (typeof c.last_message === "string" && c.last_message ? c.last_message : chInfo.full);
      const lastHour = lastObj?.created_at ? formatHour(lastObj.created_at) : "";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `customer-item${state.activeCustomerId === c.id ? " active" : ""}`;
      btn.innerHTML = `
        <div class="cust-avatar">${escapeHtml(initials(displayName))}</div>
        <div class="cust-body">
          <div style="display:flex;justify-content:space-between;gap:6px;align-items:center;">
            <strong style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(displayName)}</strong>
            <div style="display:flex;align-items:center;gap:5px;flex:none;">
              ${lastHour ? `<span class="hint tabular" style="font-size:0.7rem;">${escapeHtml(lastHour)}</span>` : ""}
              <span class="badge ${c.ai_paused ? "badge-amber" : "badge-green"}">${c.ai_paused ? "Manual" : "IA"}</span>
            </div>
          </div>
          <div class="hint" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(lastText)}</div>
        </div>
      `;
      btn.addEventListener("click", () => {
        state.activeCustomerId = c.id;
        $("inbox-container")?.classList.add("chat-open");
        loadCustomers();
        loadMessages(c.id);
      });
      list.appendChild(btn);
    }
  }

  async function loadMessages(customerId) {
    const data = await api(`/api/admin/customers/${customerId}/messages`);
    const c = data.customer;
    const displayName = c.name || c.phone || c.session_id.slice(0, 8);
    const header = $("chat-header");
    header.replaceChildren();

    const left = document.createElement("div");
    left.style.cssText = "display:flex;align-items:center;gap:10px;min-width:0;";

    const backBtn = document.createElement("button");
    backBtn.type = "button";
    backBtn.className = "chat-back-btn";
    backBtn.setAttribute("aria-label", "Volver a chats");
    backBtn.innerHTML = `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>`;
    backBtn.addEventListener("click", () => {
      $("inbox-container")?.classList.remove("chat-open");
    });

    const titleWrap = document.createElement("div");
    const chInfo = channelBadgeInfo(c.channel);
    titleWrap.innerHTML = `<strong style="display:block;font-size:0.95rem;">${escapeHtml(displayName)}</strong><span class="hint">${escapeHtml(chInfo.full)} · ${c.ai_paused ? "Manual" : "IA Activa"}</span>`;
    left.append(backBtn, titleWrap);

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = `btn btn-sm ${c.ai_paused ? "btn-primary" : "btn-amber"}`;
    toggleBtn.textContent = c.ai_paused ? "Activar IA" : "Pausar IA";
    toggleBtn.addEventListener("click", async () => {
      await api(`/api/admin/customers/${c.id}/toggle-ai`, { method: "POST" });
      loadCustomers();
      loadMessages(c.id);
    });
    header.append(left, toggleBtn);

    const box = $("chat-messages");
    box.replaceChildren();
    for (const m of data.messages || []) {
      const row = document.createElement("div");
      row.className = `msg-row ${m.sender}`;
      const bubble = document.createElement("div");
      bubble.className = `bubble ${m.sender}`;
      const label = m.sender === "client" ? "Pasajero" : m.sender === "sergio" ? "Sergio" : "Asistente";
      bubble.innerHTML = `<div class="bubble-sender">${label}</div>`;
      const txt = document.createElement("div");
      txt.textContent = m.content;
      bubble.appendChild(txt);
      row.appendChild(bubble);
      box.appendChild(row);
    }
    box.scrollTop = box.scrollHeight;
    $("manual-reply-input").disabled = false;
    $("manual-reply-btn").disabled = false;
  }

  $("manual-reply-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.activeCustomerId) return;
    const inp = $("manual-reply-input");
    const content = inp.value.trim();
    if (!content) return;
    inp.value = "";
    await api(`/api/admin/customers/${state.activeCustomerId}/reply`, {
      method: "POST",
      body: JSON.stringify({ content }),
    });
    loadMessages(state.activeCustomerId);
  });

  // =========================================================================
  // 3. Drivers CRUD + Follow-Up
  // =========================================================================
  async function loadDrivers() {
    const data = await api("/api/admin/drivers");
    state.drivers = data.drivers || [];
    const list = $("drivers-list");
    list.replaceChildren();
    if (state.drivers.length === 0) {
      list.innerHTML = `<p class="hint">Todavía no cargaste choferes.</p>`;
      return;
    }
    for (const d of state.drivers) {
      const row = document.createElement("div");
      row.className = `driver-row${d.active ? "" : " inactive"}`;
      const veh = [d.vehicle_model, d.license_plate].filter(Boolean).join(" · ");
      const chLabels = {
        default: "Canal central",
        whatsapp: "WhatsApp",
        telegram: "Telegram",
        whatsapp_y_telegram: "WA + TG",
      };
      const chLabel = chLabels[d.preferred_channel || "default"] || "Canal central";
      const subText = `${d.phone ? `+${d.phone}` : "Sin WhatsApp"}${d.telegram_chat_id ? ` · TG ${d.telegram_chat_id}` : ""} · ${d.vehicle_type}${veh ? ` (${veh})` : ""}`;
      row.innerHTML = `
        <div class="driver-row-top">
          <div>
            <strong>${escapeHtml(d.name)}</strong>
            <div class="hint">${escapeHtml(subText)}</div>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <span class="badge badge-blue">${escapeHtml(chLabel)}</span>
            <span class="badge ${d.active ? "badge-green" : "badge-muted"}">${d.active ? "Activo" : "De franco"}</span>
          </div>
        </div>
      `;
      const acts = document.createElement("div");
      acts.className = "driver-row-actions";

      const btnEdit = document.createElement("button");
      btnEdit.type = "button";
      btnEdit.className = "btn btn-sm";
      btnEdit.textContent = "Editar";
      btnEdit.addEventListener("click", () => openDriverModal(d));

      if (d.telegram_link_url) {
        const btnLinkTg = document.createElement("button");
        btnLinkTg.type = "button";
        btnLinkTg.className = "btn btn-sm";
        btnLinkTg.textContent = d.telegram_chat_id ? "Re-vincular TG" : "Vincular TG";
        btnLinkTg.addEventListener("click", async () => {
          const shareText = `Hola ${d.name}, tocá este enlace e iniciá el chat para vincular tu Telegram con Monit Tour: ${d.telegram_link_url}`;
          if (navigator.share) {
            try {
              await navigator.share({ title: "Vincular Telegram — Monit Tour", text: shareText, url: d.telegram_link_url });
              return;
            } catch {}
          }
          try {
            await navigator.clipboard.writeText(d.telegram_link_url);
            toast(`Enlace copiado para ${d.name}. Al tocar Iniciar en Telegram se vincula solo.`);
          } catch {
            window.open(d.telegram_link_url, "_blank", "noopener");
          }
        });
        acts.appendChild(btnLinkTg);
      }

      const btnToggle = document.createElement("button");
      btnToggle.type = "button";
      btnToggle.className = `btn btn-sm ${d.active ? "btn-amber" : "btn-primary"}`;
      btnToggle.textContent = d.active ? "Franco" : "Activar";
      btnToggle.addEventListener("click", async () => {
        await api(`/api/admin/drivers/${d.id}`, { method: "PATCH", body: JSON.stringify({ active: !d.active }) });
        toast(`${d.name}: ${!d.active ? "Activo" : "De franco"}.`);
        loadDrivers();
      });

      const btnDel = document.createElement("button");
      btnDel.type = "button";
      btnDel.className = "btn btn-sm btn-danger";
      btnDel.textContent = "Eliminar";
      btnDel.addEventListener("click", async () => {
        if (!confirm(`¿Eliminar a ${d.name}?`)) return;
        await api(`/api/admin/drivers/${d.id}`, { method: "DELETE" });
        toast(`${d.name} eliminado.`, "warn");
        loadDrivers();
      });

      acts.append(btnEdit, btnToggle, btnDel);
      row.appendChild(acts);
      list.appendChild(row);
    }
  }

  function openDriverModal(d = null) {
    $("driver-dialog-title").textContent = d ? `Editar — ${d.name}` : "Nuevo Chofer";
    $("drv-id").value = d ? String(d.id) : "";
    $("drv-name").value = d?.name || "";
    $("drv-phone").value = d?.phone || "";
    $("drv-veh").value = d?.vehicle_type || "auto";
    $("drv-model").value = d?.vehicle_model || "";
    $("drv-plate").value = d?.license_plate || "";
    $("drv-tg").value = d?.telegram_chat_id || "";
    if ($("drv-channel")) $("drv-channel").value = d?.preferred_channel || "default";
    $("drv-active").checked = d ? Boolean(d.active) : true;
    $("driver-dialog").showModal();
  }

  $("btn-new-driver").addEventListener("click", () => openDriverModal(null));

  $("driver-dialog").addEventListener("close", async () => {
    if ($("driver-dialog").returnValue !== "confirm") return;
    const id = $("drv-id").value;
    const payload = {
      name: $("drv-name").value.trim(),
      phone: $("drv-phone").value.trim() || null,
      vehicle_type: $("drv-veh").value,
      vehicle_model: $("drv-model").value.trim() || null,
      license_plate: $("drv-plate").value.trim() || null,
      telegram_chat_id: $("drv-tg").value.trim() || null,
      preferred_channel: $("drv-channel") ? $("drv-channel").value : "default",
      active: $("drv-active").checked,
    };
    if (!payload.phone && !payload.telegram_chat_id) {
      toast("Cargá al menos WhatsApp o Telegram Chat ID para el chofer.", "warn");
      return;
    }
    try {
      if (id) {
        await api(`/api/admin/drivers/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
        toast("Chofer actualizado.");
      } else {
        await api("/api/admin/drivers", { method: "POST", body: JSON.stringify(payload) });
        toast("Chofer agregado.");
      }
      loadDrivers();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  function renderSimBookingSelect() {
    const sel = $("sim-booking");
    if (!sel) return;
    const prev = sel.value;
    sel.replaceChildren();
    for (const b of state.bookings) {
      const opt = document.createElement("option");
      opt.value = String(b.id);
      opt.textContent = `#${b.id} · ${b.pickup_address || "Origen"} → ${b.destination || "Destino"} (${b.status})`;
      sel.appendChild(opt);
    }
    if (prev) sel.value = prev;
  }

  document.querySelectorAll("[data-sim]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const evt = btn.dataset.sim;
      const bookingId = Number($("sim-booking").value) || null;
      try {
        const res = await api(`/api/admin/simulate/${evt}`, {
          method: "POST",
          body: JSON.stringify({
            booking_id: bookingId,
            delay_minutes: Number($("op-delay-min").value || 45),
            new_eta: $("op-new-eta").value.trim() || "19:20 hs",
          }),
        });
        $("sim-output").textContent = JSON.stringify(res, null, 2);
        toast(`Acción '${evt}' ejecutada.`);
        loadBookings();
      } catch (err) {
        toast(err.message, "err");
      }
    });
  });

  // =========================================================================
  // 4. Pricing
  // =========================================================================
  async function loadPricing() {
    const data = await api("/api/admin/pricing");
    state.pricing = data.pricing_rules || [];
    const tbody = $("pricing-tbody");
    tbody.replaceChildren();
    for (const r of state.pricing) {
      const tr = document.createElement("tr");
      tr.dataset.id = String(r.id);
      tr.innerHTML = `
        <td data-label="Zona"><input class="input p-zone" value="${escapeHtml(r.zone_or_service)}" /></td>
        <td data-label="Vehículo">
          <select class="select p-veh">
            <option value="auto" ${r.vehicle_type === "auto" ? "selected" : ""}>Auto</option>
            <option value="minivan" ${r.vehicle_type === "minivan" ? "selected" : ""}>Minivan</option>
            <option value="combi_19" ${r.vehicle_type === "combi_19" ? "selected" : ""}>Combi 19</option>
          </select>
        </td>
        <td data-label="Tarifa Base" class="num"><input class="input tabular p-base" inputmode="numeric" value="${Math.round(r.base_price)}" /></td>
        <td data-label="Extra km" class="num"><input class="input tabular p-km" inputmode="numeric" value="${Math.round(r.per_km_extra)}" /></td>
        <td data-label="Moneda"><input class="input p-cur" value="${escapeHtml(r.currency)}" style="max-width:80px;" /></td>
      `;
      tbody.appendChild(tr);
    }
  }

  $("btn-save-pricing").addEventListener("click", async () => {
    const rows = Array.from($("pricing-tbody").querySelectorAll("tr")).map((tr) => ({
      id: Number(tr.dataset.id),
      zone_or_service: tr.querySelector(".p-zone").value.trim(),
      vehicle_type: tr.querySelector(".p-veh").value,
      base_price: Number(tr.querySelector(".p-base").value) || 0,
      per_km_extra: Number(tr.querySelector(".p-km").value) || 0,
      currency: tr.querySelector(".p-cur").value.trim() || "ARS",
    }));
    await api("/api/admin/pricing", { method: "PUT", body: JSON.stringify(rows) });
    toast("Precios actualizados.");
    loadPricing();
  });

  // =========================================================================
  // 5. WhatsApp QR & Health
  // =========================================================================
  async function refreshWhatsAppAndHealth() {
    if (!state.token || state.healthInFlight) return;
    state.healthInFlight = true;
    try {
      const [wa, health] = await Promise.all([api("/api/whatsapp/status"), api("/api/health")]);
      const bWa = $("badge-wa");
      if (health.central_enabled === false) {
        bWa.className = "status-inline warn";
        bWa.innerHTML = `<span class="dot"></span> Central OFF`;
      } else if (wa.connected) {
        bWa.className = "status-inline ok";
        bWa.innerHTML = `<span class="dot"></span> WA Activo`;
      } else {
        bWa.className = "status-inline warn";
        bWa.innerHTML = `<span class="dot"></span> WA ${wa.status || "offline"}`;
      }
      if ($("badge-ai")) {
        const aiOn = health.ai?.auto_reply_enabled !== false;
        $("badge-ai").textContent = !aiOn ? "IA: Pausada" : `IA: ${health.ai?.mode === "gemini" ? "Gemini" : "Reglas"}`;
      }
      if ($("badge-tg")) {
        const tg = health.telegram || {};
        $("badge-tg").textContent = !tg.configured ? "TG: opcional" : (tg.group_enabled ? "TG: Grupo" : "TG: Directo");
      }

      const qrBox = $("qr-container");
      if (wa.connected) {
        qrBox.innerHTML = `<span class="badge badge-green">WhatsApp vinculado (${escapeHtml(wa.phone || "activo")})</span>`;
      } else if (wa.qr_data_url) {
        qrBox.innerHTML = `<img src="${escapeHtml(wa.qr_data_url)}" alt="QR WhatsApp" /><p class="hint">Escaneá desde WhatsApp → Dispositivos vinculados.</p>`;
      } else {
        qrBox.innerHTML = `<p class="hint">Puente WhatsApp: ${escapeHtml(wa.status || "sin conexión local")}.</p>`;
      }

      if ($("wa-allowlist-only")) $("wa-allowlist-only").checked = Boolean(wa.allowlist_only ?? true);
      if ($("wa-allowed-numbers") && document.activeElement !== $("wa-allowed-numbers")) {
        $("wa-allowed-numbers").value = (wa.allowed_numbers || []).join("\n");
      }
      if ($("health-json")) $("health-json").textContent = JSON.stringify(health, null, 2);
    } catch {} finally {
      state.healthInFlight = false;
    }
  }

  $("allowlist-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const nums = $("wa-allowed-numbers").value.split(/[\n,]+/).map((s) => s.trim()).filter(Boolean);
    await api("/api/whatsapp/allowlist", {
      method: "PUT",
      body: JSON.stringify({ allowlist_only: $("wa-allowlist-only").checked, allowed_numbers: nums }),
    });
    toast("Lista blanca guardada.");
    refreshWhatsAppAndHealth();
  });

  $("btn-wa-logout").addEventListener("click", async () => {
    await api("/api/whatsapp/logout", { method: "POST" });
    toast("Generando nuevo QR...", "warn");
    setTimeout(refreshWhatsAppAndHealth, 1500);
  });

  // =========================================================================
  // 6. Weekly Metrics
  // =========================================================================
  async function loadMetrics() {
    const m = await api("/api/admin/metrics/weekly");
    const grid = $("kpi-grid");
    grid.replaceChildren();
    const cards = [
      ["Consultas (7d)", m.total_inquiries],
      ["Fuera de horario", m.after_hours_inquiries],
      ["Confirmados", m.confirmed_bookings],
      ["Pendientes", m.pending_approvals],
      ["Facturación est.", formatMoney(m.estimated_confirmed_revenue_ars)],
      ["Vuelos", m.flights_tracked],
      ["Ofertas vuelta", m.return_offers_sent],
      ["Reseñas 4-5★", m.positive_reviews_4_5],
      ["Alertas 1-3★", m.private_alerts_1_3],
      ["Horas ahorradas", `${m.estimated_hours_saved} hs`],
    ];
    for (const [label, val] of cards) {
      const div = document.createElement("div");
      div.className = "kpi-card";
      div.innerHTML = `<div class="kpi-label"></div><div class="kpi-value tabular"></div>`;
      div.querySelector(".kpi-label").textContent = label;
      div.querySelector(".kpi-value").textContent = String(val);
      grid.appendChild(div);
    }
  }

  $("btn-send-weekly").addEventListener("click", async () => {
    await api("/api/admin/simulate/weekly_summary", { method: "POST", body: JSON.stringify({}) });
    toast("Resumen semanal disparado.");
  });

  if (state.token) {
    api("/api/auth/me").then(showCRM).catch(logout);
  }
})();
