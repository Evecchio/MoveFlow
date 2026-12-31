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

## ADR-004: App Android 100% Nativa (Kotlin + Jetpack Compose) sin Chrome ni Google Play + VPS con `nip.io`
- **Estado:** Aceptada (actualizada de TWA a Nativa Kotlin)
- **Fecha:** 2026-12-31
- **Contexto:** La PWA/TWA dependía de Chrome y heredaba comportamientos de navegador (cartel de Chrome, zoom de página). Se requiere una app Android normal, independiente de Chrome y distribuida sin Google Play ni dominio propio.
- **Decisión:**
  - Alojar la Central Operativa 24/7 en el VPS Linux (`https://35.209.247.65.nip.io`) con `docker-compose.yml` + Caddy HTTPS automático (`nip.io`, con `sslip.io` como respaldo).
  - Implementar la app Android 100% nativa en Kotlin + Jetpack Compose Material 3 (`app/android-native/`, `ar.com.monittour.central`) conectada a la API REST y WebSocket `/ws/admin` del VPS, con notificaciones nativas de Android (`LiveSyncService` + `NotificationManager`) sin Firebase ni Google Play.
  - Compilar y firmar con keystore propio vía `scripts/build_android_apk.ps1`, sirviendo `/app`, `/app/monit-tour.apk` y `/api/app/version` desde el backend FastAPI con actualización in-app mediante `FileProvider`.
  - En iOS mantener la instalación PWA vía Safari ("Agregar a pantalla de inicio").
- **Consecuencias:** Experiencia 100% nativa (cero Chrome, cero zoom de navegador, notificaciones nativas 24/7 sin Google Services) y despliegue reproducible en 1 comando.

---

## ADR-005: Evolución a **MoveFlow** (`com.moveflow.app`) — SaaS Multi-Empresa con Marca Blanca en Vivo, BYOK Cifrado y Borrado Libre
- **Estado:** Aceptada
- **Fecha:** 2026-12-31
- **Contexto:** Se busca estandarizar la app como producto reutilizable para múltiples empresas de traslados/logística sin intervención manual del proveedor: cada empresa instala una única app estándar (**MoveFlow**), personaliza su marca visible en el uso diario, carga sus propias claves de servicios consumibles y puede exportar o borrar libremente sus datos.
- **Decisión:**
  - Aislar el backend por `tenant_id` (`tenants`, `tenant_integrations` + migración automática de Monit Tour a `tenant_id = 1`) con registro autogestionado (`POST /api/auth/register-tenant`) y WebSocket aislado por empresa.
  - Almacenar credenciales BYOK (`gemini`, `whatsapp`, `telegram`, `flights`, `reviews`) cifradas con Fernet (`app/backend/services/vault.py`), exponiendo solo máscaras (`••••1234`) y prueba en vivo.
  - Habilitar borrado libre puntual (`DELETE` en reservas, clientes, mensajes, choferes, tarifas), exportación `.zip` y purga masiva / baja de empresa con doble confirmación.
  - En la app Android nativa (`com.moveflow.app`), aplicar tema dinámico de marca blanca (nombre, logo subido desde galería, color con contraste WCAG automático y acceso directo fijado en el inicio con el logo propio).
- **Consecuencias:** Un único APK estándar para todos los clientes, cero costos variables absorbidos por la plataforma, cumplimiento de privacidad por diseño y operación ininterrumpida de Monit Tour como empresa #1.

---

## ADR-006: Asistente Agéntico Total con Confirmación Humana, Entrenamiento de Estilo del Bot y Seguridad Biométrica/PIN Opcional
- **Estado:** Aceptada
- **Fecha:** 2026-12-31
- **Contexto:** Los operadores y dueños de empresas en MoveFlow necesitan poder consultar y ejecutar cualquier acción de gestión desde el celular en lenguaje natural o por voz (incluyendo modificar el tarifario en lote o ajustar cómo responde la IA a los pasajeros), manteniendo control total y seguridad frente a acciones sensibles.
- **Decisión:**
  - Implementar un **Asistente Agéntico** (`app/backend/services/agent_copilot.py` + `agent_router.py`) con Gemini Function Calling nativo usando la clave BYOK de cada empresa y aislamiento estricto por `tenant_id` y rol.
  - Exigir **Human-in-the-Loop** (`AgentPendingAction` con preview estructurado antes/después o simulación Turno 1/Turno 2) para toda escritura o acción externa; para configuración de VPS/SSH, abrir de forma segura la pantalla nativa `ServerSetupScreen` sin exponer credenciales al LLM.
  - Incorporar `TenantBotConfig` en `ai_orchestrator.py` para personalizar el estilo de respuesta al cliente (incluyendo respuestas concisas tras el primer saludo) respetando la separación neuro-simbólica (ADR-001).
  - Sumar en Android (`FragmentActivity` + `androidx.biometric`) protección opcional con **huella, rostro o PIN del dispositivo** (`BIOMETRIC_STRONG | DEVICE_CREDENTIAL`) configurable por el usuario tanto para desbloquear la app como para confirmar acciones del Asistente.
- **Consecuencias:** Máxima capacidad de gestión conversacional en la 5.ª pestaña **Asistente**, cero mutaciones accidentales y protección física opcional elegida por cada usuario.
