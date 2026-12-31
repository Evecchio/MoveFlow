const path = require("path");
const fs = require("fs");
const express = require("express");
const QRCode = require("qrcode");
const pino = require("pino");
const { Boom } = require("@hapi/boom");
const NodeCache = require("@cacheable/node-cache").default || require("@cacheable/node-cache");
const {
  default: makeWASocket,
  DisconnectReason,
  useMultiFileAuthState,
  fetchLatestBaileysVersion,
  downloadMediaMessage,
} = require("@whiskeysockets/baileys");

// Load shared .env from app/.env
const envPath = path.resolve(__dirname, "..", ".env");
if (fs.existsSync(envPath)) {
  require("dotenv").config({ path: envPath });
}

const PORT = parseInt(process.env.WA_BRIDGE_PORT || "3001", 10);
const BACKEND_URL = (process.env.BACKEND_INTERNAL_URL || `http://127.0.0.1:${process.env.BACKEND_PORT || 8000}`).replace(/\/$/, "");
const DATA_DIR = path.resolve(__dirname, "..", "data");
const AUTH_DIR = process.env.WA_AUTH_DIR || path.join(DATA_DIR, "wa_auth");
const ALLOWLIST_FILE = path.join(DATA_DIR, "wa_allowlist.json");
const JID_MAP_FILE = path.join(DATA_DIR, "wa_jid_map.json");
fs.mkdirSync(AUTH_DIR, { recursive: true });
fs.mkdirSync(DATA_DIR, { recursive: true });

function normalizeDigits(raw) {
  return String(raw || "").replace(/\D/g, "");
}

function parseAllowed(raw) {
  return String(raw || "")
    .split(",")
    .map(normalizeDigits)
    .filter(Boolean);
}

let allowlistOnly = String(process.env.WA_ALLOWLIST_ONLY ?? "true").toLowerCase() !== "false";
let allowedNumbers = parseAllowed(process.env.WA_ALLOWED_NUMBERS || "");
const allowSelfChat = String(process.env.WA_ALLOW_SELF_CHAT ?? "true").toLowerCase() !== "false";

// Load persisted allowlist if present
if (fs.existsSync(ALLOWLIST_FILE)) {
  try {
    const saved = JSON.parse(fs.readFileSync(ALLOWLIST_FILE, "utf8"));
    if (typeof saved.allowlist_only === "boolean") allowlistOnly = saved.allowlist_only;
    if (Array.isArray(saved.allowed_numbers)) {
      allowedNumbers = saved.allowed_numbers.map(normalizeDigits).filter(Boolean);
    }
  } catch (err) {
    console.warn("[wa-bridge] No se pudo leer wa_allowlist.json:", err.message);
  }
}

function saveAllowlist() {
  try {
    fs.writeFileSync(
      ALLOWLIST_FILE,
      JSON.stringify({ allowlist_only: allowlistOnly, allowed_numbers: allowedNumbers }, null, 2),
      "utf8"
    );
  } catch (err) {
    console.warn("[wa-bridge] No se pudo guardar wa_allowlist.json:", err.message);
  }
}

let sock = null;
let connectionStatus = "initializing"; // initializing | qr | connected | disconnected | logged_out
let qrDataUrl = null;
let connectedPhone = null;
let connectedName = null;
let lastError = null;
let reconnecting = false;

// LID <-> Phone mapping & reply JID cache (persisted across restarts)
const lidToPhone = new Map();
const replyJidById = new Map();
const recentIgnored = [];

if (fs.existsSync(JID_MAP_FILE)) {
  try {
    const savedMap = JSON.parse(fs.readFileSync(JID_MAP_FILE, "utf8"));
    for (const [k, v] of Object.entries(savedMap.lidToPhone || {})) lidToPhone.set(k, v);
    for (const [k, v] of Object.entries(savedMap.replyJidById || {})) replyJidById.set(k, v);
  } catch {}
}

