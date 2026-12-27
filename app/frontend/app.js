(() => {
  const state = {
    token: localStorage.getItem("monit_admin_token") || "",
    bookings: [],
    customers: [],
    pricing: [],
    drivers: [],
    activeCustomerId: null,
    pendingApproveBookingId: null,
    pendingDispatchBookingId: null,
    requirePreapprovalAll: true,
    ws: null,
    qrTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  function toast(text, variant = "ok") {
    const el = document.createElement("div");
    el.className = `toast ${variant === "warn" ? "warn" : variant === "err" ? "err" : ""}`;
    el.textContent = text;
    $("toast-bar").appendChild(el);
    setTimeout(() => el.remove(), 4500);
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

  // Fallback for browsers without native <dialog closedby="any">
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = outside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && outside(e, dialog)) dialog.close("cancel");
      });
    }
  }

  // Tabs (accessible keyboard arrow navigation + aria-selected)
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  function selectTab(tab) {
    for (const t of tabs) {
      const active = t === tab;
      t.setAttribute("aria-selected", String(active));
      const panel = $(t.dataset.panel);
      if (panel) panel.hidden = !active;
    }
    tab.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (tab.id === "tab-whatsapp") refreshWhatsAppAndHealth();
    if (tab.id === "tab-metrics") loadMetrics();
  }

  tabs.forEach((tab, idx) => {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") {
        e.preventDefault();
        const next = tabs[(idx + 1) % tabs.length];
        next.focus();
        selectTab(next);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
        prev.focus();
        selectTab(prev);
      }
    });
  });

  // Auth
  function showCRM() {
    $("login-view").hidden = true;
    $("crm-shell").hidden = false;
    loadAll();
    connectAdminWS();
    if (state.qrTimer) clearInterval(state.qrTimer);
    state.qrTimer = setInterval(refreshWhatsAppAndHealth, 6000);
  }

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

  $("btn-logout").addEventListener("click", logout);
  $("btn-refresh").addEventListener("click", loadAll);

  // Admin WebSocket for real-time updates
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
          toast(`${msg.title}: ${msg.detail}`, msg.level === "error" ? "err" : "warn");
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

  async function loadSettings() {
    try {
      const s = await api("/api/admin/settings");
      state.requirePreapprovalAll = Boolean(s.require_sergio_preapproval_all);
      const badge = $("mode-badge");
      const btn = $("btn-toggle-mode");
      if (state.requirePreapprovalAll) {
        badge.className = "badge badge-amber";
        badge.textContent = "Modo: Doble confirmación total";
        btn.textContent = "Cambiar a Híbrido 24/7";
      } else {
        badge.className = "badge badge-green";
        badge.textContent = "Modo: Híbrido 24/7 (estándar auto / especiales Paso 1)";
        btn.textContent = "Cambiar a Doble confirmación total";
      }
    } catch {}
  }

  $("btn-toggle-mode").addEventListener("click", async () => {
    const next = !state.requirePreapprovalAll;
    const btn = $("btn-toggle-mode");
    btn.disabled = true;
    try {
      await api("/api/admin/settings", {
        method: "PUT",
        body: JSON.stringify({ require_sergio_preapproval_all: next }),
      });
      toast(next ? "Activado: Doble confirmación total (Paso 1 en todos los viajes)." : "Activado: Modo Híbrido 24/7 (estándar cotiza al instante, especiales piden Paso 1).");
      loadSettings();
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  // 1. Kanban Board (7 etapas: Doble Confirmación de Sergio + Aceptación de Chofer)
  const COLUMNS = [
    { key: "nueva_consulta", label: "Nueva consulta" },
    { key: "esperando_aprobacion", label: "1ª Aprobación Sergio" },
    { key: "presupuesto_enviado", label: "Presupuesto enviado" },
    { key: "pendiente_despacho", label: "2ª Conf. / Despachar" },
    { key: "esperando_chofer", label: "Esperando chofer" },
    { key: "en_curso", label: "En curso" },
    { key: "finalizada", label: "Finalizada" },
  ];

  async function loadBookings() {
    const data = await api("/api/admin/bookings");
    state.bookings = data.bookings || [];
    renderKanban();
    renderSimBookingSelect();
  }

  function renderKanban() {
    const board = $("kanban-board");
    board.replaceChildren();

    const pendingCount = state.bookings.filter((b) =>
      ["esperando_aprobacion", "pendiente_despacho", "esperando_chofer", "confirmada"].includes(b.status)
    ).length;
    const badge = $("count-approvals");
    badge.textContent = String(pendingCount);
    badge.hidden = pendingCount === 0;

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
      head.innerHTML = `<span>${col.label}</span><span class="badge badge-muted tabular">${items.length}</span>`;
      colEl.appendChild(head);

      if (items.length === 0) {
        const empty = document.createElement("p");
        empty.className = "hint";
        empty.textContent = "Sin traslados en esta etapa.";
        colEl.appendChild(empty);
      }

      for (const b of items) {
        colEl.appendChild(buildBookingCard(b));
      }
      board.appendChild(colEl);
    }
  }

  function buildBookingCard(b) {
    const isStep1 = b.status === "esperando_aprobacion";
    const isStep2 = b.status === "pendiente_despacho" || b.status === "confirmada";
    const isWaitingDriver = b.status === "esperando_chofer";
    const card = document.createElement("article");
    card.className = `booking-card${isStep1 ? " needs-approval" : isStep2 ? " needs-dispatch" : isWaitingDriver ? " waiting-driver" : ""}`;

    const top = document.createElement("div");
    top.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:6px;";
    const idBadge = document.createElement("span");
    idBadge.className = `badge ${b.customer_channel === "whatsapp" ? "badge-green" : "badge-blue"}`;
    idBadge.textContent = `#${b.id} · ${b.customer_channel.toUpperCase()}`;

    const priceEl = document.createElement("strong");
    priceEl.className = "tabular";
    priceEl.style.fontSize = "0.9rem";
    priceEl.textContent = formatMoney(b.estimated_price);
    top.append(idBadge, priceEl);

    const route = document.createElement("div");
    route.className = "booking-route";
    route.textContent = `${b.pickup_address || "Origen a definir"} → ${b.destination || "Destino a definir"}`;

    const meta = document.createElement("div");
    meta.className = "booking-meta";
    const lines = [
      `Pasajero: ${b.customer_name}${b.customer_phone ? ` (+${b.customer_phone})` : ""}`,
      `Fecha/Hora: ${b.pickup_datetime || "Pendiente"}`,
      `Vehículo: ${b.vehicle_type || "a definir"} · ${b.passengers || "?"} pax · ${b.luggage_info || "valijas s/d"}`,
    ];
    if (b.flight_number) lines.push(`✈️ Vuelo: ${b.flight_number}${b.flight_status ? ` (${b.flight_status})` : ""}`);
    if (b.pet || b.isofix) lines.push(`Extras: ${[b.pet ? "Mascota" : "", b.isofix ? "Isofix" : ""].filter(Boolean).join(" · ")}`);
    if (b.approval_reason && isStep1) lines.push(`⚠️ ${b.approval_reason}`);
    if (b.status === "presupuesto_enviado") lines.push("⏳ Esperando CONFIRMO / NO del pasajero (chofer aún no avisado)");
    if (isWaitingDriver) lines.push(`⏳ Esperando que ${b.driver_name || "el chofer"} acepte en Telegram${b.driver_timeout_alerted ? " (⚠️ timeout)" : ""}`);
    if (b.driver_name) {
      const extraVeh = [b.driver_vehicle_model, b.driver_license_plate].filter(Boolean).join(" · ");
      lines.push(`🚘 Chofer: ${b.driver_name}${extraVeh ? ` (${extraVeh})` : ""}`);
    }
    if (b.rating) lines.push(`⭐ Calificación: ${b.rating}/5`);

    for (const ln of lines) {
      const span = document.createElement("span");
      span.textContent = ln;
      meta.appendChild(span);
    }

    // Driver recommendation callout (informative on Step 1, actionable on Step 2)
    const rec = b.driver_recommendation?.recommended || null;
    let recBox = null;
    if (rec && (isStep1 || b.status === "presupuesto_enviado" || isStep2)) {
      recBox = document.createElement("div");
      recBox.className = "rec-callout";
      recBox.textContent = isStep1
        ? `💡 Sugerido (informativo): ${rec.name} — ${rec.reason}`
        : isStep2
        ? `💡 Recomendado para despachar: ${rec.name} — ${rec.reason}`
        : `💡 Chofer sugerido: ${rec.name}`;
    }

    const actions = document.createElement("div");
    actions.className = "booking-actions";

    if (isStep1) {
      const btnApprove = document.createElement("button");
      btnApprove.type = "button";
      btnApprove.className = "btn btn-sm btn-primary";
      btnApprove.textContent = "Aprobar / Ajustar";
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
        btnQuick.textContent = `🚘 Despachar a ${rec.name}`;
        btnQuick.addEventListener("click", async () => {
          btnQuick.disabled = true;
          try {
            const res = await api(`/api/admin/bookings/${b.id}/dispatch-driver`, {
              method: "POST",
              body: JSON.stringify({ driver_id: rec.driver_id }),
            });
            toast(`Paso 2 OK: Ficha enviada a ${res.driver.name} y aviso al pasajero.`);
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
      btnEditDisp.className = "btn btn-sm btn-amber";
      btnEditDisp.textContent = "Editar / Elegir chofer";
      btnEditDisp.addEventListener("click", () => openDispatchDialog(b));
      actions.appendChild(btnEditDisp);

      const btnCancel = document.createElement("button");
      btnCancel.type = "button";
      btnCancel.className = "btn btn-sm btn-danger";
      btnCancel.textContent = "Cancelar";
      btnCancel.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}/reject`, { method: "POST" });
        toast(`Reserva #${b.id} cancelada.`, "warn");
        loadBookings();
      });
      actions.appendChild(btnCancel);
    }

    if (isWaitingDriver) {
      const btnReassign = document.createElement("button");
      btnReassign.type = "button";
      btnReassign.className = "btn btn-sm btn-amber";
      btnReassign.textContent = "Reenviar / Reasignar";
      btnReassign.addEventListener("click", () => openDispatchDialog(b));
      actions.appendChild(btnReassign);

      const btnManualAccept = document.createElement("button");
      btnManualAccept.type = "button";
      btnManualAccept.className = "btn btn-sm btn-primary";
      btnManualAccept.textContent = "Confirmar chofer manualmente";
      btnManualAccept.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}/driver-accept`, { method: "POST" });
        toast(`Chofer confirmado para Reserva #${b.id}. Pasajero notificado.`);
        loadBookings();
      });
      actions.appendChild(btnManualAccept);
    }

    if (b.status === "en_curso") {
      const btnResend = document.createElement("button");
      btnResend.type = "button";
      btnResend.className = "btn btn-sm";
      btnResend.textContent = "Reenviar / Cambiar chofer";
      btnResend.addEventListener("click", () => openDispatchDialog(b));
      actions.appendChild(btnResend);

      const btnFin = document.createElement("button");
      btnFin.type = "button";
      btnFin.className = "btn btn-sm btn-primary";
      btnFin.textContent = "→ Finalizar";
      btnFin.addEventListener("click", async () => {
        await api(`/api/admin/bookings/${b.id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: "finalizada" }),
        });
        loadBookings();
      });
      actions.appendChild(btnFin);
    }

    if (b.wa_me_url) {
      const a = document.createElement("a");
      a.href = b.wa_me_url;
      a.target = "_blank";
      a.rel = "noopener";
      a.className = "btn btn-sm";
      a.textContent = "wa.me 1 clic";
      actions.appendChild(a);
    }

    card.append(top, route, meta);
    if (recBox) card.appendChild(recBox);
    card.appendChild(actions);
    return card;
  }

  // Paso 1: Approve modal dialog
  const approveDialog = $("approve-dialog");
  function openApproveDialog(booking) {
    state.pendingApproveBookingId = booking.id;
    $("approve-dialog-title").textContent = `Paso 1 — Aprobar Reserva #${booking.id}`;
    $("approve-dialog-desc").textContent = `${booking.pickup_address} → ${booking.destination} · ${booking.pickup_datetime || ""}`;
    const rec = booking.driver_recommendation?.recommended;
    const recEl = $("approve-dialog-rec");
    if (rec) {
      recEl.textContent = `💡 Chofer sugerido (informativo): ${rec.name} (${rec.reason})`;
      recEl.hidden = false;
    } else {
      recEl.hidden = true;
    }
    $("approve-price").value = booking.estimated_price ? String(Math.round(booking.estimated_price)) : "";
    $("approve-note").value = "";
    approveDialog.showModal();
  }

  approveDialog.addEventListener("close", async () => {
    const val = approveDialog.returnValue;
    approveDialog.returnValue = "";
    if (val !== "confirm" || !state.pendingApproveBookingId) return;
    const bid = state.pendingApproveBookingId;
    const price = Number(String($("approve-price").value).replace(/\D/g, ""));
    const note = $("approve-note").value.trim() || null;
    try {
      await api(`/api/admin/bookings/${bid}/approve`, {
        method: "POST",
        body: JSON.stringify({ estimated_price: price || null, note }),
      });
      toast(`Paso 1 OK: Presupuesto #${bid} enviado al pasajero (esperando CONFIRMO / NO).`);
      loadBookings();
      loadCustomers();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // Paso 2: Edit & Dispatch modal dialog
  const dispatchDialog = $("dispatch-dialog");
  function openDispatchDialog(booking) {
    state.pendingDispatchBookingId = booking.id;
    $("dispatch-dialog-title").textContent = `Paso 2 — Despachar Reserva #${booking.id}`;
    $("dispatch-dialog-desc").textContent = `${booking.customer_name} · ${booking.pickup_address} → ${booking.destination}`;
    const rec = booking.driver_recommendation?.recommended;
    const recEl = $("dispatch-dialog-rec");
    if (rec) {
      recEl.textContent = `💡 Recomendado: ${rec.name} (${rec.reason})`;
      recEl.hidden = false;
    } else {
      recEl.hidden = true;
    }

    const sel = $("dispatch-driver");
    sel.replaceChildren();
    const candidates = booking.driver_recommendation?.candidates || [];
    const list = candidates.length > 0
      ? candidates
      : state.drivers.map((d) => ({ driver_id: d.id, name: d.name, vehicle_type: d.vehicle_type, reason: "" }));
    const preferredId = booking.driver_id || rec?.driver_id;
    for (const c of list) {
      const o = document.createElement("option");
      o.value = String(c.driver_id);
      o.textContent = `${c.name} (${c.vehicle_type})${c.reason ? ` — ${c.reason}` : ""}`;
      if (c.driver_id === preferredId) o.selected = true;
      sel.appendChild(o);
    }

    $("dispatch-datetime").value = booking.pickup_datetime || "";
    $("dispatch-price").value = booking.estimated_price ? String(Math.round(booking.estimated_price)) : "";
    $("dispatch-note").value = "";
    dispatchDialog.showModal();
  }

  dispatchDialog.addEventListener("close", async () => {
    const val = dispatchDialog.returnValue;
    dispatchDialog.returnValue = "";
    if (val !== "confirm" || !state.pendingDispatchBookingId) return;
    const bid = state.pendingDispatchBookingId;
    const driver_id = Number($("dispatch-driver").value) || null;
    const pickup_datetime = $("dispatch-datetime").value.trim() || null;
    const estimated_price = Number(String($("dispatch-price").value).replace(/\D/g, "")) || null;
    const note = $("dispatch-note").value.trim() || null;
    try {
      const res = await api(`/api/admin/bookings/${bid}/dispatch-driver`, {
        method: "POST",
        body: JSON.stringify({ driver_id, pickup_datetime, estimated_price, note }),
      });
      toast(`Paso 2 OK: Despachada a ${res.driver.name} (chofer + pasajero notificados).`);
      loadBookings();
      loadCustomers();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // 2. Live Inbox
  async function loadCustomers() {
    const data = await api("/api/admin/customers");
    state.customers = data.customers || [];
    renderCustomerList();
  }

  function renderCustomerList() {
    const list = $("customer-list");
    list.replaceChildren();
    if (state.customers.length === 0) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "Todavía no hay conversaciones. Escribí desde tu WhatsApp o el Widget Web.";
      list.appendChild(p);
      return;
    }
    for (const c of state.customers) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `customer-item${c.id === state.activeCustomerId ? " active" : ""}`;
      btn.addEventListener("click", () => selectCustomer(c.id));

      const row = document.createElement("div");
      row.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:6px;";
      const nameEl = document.createElement("strong");
      nameEl.textContent = c.name;
      const chBadge = document.createElement("span");
      chBadge.className = `badge ${c.channel === "whatsapp" ? "badge-green" : "badge-blue"}`;
      chBadge.textContent = c.ai_paused ? `${c.channel.toUpperCase()} · IA PAUSADA` : c.channel.toUpperCase();
      row.append(nameEl, chBadge);

      const preview = document.createElement("span");
      preview.className = "hint";
      preview.style.cssText = "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;";
      preview.textContent = c.last_message ? c.last_message.content : "Sin mensajes";

      btn.append(row, preview);
      list.appendChild(btn);
    }
  }

  async function selectCustomer(customerId) {
    state.activeCustomerId = customerId;
    renderCustomerList();
    await loadMessages(customerId);
  }

  async function loadMessages(customerId) {
    const data = await api(`/api/admin/customers/${customerId}/messages`);
    const c = data.customer;
    const header = $("chat-header");
    header.replaceChildren();

    const left = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = `${c.name} (${c.channel.toUpperCase()} · ${c.language.toUpperCase()})`;
    left.appendChild(title);

    const right = document.createElement("div");
    right.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;";
    const btnPause = document.createElement("button");
    btnPause.type = "button";
    btnPause.className = `btn btn-sm ${c.ai_paused ? "btn-primary" : "btn-amber"}`;
    btnPause.textContent = c.ai_paused ? "Reanudar IA" : "Pausar IA / Tomar Control";
    btnPause.addEventListener("click", async () => {
      const upd = await api(`/api/admin/customers/${c.id}/toggle-ai`, { method: "POST" });
      toast(upd.ai_paused ? "IA pausada para este chat." : "IA reanudada para este chat.");
      loadCustomers();
      loadMessages(c.id);
    });
    right.appendChild(btnPause);

    if (c.wa_me_url) {
      const a = document.createElement("a");
      a.href = c.wa_me_url;
      a.target = "_blank";
      a.rel = "noopener";
      a.className = "btn btn-sm";
      a.textContent = "Abrir wa.me";
      right.appendChild(a);
    }
    header.append(left, right);

    const box = $("chat-messages");
    box.replaceChildren();
    for (const m of data.messages || []) {
      const row = document.createElement("div");
      row.className = `msg-row ${m.sender}`;
      const bubble = document.createElement("div");
      bubble.className = `bubble ${m.sender}`;
      const who = document.createElement("div");
      who.className = "bubble-sender";
      who.textContent = m.sender === "client" ? "Pasajero" : m.sender === "sergio" ? "Sergio (Manual)" : "Bot Monit Tour";
      const body = document.createElement("div");
      body.textContent = m.content;
      bubble.append(who, body);
      row.appendChild(bubble);
      box.appendChild(row);
    }
    box.scrollTop = box.scrollHeight;

    $("manual-reply-input").disabled = false;
    $("manual-reply-btn").disabled = false;
  }

  $("manual-reply-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.isComposing) e.preventDefault();
  });

  $("manual-reply-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const content = $("manual-reply-input").value.trim();
    if (!content || !state.activeCustomerId) return;
    $("manual-reply-btn").disabled = true;
    try {
      await api(`/api/admin/customers/${state.activeCustomerId}/reply`, {
        method: "POST",
        body: JSON.stringify({ content }),
      });
      $("manual-reply-input").value = "";
      await loadMessages(state.activeCustomerId);
      loadCustomers();
    } catch (err) {
      toast(err.message, "err");
    } finally {
      $("manual-reply-btn").disabled = false;
    }
  });

  // 3. Pricing Table
  async function loadPricing() {
    const data = await api("/api/admin/pricing");
    state.pricing = data.pricing_rules || [];
    const tbody = $("pricing-tbody");
    tbody.replaceChildren();

    for (const r of state.pricing) {
      const tr = document.createElement("tr");
      tr.dataset.id = String(r.id);

      const tdZone = document.createElement("td");
      tdZone.dataset.label = "Zona o Servicio";
      tdZone.textContent = r.zone_or_service;

      const tdVeh = document.createElement("td");
      tdVeh.dataset.label = "Vehículo";
      const vBadge = document.createElement("span");
      vBadge.className = "badge badge-muted";
      vBadge.textContent = r.vehicle_type;
      tdVeh.appendChild(vBadge);

      const tdBase = document.createElement("td");
      tdBase.dataset.label = "Tarifa Base";
      tdBase.className = "num";
      const inBase = document.createElement("input");
      inBase.type = "text";
      inBase.inputMode = "numeric";
      inBase.className = "input tabular";
      inBase.style.cssText = "min-height:36px;padding:6px 10px;text-align:right;max-width:140px;";
      inBase.value = String(Math.round(r.base_price));
      inBase.dataset.field = "base_price";
      tdBase.appendChild(inBase);

      const tdKm = document.createElement("td");
      tdKm.dataset.label = "Extra por km";
      tdKm.className = "num";
      const inKm = document.createElement("input");
      inKm.type = "text";
      inKm.inputMode = "numeric";
      inKm.className = "input tabular";
      inKm.style.cssText = "min-height:36px;padding:6px 10px;text-align:right;max-width:120px;";
      inKm.value = String(Math.round(r.per_km_extra));
      inKm.dataset.field = "per_km_extra";
      tdKm.appendChild(inKm);

      const tdCurr = document.createElement("td");
      tdCurr.dataset.label = "Moneda";
      tdCurr.textContent = r.currency;

      tr.append(tdZone, tdVeh, tdBase, tdKm, tdCurr);
      tbody.appendChild(tr);
    }
  }

  $("btn-save-pricing").addEventListener("click", async () => {
    const rows = Array.from($("pricing-tbody").querySelectorAll("tr"));
    const payload = rows.map((tr) => {
      const id = Number(tr.dataset.id);
      const orig = state.pricing.find((p) => p.id === id);
      const base = Number(tr.querySelector('[data-field="base_price"]').value.replace(/[^\d.]/g, "")) || 0;
      const km = Number(tr.querySelector('[data-field="per_km_extra"]').value.replace(/[^\d.]/g, "")) || 0;
      return {
        id,
        zone_or_service: orig.zone_or_service,
        vehicle_type: orig.vehicle_type,
        base_price: base,
        per_km_extra: km,
        currency: orig.currency,
      };
    });
    const btn = $("btn-save-pricing");
    btn.disabled = true;
    try {
      await api("/api/admin/pricing", { method: "PUT", body: JSON.stringify(payload) });
      toast("Lista de precios actualizada al instante.");
      loadPricing();
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  // 4. Drivers & Simulator
  async function loadDrivers() {
    const data = await api("/api/admin/drivers");
    state.drivers = data.drivers || [];
    const list = $("drivers-list");
    list.replaceChildren();
    for (const d of state.drivers) {
      const item = document.createElement("div");
      item.style.cssText = "padding:10px 12px;background:var(--surface-2);border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;";
      const info = document.createElement("div");
      info.innerHTML = `<strong></strong><div class="hint"></div>`;
      const extraVeh = [d.vehicle_model, d.license_plate].filter(Boolean).join(" · ");
      info.querySelector("strong").textContent = `${d.name}${extraVeh ? ` — ${extraVeh}` : ""}`;
      info.querySelector(".hint").textContent = `WhatsApp: ${d.phone || "—"} · Telegram: ${d.telegram_chat_id || "—"}`;
      const b = document.createElement("span");
      b.className = "badge badge-blue";
      b.textContent = d.vehicle_type;
      item.append(info, b);
      list.appendChild(item);
    }
    renderKanban();
  }

  $("driver-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/admin/drivers", {
        method: "POST",
        body: JSON.stringify({
          name: $("drv-name").value.trim(),
          phone: $("drv-phone").value.trim() || null,
          telegram_chat_id: $("drv-tg").value.trim() || null,
          vehicle_type: $("drv-veh").value,
          vehicle_model: $("drv-model").value.trim() || null,
          license_plate: $("drv-plate").value.trim() || null,
        }),
      });
      $("driver-form").reset();
      toast("Chofer agregado.");
      loadDrivers();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  function renderSimBookingSelect() {
    const sel = $("sim-booking");
    const prev = sel.value;
    sel.replaceChildren();
    if (state.bookings.length === 0) {
      const o = document.createElement("option");
      o.value = "";
      o.textContent = "Sin traslados registrados todavía";
      sel.appendChild(o);
      return;
    }
    for (const b of state.bookings) {
      const o = document.createElement("option");
      o.value = String(b.id);
      o.textContent = `#${b.id} · ${b.customer_name} (${b.pickup_address || "?"} → ${b.destination || "?"}) [${b.status}]`;
      if (String(b.id) === prev) o.selected = true;
      sel.appendChild(o);
    }
  }

  document.querySelectorAll("[data-sim]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ev = btn.dataset.sim;
      const bid = $("sim-booking").value ? Number($("sim-booking").value) : null;
      const delayMin = Number($("op-delay-min")?.value || 45) || 45;
      const newEta = ($("op-new-eta")?.value || "19:20 hs").trim();
      btn.disabled = true;
      try {
        const res = await api(`/api/admin/simulate/${ev}`, {
          method: "POST",
          body: JSON.stringify({ booking_id: bid, delay_minutes: delayMin, new_eta: newEta }),
        });
        $("sim-output").textContent = JSON.stringify(res, null, 2);
        toast("Notificación operativa enviada correctamente.");
        loadAll();
      } catch (err) {
        toast(err.message, "err");
      } finally {
        btn.disabled = false;
      }
    });
  });

  // 5. WhatsApp QR & Health
  let allowlistInitialized = false;
  async function refreshWhatsAppAndHealth() {
    try {
      const [health, wa] = await Promise.all([api("/api/health"), api("/api/whatsapp/status")]);
      $("health-json").textContent = JSON.stringify(health, null, 2);

      // Header badges
      const bWa = $("badge-wa");
      if (wa.connected) {
        bWa.className = "badge badge-green";
        bWa.innerHTML = `<span class="dot"></span> WhatsApp: +${wa.phone || "conectado"}`;
      } else if (wa.status === "qr") {
        bWa.className = "badge badge-amber";
        bWa.innerHTML = `<span class="dot"></span> WhatsApp: escaneá QR`;
      } else {
        bWa.className = "badge badge-red";
        bWa.innerHTML = `<span class="dot"></span> WhatsApp: ${wa.status || "offline"}`;
      }

      $("badge-ai").textContent = `IA: ${health.ai.mode === "gemini" ? health.ai.model : "Reglas ES/EN/PT"}`;
      $("badge-tg").textContent = health.telegram.configured
        ? `Telegram: ${health.telegram.polling_active ? "Polling OK" : "Configurado"}`
        : "Telegram: opcional (sin token)";

      // QR box
      const qrBox = $("qr-container");
      qrBox.replaceChildren();
      if (wa.connected) {
        const ok = document.createElement("div");
        ok.className = "badge badge-green";
        ok.textContent = `✅ Conectado como +${wa.phone} (${wa.name || "WhatsApp"})`;
        const hint = document.createElement("p");
        hint.className = "hint";
        hint.style.textAlign = "center";
        hint.textContent = wa.allowlist_only
          ? `Lista blanca ACTIVA (${(wa.allowed_numbers || []).length} número/s habilitado/s). Ningún otro contacto recibirá respuestas automáticas.`
          : "⚠️ Lista blanca DESACTIVADA: responde a cualquier chat individual (ignora grupos).";
        qrBox.append(ok, hint);
      } else if (wa.qr_data_url) {
        const img = document.createElement("img");
        img.src = wa.qr_data_url;
        img.alt = "Código QR para vincular WhatsApp a Monit Tour";
        const p = document.createElement("p");
        p.className = "hint";
        p.textContent = "Abrí WhatsApp en tu celular → Dispositivos vinculados → Vincular dispositivo.";
        qrBox.append(img, p);
      } else {
        const p = document.createElement("p");
        p.className = "hint";
        p.textContent = wa.error
          ? `Puente WhatsApp no responde todavía (${wa.status}). Verificá que wa-bridge esté iniciado.`
          : `Estado actual: ${wa.status}. Esperando QR...`;
        qrBox.appendChild(p);
      }

      if (!allowlistInitialized) {
        $("wa-allowlist-only").checked = wa.allowlist_only !== false;
        $("wa-allowed-numbers").value = (wa.allowed_numbers || []).join("\n");
        allowlistInitialized = true;
      }

      // Render recently ignored contacts with 1-click Authorize button (handles @lid & phone seamlessly)
      const ignored = wa.recent_ignored || [];
      const igBox = $("ignored-box");
      const igList = $("ignored-list");
      igBox.hidden = ignored.length === 0;
      igList.replaceChildren();
      for (const item of ignored) {
        const row = document.createElement("div");
        row.style.cssText = "padding:8px 10px;background:var(--surface-3);border:1px solid rgba(245,158,11,0.45);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;";
        const info = document.createElement("div");
        info.innerHTML = `<strong style="font-size:0.85rem;"></strong><div class="hint"></div>`;
        info.querySelector("strong").textContent = `${item.name || "Contacto"} (${item.phone ? "+" + item.phone : "ID " + item.id})`;
        info.querySelector(".hint").textContent = `"${item.preview}"`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-sm btn-primary";
        btn.textContent = "Autorizar este chat";
        btn.addEventListener("click", async () => {
          const current = $("wa-allowed-numbers").value
            .split(/[\n,;]+/)
            .map((s) => s.replace(/\D/g, ""))
            .filter(Boolean);
          const toAdd = [item.phone, item.raw_id, item.id].filter(Boolean);
          const merged = Array.from(new Set([...current, ...toAdd]));
          $("wa-allowed-numbers").value = merged.join("\n");
          await api("/api/whatsapp/allowlist", {
            method: "PUT",
            body: JSON.stringify({ allowlist_only: $("wa-allowlist-only").checked, allowed_numbers: merged }),
          });
          toast(`Chat autorizado (${item.name || item.id}). Volvé a enviar tu mensaje!`);
          refreshWhatsAppAndHealth();
        });
        row.append(info, btn);
        igList.appendChild(row);
      }
    } catch {}
  }

  $("allowlist-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = $("wa-allowed-numbers").value;
    const nums = raw.split(/[\n,;]+/).map((s) => s.replace(/\D/g, "")).filter(Boolean);
    const only = $("wa-allowlist-only").checked;
    try {
      const res = await api("/api/whatsapp/allowlist", {
        method: "PUT",
        body: JSON.stringify({ allowlist_only: only, allowed_numbers: nums }),
      });
      toast(`Lista blanca actualizada (${res.allowed_numbers.length} número/s).`);
      refreshWhatsAppAndHealth();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("btn-wa-logout").addEventListener("click", async () => {
    try {
      await api("/api/whatsapp/logout", { method: "POST" });
      toast("Sesión de WhatsApp cerrada. Generando nuevo QR...", "warn");
      setTimeout(refreshWhatsAppAndHealth, 1500);
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // 6. Weekly Metrics
  async function loadMetrics() {
    const m = await api("/api/admin/metrics/weekly");
    const grid = $("kpi-grid");
    grid.replaceChildren();
    const cards = [
      ["Consultas totales (7d)", m.total_inquiries],
      ["Fuera de horario (20-08 hs)", m.after_hours_inquiries],
      ["Traslados confirmados", m.confirmed_bookings],
      ["Pendientes de aprobación", m.pending_approvals],
      ["Facturación confirmada est.", formatMoney(m.estimated_confirmed_revenue_ars)],
      ["Vuelos monitoreados", m.flights_tracked],
      ["Ofertas de vuelta (48 hs)", m.return_offers_sent],
      ["Reseñas 4-5★ (Google)", m.positive_reviews_4_5],
      ["Alertas privadas 1-3★", m.private_alerts_1_3],
      ["Horas ahorradas est.", `${m.estimated_hours_saved} hs`],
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
    const res = await api("/api/admin/simulate/weekly_summary", { method: "POST", body: JSON.stringify({}) });
    toast("Resumen semanal generado.");
    $("sim-output").textContent = res.summary_text || JSON.stringify(res, null, 2);
  });

  // Bootstrap
  if (state.token) {
    api("/api/auth/me").then(showCRM).catch(logout);
  }
})();
