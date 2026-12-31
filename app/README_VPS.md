# Despliegue 24/7 en VPS — Monit Tour Central Operativa

Este paquete permite correr **Monit Tour** 24/7 en cualquier VPS Linux (Ubuntu 22.04/24.04 o Debian 12, 1 vCPU / 1–2 GB RAM) para que puedas apagar tu PC y operar todo desde el celular.

## Qué levanta `docker-compose.yml`
1. **`backend` (FastAPI + SQLite + Scheduler + Push + Telegram):** puerto interno `8000`, con volúmenes persistentes `./data` y `./backups`.
2. **`wa-bridge` (Node 20 + Baileys WhatsApp QR):** puerto interno `3001`, mantiene la sesión vinculada por QR en `./data/wa_auth`.
3. **`caddy` (Proxy reverso + HTTPS automático Let's Encrypt):** puertos `80` y `443`, necesario para instalar la App PWA y recibir Notificaciones Push en Android e iOS.

## Despliegue rápido (en 3 minutos)
1. Copiá la carpeta `app/` a tu VPS (incluyendo `.env` y `data/` si querés conservar tu base y sesión QR actual):
   ```bash
   rsync -avz --exclude '.venv' --exclude 'wa-bridge/node_modules' ./app/ root@TU_IP_VPS:/opt/monittour/
   ```
2. Entrá por SSH a la VPS y ejecutá:
   ```bash
   cd /opt/monittour
   chmod +x deploy_vps.sh
   ./deploy_vps.sh
   ```
   - Si ya tenés dominio propio apuntando a la VPS:
     ```bash
     VPS_DOMAIN="central.monit-tour.com.ar" ./deploy_vps.sh
     ```
   - Si **no** tenés dominio propio todavía, el script configura automáticamente `https://<TU_IP>.nip.io` con certificado SSL/HTTPS real de Let's Encrypt.

3. Abrí la URL HTTPS en Chrome (Android) o Safari (iOS), o distribuí el **APK Android nativo** sin pasar por Google Play:
   - Desde tu PC Windows (con la IP pública del VPS):
     ```powershell
     .\scripts\build_android_apk.ps1 -Domain "<TU_IP_VPS>.nip.io" -VersionName "1.0.0"
     ```
   - Subí la carpeta generada `app/data/android/` al VPS (incluye `monit-tour.apk`, `release.json` y `assetlinks.json`):
     ```powershell
     scp .\app\data\android\* root@TU_IP_VPS:/opt/monittour/data/android/
     ```
   - Enviá `https://<TU_IP_VPS>.nip.io/app` por WhatsApp a Sergio y a los choferes para instalar la app directo en Android.
   - *(Si alguna vez `nip.io` alcanza el límite semanal de certificados de Let's Encrypt, corré `DNS_PROVIDER=sslip.io ./deploy_vps.sh` y compilá el APK con `-Domain "<TU_IP_VPS>.sslip.io"`.)*

## Comandos útiles en la VPS
- Ver logs en vivo: `docker compose logs -f`
- Reiniciar servicios: `docker compose restart`
- Actualizar tras cambios: `docker compose up -d --build`
