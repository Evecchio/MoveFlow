# Registro de Decisiones de Arquitectura (ADRs) — Monit Tour

Este documento registra el **por qué** detrás de las decisiones clave del proyecto. Se mantiene versionado en Git y se sincroniza con NotebookLM en cada snapshot para preservar la memoria técnica entre sesiones.

---

## ADR-001: Separación Neuro-Simbólica y Doble Entorno Operativo
- **Estado:** Aceptada
- **Fecha:** 2026-12-26
- **Contexto:** Una agencia de traslados 24/7 no puede tolerar alucinaciones en precios, errores de capacidad de vehículos ni cruces entre chats de pasajeros y coordinación interna.
- **Decisión:**
  - Separar estrictamente el **Entorno Externo** (WhatsApp/Web orientado al pasajero) del **Entorno Interno** (Panel CRM + Telegram de Sergio y notificaciones a choferes).
  - Usar IA (Gemini Flash) únicamente para transcripción de audios, detección de idioma (ES/EN/PT) y redacción natural; resolver tarifas, asignación de vehículos y bloqueos (>50 km / viajes especiales) de forma 100% determinística en Python (`pricing_engine.py`, `driver_recommender.py`).
- **Consecuencias:** Cero errores de cotización; el sistema sigue operando con motor determinístico incluso si falta `GEMINI_API_KEY`.

---

## ADR-002: Edición PC Local (WhatsApp QR + SQLite) como Demo y Paso Previo a Producción
- **Estado:** Aceptada
- **Fecha:** 2026-12-27
- **Contexto:** Necesitamos validar el flujo end-to-end y mostrarlo funcionando en vivo sin depender inicialmente de alta en Meta Cloud API, n8n ni un VPS pago.
- **Decisión:**
  - Implementar la app autocontenida en `app/` corriendo en PC local con FastAPI + SQLite (`monit_tour.db`), puente `wa-bridge` por QR con **lista blanca estricta** (`WA_ALLOW_SELF_CHAT=true` para pruebas seguras) y `docker-compose.yml` listo para migrar a Docker Desktop o VPS.
  - Incluir backups restaurables `.sql.gz` (`backup.ps1` / `backup.sh`) y pruebas E2E (`test_e2e.py`).
- **Consecuencias:** Cero fricción para demos y pruebas locales; transición directa a producción con Meta Cloud API y VPS al cerrar el acuerdo con Sergio.

---

## ADR-003: Flujo Híbrido Git Local + NotebookLM
- **Estado:** Aceptada
- **Fecha:** 2026-12-27
- **Contexto:** Queremos combinar versionado exacto de código/archivos con consulta semántica y síntesis sobre todo el proyecto en NotebookLM.
- **Decisión:**
  - **Git local (`main`)** es la única fuente de verdad del código, diffs, tags y documentación viva.
  - **NotebookLM** (*Propuesta Monit Tour — Solución Operativa 24/7*, ID `125e37a5-09f3-4d17-ac25-41a192502d66`) funciona como capa de conocimiento semántico alimentada por un único snapshot consolidado (`[SNAPSHOT VIVO]`) generado desde Git vía `scripts/build_notebooklm_snapshot.ps1`.
  - Los secretos (`.env`, `wa_auth`), la base de datos en vivo y los videos `.mp4` quedan excluidos de Git y jamás se incluyen en los snapshots de NotebookLM.
- **Consecuencias:** Historial determinístico y liviano en Git, y contexto técnico siempre actualizado en NotebookLM sin saturar el límite de fuentes.

---

## ADR-004: App Android Nativa vía TWA (Bubblewrap) sin Google Play + VPS con `nip.io`
- **Estado:** Aceptada
- **Fecha:** 2026-12-30
- **Contexto:** La PWA servida por Cloudflare Quick Tunnel cambiaba de URL en cada reinicio y dependía de que la PC local estuviera encendida, rompiendo la app instalada en el celular. Además se requiere distribuir una app Android estable sin pasar por Google Play ni comprar dominio propio por ahora.
- **Decisión:**
  - Alojar la Central Operativa 24/7 en un VPS Linux con `docker-compose.yml` + Caddy HTTPS automático usando `<IP_VPS>.nip.io` (con `<IP_VPS>.sslip.io` como respaldo ante eventuales límites de Let's Encrypt).
  - Empaquetar la PWA como **APK Android nativo (TWA)** (`ar.com.monittour.central`) mediante `@bubblewrap/core` y `scripts/build_android_apk.ps1`, firmado con keystore propio (fuera de Git).
  - Servir `/.well-known/assetlinks.json`, `/api/app/version`, `/app` (página de descarga) y `/app/monit-tour.apk` desde el propio backend FastAPI, con detección de nuevas versiones dentro de la app.
  - En iOS mantener la instalación PWA vía Safari ("Agregar a pantalla de inicio"), dado que Apple no permite sideloading fuera del App Store.
- **Consecuencias:** Cero dependencia de Google Play, conservación intacta de Web Push (VAPID) sin migrar a Firebase/FCM, actualizaciones instantáneas de la interfaz web y despliegue reproducible en 1 comando.
