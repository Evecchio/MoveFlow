# App Android Nativa (TWA) sin Google Play — Monit Tour

Esta guía cubre tanto la **instalación para usuarios finales** (Sergio y choferes en Android / iPhone) como el **flujo operativo de despliegue y compilación** sobre un VPS sin dominio propio.

---

## 1. Arquitectura elegida

- **Servidor 24/7 en VPS** (`app/deploy_vps.sh`): corre `backend` (FastAPI + SQLite), `wa-bridge` (WhatsApp QR) y `caddy` (HTTPS automático con Let's Encrypt sobre `<IP_VPS>.nip.io`, o `<IP_VPS>.sslip.io` como respaldo).
- **APK Android nativo (TWA — Trusted Web Activity):** generado con `@bubblewrap/core`, firmado con keystore propio (`monit-tour-release.jks`), abre la Central Operativa a pantalla completa usando el motor de Chrome y mantiene las **Notificaciones Push Web (VAPID)** funcionando sin cambios y sin Firebase/Google Play.
- **Digital Asset Links:** el backend sirve `/.well-known/assetlinks.json` con el paquete `ar.com.monittour.central` y la huella SHA-256 del keystore. Al verificarse, Chrome oculta la barra de direcciones y la app se comporta como una app nativa.
- **Actualizaciones sin fricción:**
  - Los cambios de pantallas, lógica o tarifas se ven al instante sin reinstalar el APK.
  - Si cambia el dominio, el ícono o alguna configuración nativa del APK, se recompila con `-BumpVersion` y la app muestra automáticamente un banner **"Nueva versión de la app"** con botón de descarga.

---

## 2. Guía de instalación para Sergio y choferes (Android)

1. Abrir el link recibido por WhatsApp: `https://<IP_VPS>.nip.io/app`
2. Tocar **Descargar app** y abrir el archivo `monit-tour.apk` al finalizar la descarga.
3. Si el teléfono (Samsung / Android) muestra *"Por tu seguridad, el teléfono no permite instalar apps desconocidas"*:
   - Tocar **Ajustes** → activar **Permitir de esta fuente** → volver atrás.
4. Tocar **Instalar**.
5. Si **Google Play Protect** muestra *"App no reconocida"* (normal la primera vez en apps privadas fuera de la tienda):
   - Tocar **Más detalles** → **Instalar de todos modos**.
6. Abrir el ícono **Monit Tour** desde la pantalla de inicio, iniciar sesión y aceptar **Notificaciones**.

### Usuarios con iPhone (iOS)
Apple no permite instalar apps nativas fuera del App Store. En iPhone:
1. Abrir `https://<IP_VPS>.nip.io` en **Safari**.
2. Tocar **Compartir (↑)** → **Agregar a pantalla de inicio**.
3. Abrir el ícono desde el inicio y activar notificaciones en **Ajustes** (requiere iOS 16.4+).

---

## 3. Runbook técnico (despliegue en VPS + generación del APK)

### Paso A — Desplegar el backend en el VPS (una sola vez)
Desde tu PC Windows (con la IP del VPS):
```powershell
scp -r .\app root@TU_IP_VPS:/opt/monittour
```
En el VPS por SSH:
```bash
cd /opt/monittour
chmod +x deploy_vps.sh
./deploy_vps.sh
```
Esto levanta el sistema en `https://<TU_IP_VPS>.nip.io` con certificado SSL real.
> Si Let's Encrypt llega a limitar temporalmente `nip.io`, correr `DNS_PROVIDER=sslip.io ./deploy_vps.sh`.

### Paso B — Compilar el APK apuntando al VPS (en tu PC Windows)
```powershell
.\scripts\build_android_apk.ps1 -Domain "<TU_IP_VPS>.nip.io" -VersionName "1.0.0" -Notes "Versión inicial"
```
El script genera/actualiza tres archivos en `app/data/android/`:
- `monit-tour.apk` (APK firmado y verificado con `apksigner`)
- `assetlinks.json` (verificación de pantalla completa)
- `release.json` (metadatos para `/api/app/version`)

### Paso C — Publicar el APK en el VPS
```powershell
scp .\app\data\android\* root@TU_IP_VPS:/opt/monittour/data/android/
```
No hace falta reiniciar Docker: el backend lee `data/android/` en caliente.

### Paso D — Verificar en línea
- `https://<TU_IP_VPS>.nip.io/.well-known/assetlinks.json` → devuelve el JSON con `ar.com.monittour.central`.
- `https://<TU_IP_VPS>.nip.io/api/app/version` → devuelve `"available": true`.
- `https://<TU_IP_VPS>.nip.io/app` → página de descarga lista para enviar por WhatsApp.

### Para lanzar una nueva versión del APK más adelante
```powershell
.\scripts\build_android_apk.ps1 -BumpVersion -VersionName "1.1.0" -Notes "Nuevo ícono y mejoras"
scp .\app\data\android\* root@TU_IP_VPS:/opt/monittour/data/android/
```
*(Para probarlo directo en el Samsung Galaxy S22 conectado por ADB, agregar `-Install`.)*

---

## 4. Resguardo del Keystore (crítico)

- El archivo de firma `app/android/monit-tour-release.jks` y sus claves `app/android/.signing.env` están excluidos de Git (`.gitignore`).
- El script crea automáticamente una copia en `app/backups/monit-tour-release.jks` y `app/backups/monit-tour-release.signing.env`.
- **Guardar una copia externa** (Drive cifrado o USB). Si se pierde el keystore, no se pueden instalar actualizaciones encima del APK ya instalado (habría que desinstalar y reinstalar).
