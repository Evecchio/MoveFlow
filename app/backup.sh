#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUPS_DIR="$APP_DIR/backups"
mkdir -p "$BACKUPS_DIR"
STAMP="$(date +%Y-%m-%d_%H%M%S)"

if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -q '^monit_db$'; then
  OUT="$BACKUPS_DIR/monit_${STAMP}.sql.gz"
  docker exec monit_db sh -c "pg_dump -U monit monit_tour | gzip" > "$OUT"
  echo "[backup] OK: $OUT"
  exit 0
fi

SQLITE_DB="$APP_DIR/data/monit_tour.db"
if [ -f "$SQLITE_DB" ]; then
  OUT="$BACKUPS_DIR/monit_${STAMP}.sql.gz"
  python3 -c "import gzip, sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
with gzip.open(sys.argv[2], 'wt', encoding='utf-8') as gz:
    for line in conn.iterdump():
        gz.write(line + '\n')
conn.close()" "$SQLITE_DB" "$OUT"
  echo "[backup] OK: $OUT"
else
  echo "No database found." >&2
  exit 1
fi
