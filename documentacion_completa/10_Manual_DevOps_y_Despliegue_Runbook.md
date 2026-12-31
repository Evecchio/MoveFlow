# Manual DevOps y Runbook de Despliegue

---

## 1. Arranque en PC Local (Windows)
```powershell
cd C:\Projects\MonitTour\app
.\setup_and_run.ps1
```
* **Panel CRM & QR:** `http://localhost:8000`
* **Demo Widget Web:** `http://localhost:8000/demo-web.html`
* **Detener servicios:** `.\setup_and_run.ps1 -StopOnly`

---

## 2. Pruebas Automatizadas E2E y Respaldo (Backup)
```powershell
# Ejecutar suite de pruebas de aislamiento y cotización
.\.venv\Scripts\python.exe test_e2e.py

# Generar copia de seguridad compresa en app/backups/
.\backup.ps1
```

---

## 3. Variables de Entorno Clave (`.env`)
* `GEMINI_API_KEY`: Activa transcripción nativa de voz y modelo Gemini 2.5 Flash.
* `WA_ALLOW_SELF_CHAT`: Permite probar el bot enviándote mensajes a vos mismo en WhatsApp.
* `TELEGRAM_BOT_TOKEN` & `TELEGRAM_GROUP_ID`: Habilita la interacción por Telegram con Topics por cliente.
