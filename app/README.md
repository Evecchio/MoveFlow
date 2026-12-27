# Monit Tour — Central Operativa 24/7 (Edición PC Local + WhatsApp QR)

Sistema completo y autónomo que corre **100% en tu PC local** (sin VPS, sin n8n y sin Meta Cloud API), listo para probar exactamente la solución ofrecida a Sergio y también empaquetado con `docker-compose.yml` para pasar a Docker Desktop o VPS.

## Arranque en 1 comando (Windows)
```powershell
cd c:\Projects\MonitTour\app
.\setup_and_run.ps1
```
- **Panel CRM + QR WhatsApp:** `http://localhost:8000`
- **Credenciales por defecto:** `sergio@monit-tour.com.ar` / `monit2026`
- **Demo Widget Web:** `http://localhost:8000/demo-web.html`
- **Detener servicios:** `.\setup_and_run.ps1 -StopOnly`

## Prueba segura con tu número de WhatsApp
1. Abrí `http://localhost:8000` e ingresá al Panel CRM.
2. Entrá a la pestaña **WhatsApp QR y Seguridad**.
3. En **Lista Blanca de Seguridad**, dejá marcada la casilla **Activar lista blanca estricta**, cargá tu número de prueba en formato internacional sin `+` (ej. `5491112345678`) y tocá **Guardar Lista Blanca en Vivo**.
   - El puente ignora siempre grupos y estados, y con la lista blanca activa **solo responde a los números que habilites**.
   - Con `WA_ALLOW_SELF_CHAT=true` (activo por defecto) podés probar incluso desde un único celular escribiéndote en **Mensajes a vos mismo**.
4. Escaneá el **código QR** desde WhatsApp → *Dispositivos vinculados* → *Vincular dispositivo*.
5. Escribí un mensaje de prueba (o nota de voz si cargaste `GEMINI_API_KEY` en `.env`) y seguí todo en vivo desde **Tablero Kanban**, **Bandeja en Vivo** y **Choferes y Simulador**.

## Pruebas automatizadas y Backups
```powershell
# Pruebas E2E (aislamiento, tarifa en vivo, bloqueo >50 km, etapas 3-5 y backup)
.\.venv\Scripts\python.exe test_e2e.py

# Generar backup restaurable (.sql.gz) en .\backups\
.\backup.ps1

# Registrar arranque automático al iniciar sesión en Windows
.\register_autostart.ps1
```

## Variables opcionales en `.env`
- `GEMINI_API_KEY`: activa Gemini 2.5 Flash para transcripción nativa de notas de voz de WhatsApp/Web y comprensión de lenguaje natural en ES/EN/PT. Sin clave funciona con motor determinístico ES/EN/PT.
- `TELEGRAM_BOT_TOKEN` + `TELEGRAM_GROUP_ID`: activa los Topics automáticos por cliente y botones inline de aprobación vía Long Polling (sin necesitar URL pública).
