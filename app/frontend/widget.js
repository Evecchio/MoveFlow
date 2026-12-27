/**
 * Monit Tour — Widget de Chat Embebible 24/7 (ES / EN / PT + Audio + WebSockets)
 * Uso: <script src="http://localhost:8000/widget.js" data-api="http://localhost:8000"></script>
 */
(() => {
  const scriptEl = document.currentScript;
  const API_BASE = (scriptEl?.dataset?.api || location.origin).replace(/\/$/, "");
  const SESSION_KEY = "monit_tour_widget_session_id";
  let sessionId = localStorage.getItem(SESSION_KEY);
  if (!sessionId) {
    sessionId = "web_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
    localStorage.setItem(SESSION_KEY, sessionId);
  }

  const host = document.createElement("div");
  host.id = "monit-tour-widget-host";
  document.body.appendChild(host);
  const shadow = host.attachShadow({ mode: "open" });

  shadow.innerHTML = `
    <style>
      :host { all: initial; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif; }
      .fab {
        position: fixed; right: 20px; bottom: 20px; z-index: 99999;
        background: #22c55e; color: #052e16; border: 0; border-radius: 999px;
        padding: 12px 18px; font-weight: 700; font-size: 14px; cursor: pointer;
        box-shadow: 0 10px 25px rgba(0,0,0,0.35); display: flex; align-items: center; gap: 8px;
      }
      .fab:hover { background: #4ade80; }
      .panel {
        position: fixed; right: 20px; bottom: 76px; z-index: 99999;
        width: min(370px, calc(100vw - 32px)); height: 500px;
        background: #0f172a; color: #f8fafc; border: 1px solid #334155;
        border-radius: 16px; box-shadow: 0 18px 45px rgba(0,0,0,0.5);
        display: flex; flex-direction: column; overflow: hidden;
      }
      .panel[hidden] { display: none; }
      .head {
        background: #1e293b; padding: 12px 14px; border-bottom: 1px solid #334155;
        display: flex; justify-content: space-between; align-items: center; gap: 8px;
      }
      .head strong { font-size: 14px; display: block; }
      .head small { font-size: 11px; color: #94a3b8; }
      .close { background: transparent; border: 0; color: #cbd5e1; font-size: 18px; cursor: pointer; padding: 4px 8px; }
      .msgs {
        flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px;
        background: #0b1220;
      }
      .row { display: flex; }
      .row.client { justify-content: flex-end; }
      .row.bot, .row.sergio { justify-content: flex-start; }
      .bubble {
        max-width: 85%; padding: 9px 11px; border-radius: 12px; font-size: 13px;
        line-height: 1.45; white-space: pre-wrap; word-break: break-word;
      }
      .bubble.client { background: #14532d; border: 1px solid #166534; border-top-right-radius: 4px; }
      .bubble.bot { background: #1e293b; border: 1px solid #334155; border-top-left-radius: 4px; }
      .bubble.sergio { background: #0c4a6e; border: 1px solid #0369a1; border-top-left-radius: 4px; }
      .form { display: flex; gap: 6px; padding: 10px; background: #1e293b; border-top: 1px solid #334155; }
      .input {
        flex: 1; min-width: 0; padding: 9px 10px; border-radius: 8px; border: 1px solid #334155;
        background: #0b1220; color: #f8fafc; font-size: 14px;
      }
      .btn {
        padding: 8px 12px; border-radius: 8px; border: 0; cursor: pointer; font-weight: 700; font-size: 13px;
        background: #22c55e; color: #052e16;
      }
      .btn-mic { background: #334155; color: #f8fafc; }
      .btn-mic.rec { background: #ef4444; color: #fff; }
    </style>
    <button type="button" class="fab" id="fab" aria-expanded="false">🚘 Cotizar Traslado 24/7</button>
    <section class="panel" id="panel" hidden aria-label="Chat de Monit Tour">
      <div class="head">
        <div>
          <strong>Monit Tour Buenos Aires</strong>
          <small>Cotización 24/7 · ES / EN / PT · Sesión aislada</small>
        </div>
        <button type="button" class="close" id="close" aria-label="Cerrar chat">×</button>
      </div>
      <div class="msgs" id="msgs" aria-live="polite"></div>
      <form class="form" id="form">
        <button type="button" class="btn btn-mic" id="mic" title="Grabar audio" aria-label="Grabar nota de voz">🎤</button>
        <input type="text" class="input" id="input" placeholder="Escribí tu traslado (origen, destino, pax...)" autocomplete="off" />
        <button type="submit" class="btn" id="send">Enviar</button>
      </form>
    </section>
  `;

  const fab = shadow.getElementById("fab");
  const panel = shadow.getElementById("panel");
  const closeBtn = shadow.getElementById("close");
  const msgsEl = shadow.getElementById("msgs");
  const form = shadow.getElementById("form");
  const input = shadow.getElementById("input");
  const micBtn = shadow.getElementById("mic");

  const renderedIds = new Set();
  function appendMsg(m) {
    if (m.id && renderedIds.has(m.id)) return;
    if (m.id) renderedIds.add(m.id);
    const row = document.createElement("div");
    row.className = `row ${m.sender}`;
    const b = document.createElement("div");
    b.className = `bubble ${m.sender}`;
    b.textContent = m.content;
    row.appendChild(b);
    msgsEl.appendChild(row);
    msgsEl.scrollTop = msgsEl.scrollHeight;
  }

  let ws = null;
  function connectWS() {
    const proto = API_BASE.startsWith("https") ? "wss:" : "ws:";
    const hostPort = API_BASE.replace(/^https?:\/\//, "");
    ws = new WebSocket(`${proto}//${hostPort}/ws/chat/${encodeURIComponent(sessionId)}`);
    ws.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.type === "message" && data.message) appendMsg(data.message);
      } catch {}
    };
    ws.onclose = () => setTimeout(connectWS, 4000);
  }

  async function loadHistory() {
    const resp = await fetch(`${API_BASE}/api/chat/history/${encodeURIComponent(sessionId)}`);
    const data = await resp.json();
    msgsEl.replaceChildren();
    renderedIds.clear();
    if (!data.messages || data.messages.length === 0) {
      appendMsg({
        sender: "bot",
        content: "¡Hola! Soy el asistente 24/7 de Monit Tour Buenos Aires. Decime origen, destino, fecha/hora, pasajeros y valijas para cotizar tu traslado en el acto.",
      });
    } else {
      data.messages.forEach(appendMsg);
    }
  }

  function togglePanel(open) {
    panel.hidden = !open;
    fab.setAttribute("aria-expanded", String(open));
    if (open) {
      loadHistory();
      if (!ws) connectWS();
      input.focus();
    }
  }

  fab.addEventListener("click", () => togglePanel(panel.hidden));
  closeBtn.addEventListener("click", () => togglePanel(false));

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.isComposing) e.preventDefault();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const content = input.value.trim();
    if (!content) return;
    input.value = "";
    appendMsg({ sender: "client", content });
    try {
      await fetch(`${API_BASE}/api/chat/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, content, channel: "web" }),
      });
    } catch {
      appendMsg({ sender: "bot", content: "No pudimos conectar con el servidor local. Verificá que Monit Tour esté encendido." });
    }
  });

  // Voice recording support (WebM audio upload)
  let recorder = null;
  let chunks = [];
  micBtn.addEventListener("click", async () => {
    if (recorder && recorder.state === "recording") {
      recorder.stop();
      micBtn.classList.remove("rec");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recorder = new MediaRecorder(stream);
      chunks = [];
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks, { type: "audio/webm" });
        appendMsg({ sender: "client", content: "🎤 Nota de voz enviada..." });
        const fd = new FormData();
        fd.append("session_id", sessionId);
        fd.append("channel", "web");
        fd.append("audio", blob, "nota.webm");
        await fetch(`${API_BASE}/api/chat/message`, { method: "POST", body: fd });
      };
      recorder.start();
      micBtn.classList.add("rec");
    } catch {
      appendMsg({ sender: "bot", content: "No se pudo acceder al micrófono. Podés escribir tu consulta por texto." });
    }
  });
})();
