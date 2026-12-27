param(
    [switch]$Docker,
    [switch]$StopOnly
)

$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $AppDir

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Monit Tour — Central Operativa 24/7 (Edición PC Local)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Crear .env si no existe
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "[init] Archivo .env creado desde .env.example" -ForegroundColor Yellow
}

# Detener procesos locales previos si existen
$PidFile = Join-Path $AppDir "data\local_pids.json"
if (Test-Path $PidFile) {
    try {
        $pids = Get-Content $PidFile | ConvertFrom-Json
        foreach ($p in @($pids.backend_pid, $pids.bridge_pid)) {
            if ($p -and (Get-Process -Id $p -ErrorAction SilentlyContinue)) {
                Stop-Process -Id $p -Force -ErrorAction SilentlyContinue
                Write-Host "[stop] Proceso previo detenido (PID $p)" -ForegroundColor DarkGray
            }
        }
    } catch {}
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}
if ($StopOnly) {
    Write-Host "[ok] Servicios locales detenidos." -ForegroundColor Green
    exit 0
}

# 2. Modo Docker Compose si se solicita o está disponible y se pidió -Docker
if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error "Docker Desktop no está instalado. Ejecutá .\setup_and_run.ps1 sin -Docker para modo local nativo."
    }
    Write-Host "[docker] Levantando stack con Docker Compose..." -ForegroundColor Green
    docker compose up -d --build
    Start-Sleep -Seconds 5
    Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" | ConvertTo-Json -Depth 4
    exit 0
}

# 3. Modo Local Nativo (Python + Node.js, cero dependencias de Docker)
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python no está instalado o no está en PATH."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Error "Node.js no está instalado o no está en PATH."
}

$VenvDir = Join-Path $AppDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[python] Creando entorno virtual .venv..." -ForegroundColor Yellow
    python -m venv $VenvDir
}

Write-Host "[python] Instalando/verificando dependencias del backend..." -ForegroundColor Yellow
& $VenvPython -m pip install --quiet --disable-pip-version-check -r (Join-Path $AppDir "backend\requirements.txt")

Write-Host "[db] Inicializando base de datos y datos seed..." -ForegroundColor Yellow
& $VenvPython -m backend.seed

$BridgeDir = Join-Path $AppDir "wa-bridge"
if (-not (Test-Path (Join-Path $BridgeDir "node_modules"))) {
    Write-Host "[node] Instalando dependencias del WhatsApp QR Bridge (Baileys)..." -ForegroundColor Yellow
    Push-Location $BridgeDir
    npm install --no-audit --no-fund
    Pop-Location
}

New-Item -ItemType Directory -Force -Path (Join-Path $AppDir "data") | Out-Null
$BackendOut = Join-Path $AppDir "data\backend.out.log"
$BackendErr = Join-Path $AppDir "data\backend.err.log"
$BridgeOut = Join-Path $AppDir "data\wa_bridge.out.log"
$BridgeErr = Join-Path $AppDir "data\wa_bridge.err.log"

Write-Host "[start] Levantando Backend FastAPI en http://127.0.0.1:8000 ..." -ForegroundColor Green
$BackendProc = Start-Process -FilePath $VenvPython `
    -ArgumentList @("-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000") `
    -WorkingDirectory $AppDir `
    -RedirectStandardOutput $BackendOut `
    -RedirectStandardError $BackendErr `
    -WindowStyle Hidden -PassThru

Write-Host "[start] Levantando WhatsApp QR Bridge en http://127.0.0.1:3001 ..." -ForegroundColor Green
$BridgeProc = Start-Process -FilePath "node" `
    -ArgumentList @("index.js") `
    -WorkingDirectory $BridgeDir `
    -RedirectStandardOutput $BridgeOut `
    -RedirectStandardError $BridgeErr `
    -WindowStyle Hidden -PassThru

@{ backend_pid = $BackendProc.Id; bridge_pid = $BridgeProc.Id } | ConvertTo-Json | Set-Content $PidFile

# 4. Verificar /api/health
Write-Host "[health] Verificando /api/health..." -ForegroundColor Cyan
$ok = $false
for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Seconds 1
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 3
        if ($health.status -eq "ok") {
            $ok = $true
            $health | ConvertTo-Json -Depth 4
            break
        }
    } catch {}
}

if (-not $ok) {
    Write-Error "El backend no respondió /api/health a tiempo. Revisá $BackendErr"
}

Write-Host ""
Write-Host "LISTO! Accesos locales:" -ForegroundColor Green
Write-Host "  Panel CRM + QR WhatsApp : http://localhost:8000" -ForegroundColor White
Write-Host "  Demo Widget Web         : http://localhost:8000/demo-web.html" -ForegroundColor White
Write-Host "  Usuario admin por defecto: sergio@monit-tour.com.ar / monit2026" -ForegroundColor Yellow
Write-Host "  Para detener            : .\setup_and_run.ps1 -StopOnly" -ForegroundColor DarkGray
