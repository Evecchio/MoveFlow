<#
.SYNOPSIS
  Compila, firma y publica la App Android 100% Nativa (Kotlin + Jetpack Compose) de Monit Tour sin Google Play.
.EXAMPLE
  .\scripts\build_android_apk.ps1 -Domain "35.209.247.65.nip.io" -VersionName "2.0.0" -VersionCode 3 -Install
#>
param(
    [Parameter(Mandatory = $false)]
    [string]$Domain = "35.209.247.65.nip.io",

    [Parameter(Mandatory = $false)]
    [string]$VersionName = "1.0.0",

    [Parameter(Mandatory = $false)]
    [int]$VersionCode = 1,

    [Parameter(Mandatory = $false)]
    [string]$Notes = "MoveFlow — App nativa multi-empresa con marca blanca, servicios BYOK y borrado libre.",

    [switch]$Install
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$NativeDir = Join-Path $RepoRoot "app\android-native"
$KeyDir = Join-Path $RepoRoot "app\android"
$DataAndroidDir = Join-Path $RepoRoot "app\data\android"
$BackupsDir = Join-Path $RepoRoot "app\backups"
$KeystorePath = Join-Path $KeyDir "monit-tour-release.jks"
$SigningEnvPath = Join-Path $KeyDir ".signing.env"
$PackageId = "com.moveflow.app"
$KeyAlias = "monittour"

New-Item -ItemType Directory -Force -Path $DataAndroidDir | Out-Null
New-Item -ItemType Directory -Force -Path $BackupsDir | Out-Null

# 1. Resolver Java 17 y Android SDK
if (-not $env:JAVA_HOME -or -not (Test-Path (Join-Path $env:JAVA_HOME "bin\java.exe"))) {
    $candidates = @(
        "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot",
        "C:\Program Files\Android\Android Studio\jbr"
    )
    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c "bin\java.exe")) {
            $env:JAVA_HOME = $c
            break
        }
    }
}
if (-not $env:JAVA_HOME) { throw "No se encontró JDK 17." }
$Keytool = Join-Path $env:JAVA_HOME "bin\keytool.exe"

$SdkDir = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } elseif ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { Join-Path $env:LOCALAPPDATA "Android\Sdk" }
if (-not (Test-Path $SdkDir)) { throw "No se encontró Android SDK en $SdkDir." }
$env:ANDROID_HOME = $SdkDir
$env:ANDROID_SDK_ROOT = $SdkDir

$BuildToolsDir = Get-ChildItem (Join-Path $SdkDir "build-tools") -Directory |
    Sort-Object Name -Descending |
    Where-Object {
        (Test-Path (Join-Path $_.FullName "zipalign.exe")) -and
        (Test-Path (Join-Path $_.FullName "apksigner.bat"))
    } |
    Select-Object -First 1
if (-not $BuildToolsDir) { throw "No se encontró build-tools con zipalign y apksigner." }
$Zipalign = Join-Path $BuildToolsDir.FullName "zipalign.exe"
$Apksigner = Join-Path $BuildToolsDir.FullName "apksigner.bat"
$Adb = Join-Path $SdkDir "platform-tools\adb.exe"

$Domain = ($Domain -replace '^https?://', '' -replace '/.*$', '').Trim()
$ApiBaseUrl = "https://$Domain"

Write-Host "==> Compilando Monit Tour Nativa v$VersionName (code $VersionCode) -> $ApiBaseUrl" -ForegroundColor Cyan

# 2. Asegurar keystore (reutiliza el existente para mantener compatibilidad de actualizaciones)
function New-RandomPassword {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([Convert]::ToBase64String($bytes) -replace '[^a-zA-Z0-9]', '').Substring(0, 20)
}