function saveJidMap() {
  try {
    fs.writeFileSync(
      JID_MAP_FILE,
      JSON.stringify(
        {
          lidToPhone: Object.fromEntries(lidToPhone),
          replyJidById: Object.fromEntries(replyJidById),
        },
        null,
        2
      ),
      "utf8"
    );
  } catch {}
}

function recordIgnored(entry) {
  const idx = recentIgnored.findIndex((x) => x.id === entry.id);
  if (idx >= 0) recentIgnored.splice(idx, 1);
  recentIgnored.unshift(entry);
  if (recentIgnored.length > 8) recentIgnored.pop();
}

// Track message IDs sent by this bridge so self-chat tests NEVER loop
const sentMessageIds = new Set();
const messageStore = new Map();
function rememberMessage(id, msgContent) {
  if (!id || !msgContent) return;
  messageStore.set(id, msgContent);
  if (messageStore.size > 500) {
    const first = messageStore.keys().next().value;
    messageStore.delete(first);
  }
}
function rememberSentId(id, msgContent) {
  if (!id) return;
  sentMessageIds.add(id);
  if (msgContent) rememberMessage(id, msgContent);
  if (sentMessageIds.size > 600) {
    const first = sentMessageIds.values().next().value;
    sentMessageIds.delete(first);
  }
}

function numbersMatch(incomingDigits, allowedDigits) {
  if (!incomingDigits || !allowedDigits) return false;
  if (incomingDigits === allowedDigits) return true;
  // Match last 10 digits for Argentina +54 9 11... vs 5411... vs 11...
  if (incomingDigits.length >= 10 && allowedDigits.length >= 10) {
    return incomingDigits.slice(-10) === allowedDigits.slice(-10);
  }
  return false;
}

function isAllowedAny(candidates) {
  if (!allowlistOnly) return true;
  if (allowedNumbers.length === 0) return false;
  return candidates.some((cand) => allowedNumbers.some((allowed) => numbersMatch(cand, allowed)));
}

function unwrapMessage(rawMsg) {
  let m = rawMsg || {};
  for (let i = 0; i < 4; i++) {
    if (m.ephemeralMessage?.message) m = m.ephemeralMessage.message;
    else if (m.viewOnceMessage?.message) m = m.viewOnceMessage.message;
    else if (m.viewOnceMessageV2?.message) m = m.viewOnceMessageV2.message;
    else if (m.viewOnceMessageV2Extension?.message) m = m.viewOnceMessageV2Extension.message;
    else if (m.documentWithCaptionMessage?.message) m = m.documentWithCaptionMessage.message;
    else if (m.editedMessage?.message) m = m.editedMessage.message;
    else break;
  }
  return m;
}

function extractText(msg) {
  const m = unwrapMessage(msg.message);
  return (
    m.conversation ||
    m.extendedTextMessage?.text ||
    m.imageMessage?.caption ||
    m.videoMessage?.caption ||
    m.buttonsResponseMessage?.selectedDisplayText ||
    m.listResponseMessage?.title ||
    ""
  ).trim();
}

async function resolveSenderInfo(msg) {
  const remoteJid = msg.key.remoteJid || "";
  const altJid = msg.key.remoteJidAlt || msg.key.senderPn || msg.key.participantAlt || "";
  const rawDigits = normalizeDigits(remoteJid.split("@")[0].split(":")[0]);
  let phoneDigits = remoteJid.endsWith("@s.whatsapp.net") ? rawDigits : "";

  if (!phoneDigits && altJid && altJid.includes("@s.whatsapp.net")) {
    phoneDigits = normalizeDigits(altJid.split("@")[0].split(":")[0]);
  }
  if (!phoneDigits && remoteJid.endsWith("@lid")) {
    if (lidToPhone.has(rawDigits)) {
      phoneDigits = lidToPhone.get(rawDigits);
    } else if (sock?.signalRepository?.lidMapping?.getPNForLID) {
      try {
        const pn = await sock.signalRepository.lidMapping.getPNForLID(remoteJid);
        if (pn) {
          phoneDigits = normalizeDigits(String(pn).split("@")[0].split(":")[0]);
          if (phoneDigits) lidToPhone.set(rawDigits, phoneDigits);
        }
      } catch {}
    }
  }

  if (phoneDigits && remoteJid.endsWith("@lid")) {
    lidToPhone.set(rawDigits, phoneDigits);
  }

  const effectiveId = phoneDigits || rawDigits;
  // Cache exact reply JID for both effectiveId and rawDigits
  if (effectiveId) replyJidById.set(effectiveId, remoteJid);
  if (rawDigits) replyJidById.set(rawDigits, remoteJid);
  saveJidMap();

  return {
    remoteJid,
    rawDigits,
    phoneDigits,
    effectiveId,
    candidates: [phoneDigits, rawDigits].filter(Boolean),
  };
}

