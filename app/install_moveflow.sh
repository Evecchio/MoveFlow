#!/usr/bin/env bash
set -euo pipefail

# MoveFlow — Instalador universal de 1 línea para cualquier VPS Ubuntu/Debian (Zero-Ops)
# Uso:
#   curl -fsSL https://raw.githubusercontent.com/Evecchio/MoveFlow/main/app/install_moveflow.sh | sudo bash
# Variables opcionales:
#   MOVEFLOW_REPO_URL  URL del repositorio Git (default: https://github.com/Evecchio/MoveFlow.git)
#   VPS_DOMAIN         Dominio propio (si se omite, configura <IP>.nip.io con HTTPS gratis automático)
#   INSTALL_DIR        Directorio destino (default: /opt/moveflow)

INSTALL_DIR="${INSTALL_DIR:-/opt/moveflow}"
REPO_URL="${MOVEFLOW_REPO_URL:-https://github.com/Evecchio/MoveFlow.git}"

echo "==> [1/5] Verificando Docker y Git..."
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
if ! command -v git >/dev/null 2>&1; then
  apt-get update -y && apt-get install -y git curl openssl
fi

echo "==> [2/5] Descargando MoveFlow en ${INSTALL_DIR}..."
if [ -d "${INSTALL_DIR}/.git" ]; then
  git -C "${INSTALL_DIR}" pull --ff-only || true
else
  rm -rf "${INSTALL_DIR}"
  git clone --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
fi

cd "${INSTALL_DIR}/app"

echo "==> [3/5] Configurando entorno y dominio HTTPS..."
PUBLIC_IP=$(curl -fsSL https://api.ipify.org || hostname -I | awk '{print $1}')
DOMAIN="${VPS_DOMAIN:-${PUBLIC_IP}.nip.io}"

if [ ! -f .env ]; then
  cp .env.example .env 2>/dev/null || touch .env
  SECRET=$(openssl rand -hex 32)
  grep -q '^SECRET_KEY=' .env && sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${SECRET}|" .env || echo "SECRET_KEY=${SECRET}" >> .env
fi

grep -q '^VPS_DOMAIN=' .env && sed -i "s|^VPS_DOMAIN=.*|VPS_DOMAIN=${DOMAIN}|" .env || echo "VPS_DOMAIN=${DOMAIN}" >> .env
grep -q '^PUBLIC_URL=' .env && sed -i "s|^PUBLIC_URL=.*|PUBLIC_URL=https://${DOMAIN}|" .env || echo "PUBLIC_URL=https://${DOMAIN}" >> .env

mkdir -p data/android backups

echo "==> [4/5] Levantando contenedores MoveFlow (backend + wa-bridge + Caddy HTTPS)..."
docker compose up -d --build

echo "==> [5/5] Verificando salud..."
sleep 5
docker compose ps
echo ""
echo "MOVEFLOW_READY_URL=https://${DOMAIN}"
