#!/usr/bin/env bash
set -euo pipefail

# Monit Tour — Despliegue automático 24/7 en VPS Ubuntu/Debian
# Uso:
#   chmod +x deploy_vps.sh
#   VPS_DOMAIN="central.monit-tour.com.ar" ./deploy_vps.sh
# (Si no tenés dominio propio, dejá VPS_DOMAIN vacío y usa automáticamente <IP>.nip.io con HTTPS gratis)

if ! command -v docker >/dev/null 2>&1; then
  echo "[1/4] Instalando Docker..."
  curl -fsSL https://get.docker.com | sh
  sudo usermod -aG docker "$USER" || true
fi

if [ ! -f .env ]; then
  echo "ERROR: Falta el archivo .env en $(pwd). Copialo desde tu PC antes de desplegar."
  exit 1
fi

if [ -z "${VPS_DOMAIN:-}" ]; then
  PUBLIC_IP=$(curl -fsSL https://api.ipify.org || hostname -I | awk '{print $1}')
  VPS_DOMAIN="${PUBLIC_IP}.nip.io"
  echo "[2/4] Sin dominio propio -> usando HTTPS automático en https://${VPS_DOMAIN}"
else
  echo "[2/4] Usando dominio configurado: https://${VPS_DOMAIN}"
fi

# Persistir VPS_DOMAIN y PUBLIC_URL en .env
grep -q '^VPS_DOMAIN=' .env && sed -i "s|^VPS_DOMAIN=.*|VPS_DOMAIN=${VPS_DOMAIN}|" .env || echo "VPS_DOMAIN=${VPS_DOMAIN}" >> .env
grep -q '^PUBLIC_URL=' .env && sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://${VPS_DOMAIN}|" .env || echo "PUBLIC_URL=https://${VPS_DOMAIN}" >> .env

echo "[3/4] Construyendo e iniciando servicios (backend + wa-bridge + Caddy HTTPS)..."
docker compose up -d --build

echo "[4/4] Verificando salud del sistema..."
sleep 4
docker compose ps
echo ""
echo "=========================================================="
echo "Monit Tour 24/7 listo en: https://${VPS_DOMAIN}"
echo "Abrí esa URL desde el celular (Android/iOS) e instalá la App."
echo "=========================================================="
