# Backup diario restaurable para Monit Tour (SQLite local o PostgreSQL Docker)
$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackupsDir = Join-Path $AppDir "backups"
New-Item -ItemType Directory -Force -Path $BackupsDir | Out-Null

$DateStamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$SqliteFile = Join-Path $AppDir "data\monit_tour.db"

if (Get-Command docker -ErrorAction SilentlyContinue) {
    $running = docker ps --filter "name=monit_db" --format "{{.Names}}" 2>$null
    if ($running -eq "monit_db") {
        $OutFile = Join-Path $BackupsDir "monit_$DateStamp.sql.gz"
        Write-Host "[backup] Generando pg_dump comprimido desde Docker -> $OutFile"
        docker exec monit_db sh -c "pg_dump -U monit monit_tour | gzip" > $OutFile
        Write-Host "[backup] OK: $OutFile"
        exit 0
    }
}

if (Test-Path $SqliteFile) {
    $TempSql = Join-Path $BackupsDir "monit_$DateStamp.sql"
    $OutGz = "$TempSql.gz"
    $VenvPython = Join-Path $AppDir ".venv\Scripts\python.exe"
    $Py = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
    $script = @"
import gzip, sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
with gzip.open(sys.argv[2], 'wt', encoding='utf-8') as gz:
    for line in conn.iterdump():
        gz.write(line + '\n')
conn.close()
print('OK:', sys.argv[2])
"@
    & $Py -c $script $SqliteFile $OutGz
    Write-Host "[backup] Backup SQL restaurable creado en: $OutGz"
} else {
    Write-Error "No se encontró base de datos en $SqliteFile ni contenedor monit_db activo."
}
