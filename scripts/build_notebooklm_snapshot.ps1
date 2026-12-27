<#
.SYNOPSIS
    Genera un snapshot Markdown consolidado y limpio del estado de Monit Tour desde Git
    para sincronizarlo como fuente [SNAPSHOT VIVO] en NotebookLM.

.DESCRIPTION
    Compila metadatos de Git (rama, tag, últimos commits, árbol de archivos trackeados),
    documentación clave (README, app/README, CHANGELOG, DECISIONS, arquitectura) y un
    inventario de módulos y endpoints de la app. Nunca lee archivos secretos (.env,
    wa_auth, bases de datos ni binarios).
#>
[CmdletBinding()]
param(
    [int]$MaxCommits = 20
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Forzar UTF-8 limpio en salida de git y escritura de archivos
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8NoBom

$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot
try {
    $gitCheck = & git rev-parse --is-inside-work-tree 2>$null
    if ($LASTEXITCODE -ne 0 -or $gitCheck -ne "true") {
        throw "Este directorio no es un repositorio Git inicializado: $repoRoot"
    }

    function Read-Utf8File([string]$RelativePath) {
        $fullPath = Join-Path $repoRoot $RelativePath
        if (-not (Test-Path -LiteralPath $fullPath)) {
            return "_(Archivo no encontrado: $RelativePath)_"
        }
        return [System.IO.File]::ReadAllText($fullPath, $utf8NoBom).Trim()
    }

    $branch = (& git rev-parse --abbrev-ref HEAD).Trim()
    $shortSha = (& git rev-parse --short HEAD).Trim()
    $commitDate = (& git log -1 --format="%ci").Trim()
    $describe = (& git describe --tags --always 2>$null)
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($describe)) {
        $describe = $shortSha
    } else {
        $describe = $describe.Trim()
    }

    $dirtyLines = @(& git status --porcelain)
    $workingTreeState = if ($dirtyLines.Count -eq 0) { "Limpio (sin cambios sin commitear)" } else { "Con $($dirtyLines.Count) cambio(s) local(es) pendiente(s) de commit" }

    $recentCommits = (& git -c core.quotepath=false log -n $MaxCommits --pretty=format:"- ``%h`` (%ad) — %s" --date=short) -join "`n"
    $trackedFiles = @(& git -c core.quotepath=false ls-files)

    # Doble barrera de seguridad: jamás incluir archivos sensibles aunque alguien los agregara por error
    $blockedPattern = '(?i)(^|/)(\.env($|\.(?!example))|wa_auth/|wa_allowlist\.json|wa_jid_map\.json|.*\.db($|-shm|-wal)|.*\.sql\.gz|.*\.mp4|.*\.mov|node_modules/|\.venv/)'
    $safeTrackedFiles = @($trackedFiles | Where-Object { $_ -notmatch $blockedPattern })

    # Extraer endpoints FastAPI de app/backend/main.py
    $endpoints = @()
    $mainPyPath = Join-Path $repoRoot "app\backend\main.py"
    if (Test-Path -LiteralPath $mainPyPath) {
        $mainPyContent = [System.IO.File]::ReadAllText($mainPyPath, $utf8NoBom)
        $matches = [regex]::Matches($mainPyContent, '@app\.(get|post|put|patch|delete|websocket)\(\s*["'']([^"'']+)["'']')
        foreach ($m in $matches) {
            $method = $m.Groups[1].Value.ToUpperInvariant()
            $route = $m.Groups[2].Value
            $endpoints += "- ``$method`` ``$route``"
        }
    }
    $endpointsBlock = if ($endpoints.Count -gt 0) { ($endpoints -join "`n") } else { "_(Sin endpoints detectados)_" }

    # Inventario de módulos de código fuente en app/
    $codeFiles = @($safeTrackedFiles | Where-Object { $_ -match '^app/(backend|frontend|wa-bridge)/.*\.(py|js|html|css|yml|json|txt|Dockerfile)$' -and $_ -notmatch 'package-lock\.json$' })
    $codeInventoryLines = foreach ($cf in $codeFiles) {
        $fullCf = Join-Path $repoRoot ($cf -replace '/', '\')
        $lineCount = if (Test-Path -LiteralPath $fullCf) { ([System.IO.File]::ReadAllLines($fullCf, $utf8NoBom)).Count } else { 0 }
        "- ``$cf`` ($lineCount líneas)"
    }
    $codeInventoryBlock = if ($codeInventoryLines) { ($codeInventoryLines -join "`n") } else { "_(Sin módulos de código detectados)_" }

    $nowIso = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss zzz")
    $safeTagForFile = ($describe -replace '[^a-zA-Z0-9._-]', '_')

    $sb = New-Object System.Text.StringBuilder
    [void]$sb.AppendLine("# [SNAPSHOT VIVO] Monit Tour — Estado Técnico, Historial Git y Decisiones")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("> Generado automáticamente desde Git local el **$nowIso**.")
    [void]$sb.AppendLine("> Este documento alimenta la memoria semántica en NotebookLM (cuaderno ``125e37a5-09f3-4d17-ac25-41a192502d66``). No contiene secretos, sesiones ni bases de datos.")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## 1. Estado del Repositorio Git")
    [void]$sb.AppendLine("- **Versión / Tag:** ``$describe``")
    [void]$sb.AppendLine("- **Rama:** ``$branch``")
    [void]$sb.AppendLine("- **Último Commit:** ``$shortSha`` ($commitDate)")
    [void]$sb.AppendLine("- **Estado del Working Tree:** $workingTreeState")
    [void]$sb.AppendLine("- **Archivos Trackeados (filtrados sin secretos):** $($safeTrackedFiles.Count)")
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("### Últimos Commits (máx. $MaxCommits)")
    [void]$sb.AppendLine($recentCommits)
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("## 2. Mapa de Archivos Trackeados")
    [void]$sb.AppendLine('```text')
    [void]$sb.AppendLine(($safeTrackedFiles -join "`n"))
    [void]$sb.AppendLine('```')
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine('## 3. Inventario de Módulos y Endpoints (`app/`)')
    [void]$sb.AppendLine("### Archivos de Código Fuente")
    [void]$sb.AppendLine($codeInventoryBlock)
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine('### Endpoints FastAPI / WebSocket (`app/backend/main.py`)')
    [void]$sb.AppendLine($endpointsBlock)
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine("## 4. CHANGELOG.md")
    [void]$sb.AppendLine((Read-Utf8File "CHANGELOG.md"))
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine("## 5. DECISIONS.md (ADRs)")
    [void]$sb.AppendLine((Read-Utf8File "DECISIONS.md"))
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine("## 6. README Principal del Proyecto")
    [void]$sb.AppendLine((Read-Utf8File "README.md"))
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine('## 7. README de la Aplicación (`app/README.md`)')
    [void]$sb.AppendLine((Read-Utf8File "app\README.md"))
    [void]$sb.AppendLine("")
    [void]$sb.AppendLine("---")
    [void]$sb.AppendLine('## 8. Plan Técnico y Arquitectura (`04_plan_tecnico/arquitectura_y_plan_14_dias.md`)')
    [void]$sb.AppendLine((Read-Utf8File "04_plan_tecnico\arquitectura_y_plan_14_dias.md"))

    $outDir = Join-Path $repoRoot ".notebooklm_snapshots"
    if (-not (Test-Path -LiteralPath $outDir)) {
        New-Item -ItemType Directory -Path $outDir -Force | Out-Null
    }

    $latestPath = Join-Path $outDir "monit_tour_snapshot_latest.md"
    $versionedPath = Join-Path $outDir "monit_tour_snapshot_$safeTagForFile.md"
    $content = $sb.ToString()

    [System.IO.File]::WriteAllText($latestPath, $content, $utf8NoBom)
    [System.IO.File]::WriteAllText($versionedPath, $content, $utf8NoBom)

    $sizeKb = [math]::Round(($utf8NoBom.GetByteCount($content) / 1024.0), 2)
    Write-Output "Snapshot generado correctamente ($sizeKb KB):"
    Write-Output "  - Latest:    $latestPath"
    Write-Output "  - Versioned: $versionedPath"
    Write-Output "  - Version:   $describe ($shortSha)"
}
finally {
    Pop-Location
}
