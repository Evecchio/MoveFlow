# Changelog — Proyecto Monit Tour

Todos los cambios relevantes del proyecto (comercial, arquitectura y aplicación) se registran en este archivo.
El formato está basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y sirve tanto para el historial en Git como para los snapshots hacia NotebookLM.

## [Unreleased]
## [2.1.1] - 2026-12-31
### Agregado y Corregido
- **Selector desplegable de modelos Gemini reales (`moveflow_router.py`, `DriversAndSettingsScreens.kt`, `MonitApi.kt`, `Models.kt`):**
  - Nuevo endpoint `POST /api/admin/integrations/gemini/models` que consulta en vivo la API de Google Gemini (`v1/models` y `v1beta/models`) usando la clave BYOK de la empresa y devuelve únicamente los modelos disponibles con soporte `generateContent`.
  - Nuevo menú desplegable nativo (`ExposedDropdownMenuBox`) en **Ajustes → Servicios → IA Gemini → Configurar** con carga automática y botón *"Cargar modelos disponibles"*.
  - Actualizado el modelo por defecto de `gemini-2.5-flash` (deprecado para claves nuevas) a `gemini-3.5-flash-lite` en `app/backend/config.py`.
- **Corrección de superposición del teclado en Android 15 (`MainActivity.kt`):**
  - Aplicado `.consumeWindowInsets(padding).imePadding()` al contenido del `Scaffold` y ocultamiento dinámico de la `NavigationBar` mientras el teclado virtual está abierto (`WindowInsets.ime`), dejando el campo de texto completamente visible en **Asistente** y **CRM → Chats**.

## [2.1.0] - 2026-12-31
### Agregado
- **Asistente Agéntico Total (`AgentScreen.kt`, `agent_copilot.py`, `agent_router.py`):**
  - Nueva 5.ª pestaña **Asistente** en la app Android nativa con historial de conversaciones por empresa/usuario, chips de sugerencias rápidas, dictado por voz nativo (`RecognizerIntent`) y badges de herramientas consultadas.
  - Más de 25 herramientas (Gemini Function Calling BYOK) cubriendo **Reservas**, **CRM y WhatsApp**, **Choferes**, **Tarifario puntual y ajuste porcentual masivo**, **Ajustes/Marca** y **Salud del VPS/WhatsApp** (con acceso directo nativo seguro a `ServerSetupScreen`, `WhatsappQrDialog` y `PricingManagerScreen` sin exponer claves SSH al LLM).
  - **Confirmación Humana con Preview (`AgentPendingAction`):** tarjetas interactivas con tabla Antes → Después o simulación antes de ejecutar cualquier cambio o envío externo.
- **Entrenamiento y Simulación del Estilo del Bot de Clientes (`TenantBotConfig`, `ai_orchestrator.py`):**
  - Reglas de estilo configurables por empresa con detección automática de primer saludo vs. respuestas de seguimiento concisas (`is_first_bot_reply`), simulación en vivo Turno 1 / Turno 2 y rollback a versión anterior desde el Asistente.
- **Seguridad Biométrica / PIN Opcional (`BiometricHelper.kt`, `MainActivity.kt`):**
  - Protección opcional con huella, rostro o PIN del teléfono (`androidx.biometric`) configurable desde *Ajustes → General* para **bloquear la app al abrir** y/o **confirmar acciones del Asistente**.
- **Pruebas E2E (`app/test_agent_e2e.py`):** cobertura de aislamiento multi-tenant del Asistente, simulación y versionado de estilo del bot, ajuste masivo de tarifas con confirmación y cancelación segura.

## [2.0.0] - 2026-12-31
### Agregado
- **Lanzamiento a Producción — MoveFlow v2.0.0:**
  - **Seguridad y resiliencia:** rate-limit en `/api/auth/login` y `/api/auth/register-tenant`, cabeceras HTTPS endurecidas en `app/Caddyfile` (`HSTS`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) y backups automáticos diarios con retención de 14 días en VPS.
  - **Autoservicio 100% móvil (sin PC):** visor nativo de **WhatsApp QR** con reconexión/desvinculación (`WhatsappQrDialog`), **Editor de Tarifario** completo en vivo (`PricingManagerScreen`) y **Cambio de contraseña** desde *Ajustes → General*.
  - **Repositorio público en GitHub (`Evecchio/MoveFlow`):** instalador universal `app/install_moveflow.sh` y `cloud-init` conectados a la URL real de GitHub para despliegue Zero-Ops autónomo.
- **MoveFlow v1.3.0 — Infraestructura 100% Autónoma (Zero-Ops):**
  - URL de servidor dinámica en vivo (`SessionStore.serverUrl`) editable desde Login y Ajustes sin recompilar el APK.
  - Asistente nativo `ServerSetupScreen.kt` + `ServerProvisioner.kt` con 3 modos: **Conectar** (URL HTTPS + prueba de latencia y comando universal `app/install_moveflow.sh`), **Mi VPS (SSH)** (instalación directa desde el celular vía `jsch` con IP/usuario/contraseña que se descarta al finalizar) y **Crear VPS** (aprovisionamiento automático en **Hetzner Cloud** o **DigitalOcean** con `cloud-init` y selector de escala Inicial/Crecimiento/Flota Grande).
  - Diagnóstico de infraestructura en vivo (`GET /api/admin/system/status`: espacio libre en disco, tamaño de base y estado WhatsApp).