if (-not (Test-Path $KeystorePath) -or -not (Test-Path $SigningEnvPath)) {
    New-Item -ItemType Directory -Force -Path $KeyDir | Out-Null
    $storePass = New-RandomPassword
    & $Keytool -genkeypair -v -keystore $KeystorePath -alias $KeyAlias `
        -keyalg RSA -keysize 2048 -validity 10000 `
        -storepass $storePass -keypass $storePass `
        -dname "CN=Monit Tour Central, OU=Operaciones, O=Monit Tour, L=Buenos Aires, ST=CABA, C=AR"
    if ($LASTEXITCODE -ne 0) { throw "Error generando keystore." }
    @("STORE_PASS=$storePass", "KEY_PASS=$storePass", "KEY_ALIAS=$KeyAlias") | Set-Content -Path $SigningEnvPath -Encoding ascii
    Copy-Item $KeystorePath (Join-Path $BackupsDir "monit-tour-release.jks") -Force
    Copy-Item $SigningEnvPath (Join-Path $BackupsDir "monit-tour-release.signing.env") -Force
}

$SigningVars = @{}
Get-Content $SigningEnvPath | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { $SigningVars[$matches[1].Trim()] = $matches[2].Trim() }
}
$StorePass = $SigningVars["STORE_PASS"]
$KeyPass = $SigningVars["KEY_PASS"]

# 3. Compilar APK release nativo con Gradle
$SdkEscaped = $SdkDir.Replace('\', '\\').Replace(':', '\:')
"sdk.dir=$SdkEscaped" | Set-Content -Path (Join-Path $NativeDir "local.properties") -Encoding ascii

Push-Location $NativeDir
try {
    & .\gradlew.bat assembleRelease `
        "-PMONIT_API_BASE_URL=$ApiBaseUrl" `
        "-PMONIT_VERSION_CODE=$VersionCode" `
        "-PMONIT_VERSION_NAME=$VersionName" `
        --no-daemon
    if ($LASTEXITCODE -ne 0) { throw "Falló la compilación de Gradle." }
} finally {
    Pop-Location
}

$ReleaseDir = Join-Path $NativeDir "app\build\outputs\apk\release"
$BuiltApk = Get-ChildItem $ReleaseDir -Filter "*.apk" | Select-Object -First 1
if (-not $BuiltApk) { throw "No se encontró APK en $ReleaseDir." }

$AlignedApk = Join-Path $ReleaseDir "moveflow-aligned.apk"
$FinalApk = Join-Path $DataAndroidDir "moveflow.apk"

Remove-Item $AlignedApk -ErrorAction SilentlyContinue
& $Zipalign -f -p 4 $BuiltApk.FullName $AlignedApk
if ($LASTEXITCODE -ne 0) { throw "Error en zipalign." }

& $Apksigner sign `
    --ks $KeystorePath `
    --ks-key-alias $KeyAlias `
    --ks-pass "pass:$StorePass" `
    --key-pass "pass:$KeyPass" `
    --out $FinalApk `
    $AlignedApk
if ($LASTEXITCODE -ne 0) { throw "Error en apksigner." }

& $Apksigner verify --print-certs $FinalApk | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Falló verificación de firma del APK." }

# 4. Actualizar release.json
$ApkHash = (Get-FileHash -Path $FinalApk -Algorithm SHA256).Hash.ToLower()
$ApkSizeMb = [Math]::Round((Get-Item $FinalApk).Length / 1MB, 2)
$ReleaseMeta = [ordered]@{
    package_id   = $PackageId
    host         = $Domain
    version_code = $VersionCode
    version_name = $VersionName
    notes        = $Notes
    published_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    sha256       = $ApkHash
    size_mb      = $ApkSizeMb
}
$ReleaseJson = ConvertTo-Json -InputObject $ReleaseMeta -Depth 3
[IO.File]::WriteAllText((Join-Path $DataAndroidDir "release.json"), $ReleaseJson + "`n", [Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "OK! APK nativo publicado en: $FinalApk ($ApkSizeMb MB)" -ForegroundColor Green
Write-Host "    Link de descarga: https://$Domain/app" -ForegroundColor Cyan

# 5. Instalación en S22 vía ADB
if ($Install) {
    Write-Host "==> Instalando APK nativo en dispositivo Android vía ADB..." -ForegroundColor Cyan
    $devices = & $Adb devices 2>&1 | Out-String
    if ($devices -notmatch "\tdevice") {
        try {
            Start-ScheduledTask -TaskName "ADB_Persistent_Server" -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 3
        } catch {}
    }
    & $Adb install -r $FinalApk
    if ($LASTEXITCODE -ne 0) { throw "Error instalando APK vía ADB." }
    Write-Host "OK! App nativa instalada en el dispositivo." -ForegroundColor Green
}
