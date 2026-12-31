<#
.SYNOPSIS
  Expone la Central Operativa local (http://localhost:8000) por HTTPS gratuito usando Cloudflare Quick Tunnel
  para instalar la App PWA en Android (Chrome) e iPhone (Safari) con Notificaciones Push nativas.
#>
param(
    [int]$Port = 8000
)

$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $cf) {
    Write-Host "Instalando cloudflared vía winget (gratuito, oficial de Cloudflare)..." -ForegroundColor Cyan
    winget install --id Cloudflare.cloudflared --accept-package-agreements --accept-source-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
    $cf = Get-Command cloudflared -ErrorAction SilentlyContinue
}

if (-not $cf) {
    Write-Host "No se encontró 'cloudflared'. Podés descargarlo gratis desde https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/" -ForegroundColor Yellow
    exit 1
}

Write-Host "Iniciando túnel HTTPS hacia http://127.0.0.1:$Port ..." -ForegroundColor Green
Write-Host "Abrí la URL https://*.trycloudflare.com que aparezca abajo en el celular de Sergio para instalar la App PWA." -ForegroundColor Cyan
& $cf.Source tunnel --protocol http2 --url "http://127.0.0.1:$Port"