- **MoveFlow v1.2.0 — Módulo CRM Comercial Completo:**
  - Backend (`models.py`, `seed.py`, `moveflow_router.py`): nuevos campos de cliente (`email`, `company`, `tags`, `notes` con migración automática) y endpoints `/api/admin/crm/customers`, `/api/admin/crm/customers/{id}` (ficha editable + historial) y `/api/admin/crm/overview` (KPIs de conversión, facturación, seguimientos pendientes y top clientes).
  - App Android nativa (`CrmScreen.kt`, `MainActivity.kt`): pestaña **CRM** con barra segmentada simétrica 33/33/33 (`Chats · Clientes · Resumen`), buscador y filtros por etiqueta (`VIP`, `Corporativo`, `Hotel`, `Recurrente`, `Aeropuerto`), **Ficha de Cliente** editable con KPIs e historial de viajes, y **Resumen** comercial con grilla 2×2 de KPIs, seguimiento de presupuestos y top clientes.
- **MoveFlow v1.1.0 — Rediseño UX/UI geométrico, estados 33/33/33 y borrado rápido:**
  - Embudo simplificado en **Acción** con barra segmentada simétrica `Nuevos · En gestión · Confirmados` (33/33/33) e indicador visual de 3 etapas en cada tarjeta.
  - Borrado rápido en primer nivel: botón directo de eliminar conversación en cada tarjeta de **Bandeja** y diálogo dual en **Acción** (eliminar solo el traslado o el cliente con toda su conversación).
  - Sistema geométrico uniforme (grilla 8dp, `MoveFlowCard` full-width con borde sutil, barra segmentada 25/25/25/25 en **Ajustes**, avatares y botones de altura uniforme) verificado visualmente por ADB en Samsung Galaxy S22.
- **MoveFlow (`com.moveflow.app`) — Plataforma SaaS Multi-Empresa con Marca Blanca en Vivo, BYOK y Borrado Libre (v1.0.1):**
  - Backend multi-tenant (`models.py`, `seed.py`, `services/vault.py`, `services/moveflow_router.py`): aislamiento estricto por `tenant_id`, registro autogestionado (`/api/auth/register-tenant`), branding dinámico + subida de logo (`/api/admin/branding*`), integraciones BYOK cifradas con Fernet (`/api/admin/integrations*`), exportación `.zip` + borrado puntual y masivo (`/api/admin/data/*`) y control Superadmin. Monit Tour migrado automáticamente a `tenant_id = 1`.
  - App Android 100% nativa Kotlin + Jetpack Compose (`com.moveflow.app`): onboarding de empresa, marca blanca dinámica (logo, nombre, color con contraste WCAG y acceso directo fijado en inicio con logo propio), pantallas de Mi Marca, Servicios BYOK y Datos/Privacidad.
  - Auditoría visual completa UX/UI vía ADB en Samsung Galaxy S22 (10 capturas Dark/Light): corregida visibilidad de barra de estado/navegación en Modo Claro, color dinámico de marca en chips y barra inferior (`secondaryContainer`), iniciales CamelCase (`MF`), centrado vertical del Login, preview en vivo de color en registro y alineación de botones.
- **App Android 100% Nativa en Kotlin + Jetpack Compose (Material 3) sin Chrome ni Google Play (`app/android-native/`):**
  - Interfaz nativa completa: Login, Tablero/Acción (aprobación, rechazo y despacho en 1 toque), Bandeja en vivo por WebSocket con toggle de IA, Choferes (lista + alta rápida) y Ajustes (switches en vivo de Central 24/7 y Doble Control, modo oscuro/claro).
  - Servicio nativo en segundo plano (`LiveSyncService`) con WebSocket persistente y notificaciones nativas de Android (`NotificationManager`) sin depender de Google Play Services ni Firebase.
  - Actualizador in-app vía `/api/app/version` + `FileProvider` (`AppUpdater.kt`) y compilación automatizada en `scripts/build_android_apk.ps1` (v2.0.0, code 3, publicado en `https://35.209.247.65.nip.io/app`).
- **Soporte de distribución directa sin Google Play en backend/VPS:**
  - Endpoints en `app/backend/main.py`: `/.well-known/assetlinks.json` (Digital Asset Links), `/api/app/version`, `/app` (página de descarga `descargar.html`), `/app/monit-tour.apk` y `/offline.html`.
  - Íconos `maskable` (`maskable-192.png`, `maskable-512.png`), actualización de `manifest.webmanifest`, caché offline en `sw.js` (v11) y aviso automático de nueva versión dentro de la app en `app/frontend/app.js`.
  - Generador `@bubblewrap/core` (`app/android/generate.mjs`) y pipeline automatizado `scripts/build_android_apk.ps1` (keystore propio fuera de Git, Gradle release, `zipalign`, `apksigner`, publicación de `assetlinks.json`/`release.json` e instalación opcional vía ADB).
  - Fallback `sslip.io` y guía de publicación de APK en `app/deploy_vps.sh` y `app/README_VPS.md`, documentación operativa en `04_plan_tecnico/app_android_sin_play.md` y `ADR-004` en `DECISIONS.md`.
  - Pruebas E2E para los nuevos endpoints en `app/test_e2e.py`.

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
