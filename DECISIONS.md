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
