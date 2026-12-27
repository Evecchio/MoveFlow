# Changelog — Proyecto Monit Tour

Todos los cambios relevantes del proyecto (comercial, arquitectura y aplicación) se registran en este archivo.
El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y sirve tanto para el historial en Git como para los snapshots hacia NotebookLM.

## [Unreleased]

## [0.1.0-baseline] - 2026-12-27
### Agregado
- **Repositorio Git local y flujo híbrido con NotebookLM:**
  - `.gitignore` protegiendo credenciales (`app/.env`), sesiones de WhatsApp (`app/data/wa_auth/`), base SQLite en vivo, backups, entornos virtuales y videos `.mp4`.
  - `DECISIONS.md` con el registro inicial de decisiones arquitectónicas (ADRs).
  - `scripts/build_notebooklm_snapshot.ps1` para compilar un snapshot Markdown limpio y versionado desde Git hacia el cuaderno de NotebookLM.
- **Aplicación Central Operativa 24/7 (`app/`):**
  - Backend FastAPI (`app/backend/`) con arquitectura neuro-simbólica: motor determinístico de tarifas y asignación de vehículos (`pricing_engine.py`, `driver_recommender.py`), orquestador IA ES/EN/PT con transcripción de audios (`ai_orchestrator.py`), scheduler de recordatorios 24h/3h, alertas de demora de vuelo, oferta de vuelta 48h y métricas semanales (`scheduler.py`).
  - Integración Telegram con topics por cliente y aprobaciones inline (`telegram_service.py`).
  - Puente WhatsApp QR en Node.js (`app/wa-bridge/`) con lista blanca estricta, bloqueo de grupos/estados y soporte de auto-chat de pruebas.
  - Panel CRM Web + demo de widget web en vivo con WebSockets (`app/frontend/`).
  - Scripts de arranque, autoinicio en Windows, backups `.sql.gz`, Docker Compose y suite de pruebas E2E (`app/test_e2e.py`).
- **Documentación comercial, onboarding y plan técnico:**
  - `01_comercial/`: propuesta ejecutiva, pricing Argentina, guiones de venta, presentación PDF y cuestionario de relevamiento.
  - `02_videos_y_demo/`: demo interactiva HTML autocontenida y videos de presentación.
  - `03_onboarding_meta/`: guía de llamada Meta de 15 min y comparativa de coexistencia.
  - `04_plan_tecnico/`: arquitectura en 2 entornos y cronograma de 14 días.