function indexContacts(contacts) {
  for (const c of contacts || []) {
    const id = c?.id || "";
    const lid = c?.lid || "";
    if (id.endsWith("@s.whatsapp.net") && lid.endsWith("@lid")) {
      const pn = normalizeDigits(id.split("@")[0].split(":")[0]);
      const lidDigits = normalizeDigits(lid.split("@")[0].split(":")[0]);
      if (pn && lidDigits) lidToPhone.set(lidDigits, pn);
    }
  }
}

const msgRetryCounterCache = new NodeCache({ stdTTL: 600, checkperiod: 120 });

async function startSocket() {
  if (reconnecting) return;
  reconnecting = true;
  try {
    const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
    let version;
    try {
      const latest = await fetchLatestBaileysVersion();
      version = latest.version;
    } catch {
      version = undefined;
    }

    const logger = pino({ level: "warn" });
    sock = makeWASocket({
      version,
      auth: state,
      logger,
      msgRetryCounterCache,
      browser: ["Monit Tour Local", "Chrome", "124.0"],
      syncFullHistory: false,
      markOnlineOnConnect: true,
      getMessage: async (key) => {
        return messageStore.get(key?.id) || undefined;
      },
    });

    sock.ev.on("creds.update", saveCreds);
    sock.ev.on("contacts.upsert", indexContacts);
    sock.ev.on("contacts.update", indexContacts);

    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;
      if (qr) {
        connectionStatus = "qr";
        connectedPhone = null;
        lastError = null;
        try {
          qrDataUrl = await QRCode.toDataURL(qr, { width: 320, margin: 2 });
        } catch (err) {
          lastError = String(err);
        }
        console.log("[wa-bridge] Nuevo QR disponible en el Panel CRM (http://localhost:8000).");
      }

      if (connection === "open") {
        connectionStatus = "connected";
        qrDataUrl = null;
        lastError = null;
        const me = sock.user || {};
        connectedPhone = normalizeDigits((me.id || "").split(":")[0]);
        connectedName = me.name || "WhatsApp Conectado";
        if (me.lid && connectedPhone) {
          const ownLid = normalizeDigits(String(me.lid).split("@")[0].split(":")[0]);
          if (ownLid) lidToPhone.set(ownLid, connectedPhone);
        }
        console.log(`[wa-bridge] Conectado a WhatsApp como +${connectedPhone} (${connectedName}).`);
      }

      if (connection === "close") {
        const statusCode = new Boom(lastDisconnect?.error)?.output?.statusCode;
        const isLoggedOut = statusCode === DisconnectReason.loggedOut;
        connectionStatus = isLoggedOut ? "logged_out" : "disconnected";
        connectedPhone = null;
        qrDataUrl = null;
        lastError = lastDisconnect?.error?.message || `Desconectado (${statusCode || "unknown"})`;
        console.log(`[wa-bridge] Conexión cerrada (${statusCode}). loggedOut=${isLoggedOut}`);
        if (!isLoggedOut) {
          setTimeout(() => {
            reconnecting = false;
            startSocket();
          }, 3000);
        } else {
          console.log("[wa-bridge] Sesión expirada/desvinculada (401). Limpiando credenciales y generando nuevo QR automáticamente...");
          try {
            if (sock) {
              sock.ev.removeAllListeners();
              sock = null;
            }
            fs.rmSync(AUTH_DIR, { recursive: true, force: true });
            fs.mkdirSync(AUTH_DIR, { recursive: true });
          } catch (cleanErr) {
            console.warn("[wa-bridge] Error limpiando wa_auth:", cleanErr.message);
          }
          setTimeout(() => {
            reconnecting = false;
            startSocket();
          }, 1500);
        }
      }
    });

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      if (type !== "notify") return;
      for (const msg of messages) {
        try {
          if (!msg.message) {
            console.log(
              `[wa-bridge] Evento sin payload descifrado de ${msg.key.remoteJid} id=${msg.key.id} stub=${msg.messageStubType || "none"} params=${JSON.stringify(msg.messageStubParameters || [])}`
            );
            continue;
          }
          rememberMessage(msg.key.id, msg.message);
          const unwrapped = unwrapMessage(msg.message);
          const remoteJid = msg.key.remoteJid || "";
          if (
            !remoteJid ||
            remoteJid.endsWith("@g.us") ||
            remoteJid === "status@broadcast" ||
            remoteJid.endsWith("@newsletter")
          ) {
            continue;
          }

          if (sentMessageIds.has(msg.key.id)) {
            continue;
          }

          const sender = await resolveSenderInfo(msg);
          const ownDigits = connectedPhone || "";
          const isSelfChat = Boolean(
            ownDigits && sender.candidates.some((c) => numbersMatch(c, ownDigits))
          );

          if (msg.key.fromMe) {
            if (!(allowSelfChat && isSelfChat)) {
              continue;
            }
          }

          const text = extractText(msg);
          let audioBase64 = null;
          let audioMime = null;

          if (!isAllowedAny(sender.candidates)) {
            console.log(
              `[wa-bridge] Ignorado jid=${sender.remoteJid} phone=${sender.phoneDigits || "n/a"} raw=${sender.rawDigits} (fuera de WA_ALLOWED_NUMBERS=[${allowedNumbers.join(",")}]).`
            );
            recordIgnored({
              id: sender.effectiveId,
              raw_id: sender.rawDigits,
              phone: sender.phoneDigits || null,
              jid: sender.remoteJid,
              name: msg.pushName || "Contacto WhatsApp",
              preview: (text || (msg.message.audioMessage ? "🎤 Nota de voz" : "(mensaje)")).slice(0, 80),
              at: new Date().toISOString(),
            });
            continue;
          }

          if (unwrapped.audioMessage) {
            try {
              const buffer = await downloadMediaMessage(msg, "buffer", {}, { logger });
              audioBase64 = buffer.toString("base64");
              audioMime = unwrapped.audioMessage.mimetype || "audio/ogg";
            } catch (err) {
              console.error("[wa-bridge] Error descargando audio:", err.message);
            }
          }

          if (!text && !audioBase64) continue;

          console.log(`[wa-bridge] Mensaje entrante de +${sender.effectiveId} (${sender.remoteJid}): ${text || "[audio]"}`);
          const resp = await fetch(`${BACKEND_URL}/api/whatsapp/incoming`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              phone: sender.effectiveId,
              name: msg.pushName || null,
              text,
              audio_base64: audioBase64,
              audio_mime: audioMime,
            }),
          });
          if (!resp.ok) {
            console.error("[wa-bridge] Backend respondió error:", resp.status, await resp.text());
          }
        } catch (err) {
          console.error("[wa-bridge] Error procesando mensaje:", err.message);
        }
      }
    });
  } catch (err) {
    lastError = err.message;
    console.error("[wa-bridge] Error iniciando socket:", err.message);
  } finally {
    reconnecting = false;
  }
}

