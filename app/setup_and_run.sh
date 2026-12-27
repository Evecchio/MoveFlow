#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

[ -f .env ] || cp .env.example .env

if [ "${1:-}" = "--docker" ]; then
  docker compose up -d --build
  sleep 5
  curl -sf http://127.0.0.1:8000/api/health && echo
  exit 0
fi

[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r backend/requirements.txt
.venv/bin/python -m backend.seed

if [ ! -d wa-bridge/node_modules ]; then
  (cd wa-bridge && npm install --no-audit --no-fund)
fi

mkdir -p data
.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 > data/backend.out.log 2>&1 &
(cd wa-bridge && node index.js > ../data/wa_bridge.out.log 2>&1 &)

for _ in $(seq 1 15); do
  sleep 1
  if curl -sf http://127.0.0.1:8000/api/health; then
    echo ""
    echo "Panel CRM: http://localhost:8000"
    exit 0
  fi
done
echo "Backend no respondió /api/health" >&2
exit 1
