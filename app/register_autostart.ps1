# Registra Monit Tour para arrancar automáticamente al iniciar sesión en Windows
$ErrorActionPreference = "Stop"
$AppDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ScriptPath = Join-Path $AppDir "setup_and_run.ps1"
$TaskName = "MonitTour_CentralOperativa_24x7"

$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$ScriptPath`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Arranque automático local de Monit Tour Central Operativa 24/7" -Force | Out-Null
Write-Host "[ok] Tarea programada '$TaskName' registrada correctamente." -ForegroundColor Green