const app = express();
app.use(express.json({ limit: "15mb" }));

app.get("/status", (_req, res) => {
  res.json({
    reachable: true,
    connected: connectionStatus === "connected",
    status: connectionStatus,
    qr_data_url: qrDataUrl,
    phone: connectedPhone,
    name: connectedName,
    allowlist_only: allowlistOnly,
    allowed_numbers: allowedNumbers,
    allow_self_chat: allowSelfChat,
    recent_ignored: recentIgnored,
    last_error: lastError,
  });
});

app.put("/allowlist", (req, res) => {
  allowlistOnly = req.body.allowlist_only !== false;
  allowedNumbers = Array.isArray(req.body.allowed_numbers)
    ? req.body.allowed_numbers.map(normalizeDigits).filter(Boolean)
    : parseAllowed(req.body.allowed_numbers);
  saveAllowlist();
  // Remove newly allowed entries from recentIgnored
  for (let i = recentIgnored.length - 1; i >= 0; i--) {
    const cands = [recentIgnored[i].phone, recentIgnored[i].raw_id, recentIgnored[i].id].filter(Boolean);
    if (isAllowedAny(cands)) recentIgnored.splice(i, 1);
  }
  console.log(`[wa-bridge] Allowlist actualizada y guardada: only=${allowlistOnly}, numbers=${allowedNumbers.join(",")}`);
  res.json({
    ok: true,
    allowlist_only: allowlistOnly,
    allowed_numbers: allowedNumbers,
  });
});

