# Registro de Decisiones de Arquitectura (ADRs)

---

## ADR-001: Separación Neuro-Simbólica y Doble Entorno Operativo
- **Estado:** Aceptada
- **Fecha:** 2026-12-26
- **Contexto:** Evitar alucinaciones en tarifas y separar los chats de pasajeros de la coordinación interna de la agencia.
- **Decisión:** Usar IA (Gemini 2.5 Flash) únicamente para voz, idioma y comprensión NLU. Resolver cotizaciones y asignación de vehículos de forma 100% determinística en Python (`pricing_engine.py`).

---

## ADR-002: Edición PC Local como Demo y Paso Previo a VPS
- **Estado:** Aceptada
- **Fecha:** 2026-12-27
- **Contexto:** Permitir pruebas inmediatas sin costos de servidores ni demoras en la verificación de Meta.
- **Decisión:** Implementar la app en `app/` corriendo en la PC local con FastAPI, SQLite (`monit_tour.db`), puente WhatsApp QR con lista blanca y scripts `setup_and_run.ps1` preparados para migrar a VPS con Docker.

---

## ADR-003: Flujo Híbrido Git Local + NotebookLM
- **Estado:** Aceptada
- **Fecha:** 2026-12-27
- **Contexto:** Preservar la memoria semántica del proyecto entre sesiones.
- **Decisión:** Git local es la fuente de verdad del código y los documentos. NotebookLM (`125e37a5-09f3-4d17-ac25-41a192502d66`) se sincroniza mediante snapshots consolidados en `.notebooklm_snapshots/`.