app.post("/send", async (req, res) => {
  const digits = normalizeDigits(req.body.phone);
  const text = String(req.body.text || "").trim();
  const bypassAllowlist = req.body.bypass_allowlist === true;
  if (!digits || !text) {
    return res.status(400).json({ ok: false, error: "phone y text son obligatorios" });
  }
  if (!sock || connectionStatus !== "connected") {
    return res.status(503).json({ ok: false, error: "WhatsApp no está conectado todavía" });
  }
  const primaryJid = replyJidById.get(digits) || `${digits}@s.whatsapp.net`;
  const altPhone = lidToPhone.get(digits);
  if (!bypassAllowlist && !isAllowedAny([digits, altPhone].filter(Boolean))) {
    return res.status(403).json({
      ok: false,
      error: `Número +${digits} bloqueado por WA_ALLOWLIST_ONLY. Agregalo en la lista blanca del Panel CRM.`,
    });
  }
  const jidCandidates = Array.from(
    new Set([primaryJid, `${digits}@s.whatsapp.net`, altPhone ? `${altPhone}@s.whatsapp.net` : null].filter(Boolean))
  );
  let lastSendErr = null;
  for (const targetJid of jidCandidates) {
    try {
      const sent = await sock.sendMessage(targetJid, { text });
      if (sent?.key?.id) rememberSentId(sent.key.id, sent.message);
      replyJidById.set(digits, targetJid);
      saveJidMap();
      return res.json({ ok: true, id: sent?.key?.id || null, jid: targetJid });
    } catch (err) {
      lastSendErr = err;
      console.warn(`[wa-bridge] Error enviando a ${targetJid}: ${err.message}`);
    }
  }
  return res.status(500).json({ ok: false, error: lastSendErr ? lastSendErr.message : "Error enviando mensaje" });
});

app.post("/logout", async (_req, res) => {
  try {
    if (sock) {
      try {
        await sock.logout();
      } catch {
        // ignore if already disconnected
      }
      sock = null;
    }
    fs.rmSync(AUTH_DIR, { recursive: true, force: true });
    fs.mkdirSync(AUTH_DIR, { recursive: true });
    connectionStatus = "initializing";
    connectedPhone = null;
    qrDataUrl = null;
    reconnecting = false;
    setTimeout(() => startSocket(), 800);
    res.json({ ok: true, message: "Sesión cerrada. Generando nuevo QR..." });
  } catch (err) {
    res.status(500).json({ ok: false, error: err.message });
  }
});

app.listen(PORT, "0.0.0.0", () => {
  console.log(`[wa-bridge] Escuchando en http://127.0.0.1:${PORT} (Backend: ${BACKEND_URL})`);
  startSocket();
});
