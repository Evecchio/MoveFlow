<#
.SYNOPSIS
  Compila, firma y publica el APK Android nativo (TWA) de Monit Tour sin pasar por Google Play.
.DESCRIPTION
  - Genera el keystore de firma la primera vez (y guarda un respaldo en app/backups/).
  - Genera el proyecto Android TWA con @bubblewrap/core apuntando al dominio fijo indicado.
  - Compila el APK release con Gradle, lo alinea y lo firma con apksigner.
  - Publica monit-tour.apk, release.json y assetlinks.json en app/data/android/ para que el backend
    los sirva directamente en /app/monit-tour.apk, /api/app/version y /.well-known/assetlinks.json.
  - Opcionalmente lo instala en el celular conectado por ADB (-Install).
.EXAMPLE
  .\scripts\build_android_apk.ps1 -Domain "203.0.113.10.nip.io" -VersionName "1.0.0" -Notes "Versión inicial"
.EXAMPLE
  .\scripts\build_android_apk.ps1 -Domain "203.0.113.10.nip.io" -BumpVersion -Install
#>
param(
    [Parameter(Mandatory = $false)]
    [string]$Domain = "",

    [Parameter(Mandatory = $false)]
    [string]$VersionName = "",

    [Parameter(Mandatory = $false)]
    [int]$VersionCode = 0,

    [switch]$BumpVersion,

    [Parameter(Mandatory = $false)]
    [string]$Notes = "Mejoras de estabilidad y rendimiento.",

    [switch]$SkipGradle,

    [switch]$Install
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$AndroidDir = Join-Path $RepoRoot "app\android"
$ProjectDir = Join-Path $AndroidDir "twa-project"
$DataAndroidDir = Join-Path $RepoRoot "app\data\android"
$BackupsDir = Join-Path $RepoRoot "app\backups"
$ManifestPath = Join-Path $AndroidDir "twa-manifest.json"
$KeystorePath = Join-Path $AndroidDir "monit-tour-release.jks"
$SigningEnvPath = Join-Path $AndroidDir ".signing.env"
$PackageId = "ar.com.monittour.central"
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
if (-not $env:JAVA_HOME) {
    throw "No se encontró JDK 17. Instalá JDK 17 o Android Studio y volvé a ejecutar."
}
$Keytool = Join-Path $env:JAVA_HOME "bin\keytool.exe"

$SdkDir = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } elseif ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { Join-Path $env:LOCALAPPDATA "Android\Sdk" }
if (-not (Test-Path $SdkDir)) {
    throw "No se encontró Android SDK en $SdkDir."
}
$env:ANDROID_HOME = $SdkDir
$env:ANDROID_SDK_ROOT = $SdkDir

$BuildToolsDir = Get-ChildItem (Join-Path $SdkDir "build-tools") -Directory |
    Sort-Object Name -Descending |
    Where-Object {
        (Test-Path (Join-Path $_.FullName "zipalign.exe")) -and
        (Test-Path (Join-Path $_.FullName "apksigner.bat"))
    } |
    Select-Object -First 1
if (-not $BuildToolsDir) {
    throw "No se encontró ningún build-tools con zipalign.exe y apksigner.bat en $SdkDir\build-tools."
}
$Zipalign = Join-Path $BuildToolsDir.FullName "zipalign.exe"
$Apksigner = Join-Path $BuildToolsDir.FullName "apksigner.bat"
$Adb = Join-Path $SdkDir "platform-tools\adb.exe"

# 2. Resolver dominio y versión
$PrevManifest = if (Test-Path $ManifestPath) { Get-Content $ManifestPath -Raw | ConvertFrom-Json } else { $null }

if (-not $Domain) {
    if ($PrevManifest -and $PrevManifest.host) {
        $Domain = $PrevManifest.host
    } else {
        throw "Indicá -Domain (ej: -Domain '203.0.113.10.nip.io')."
    }
}
$Domain = ($Domain -replace '^https?://', '' -replace '/.*$', '').Trim()

if ($VersionCode -le 0) {
    $prevCode = if ($PrevManifest -and $PrevManifest.appVersionCode) { [int]$PrevManifest.appVersionCode } else { 0 }
    if ($BumpVersion -or $prevCode -eq 0) {
        $VersionCode = $prevCode + 1
    } else {
        $VersionCode = $prevCode
    }
}
if (-not $VersionName) {
    if ($PrevManifest -and $PrevManifest.appVersionName -and -not $BumpVersion) {
        $VersionName = $PrevManifest.appVersionName
    } else {
        $VersionName = "1.0.$($VersionCode - 1)"
    }
}

Write-Host "==> Compilando Monit Tour Android v$VersionName (code $VersionCode) para https://$Domain" -ForegroundColor Cyan

# 3. Asegurar keystore y credenciales locales (fuera de Git)
function New-RandomPassword {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([Convert]::ToBase64String($bytes) -replace '[^a-zA-Z0-9]', '').Substring(0, 20)
}

if (-not (Test-Path $KeystorePath) -or -not (Test-Path $SigningEnvPath)) {
    Write-Host "==> Generando keystore de firma por única vez (se respalda en app\backups\)..." -ForegroundColor Yellow
    $storePass = New-RandomPassword
    # En PKCS12, storepass y keypass deben ser iguales
    $keyPass = $storePass

    & $Keytool -genkeypair `
        -v `
        -keystore $KeystorePath `
        -alias $KeyAlias `
        -keyalg RSA `
        -keysize 2048 `
        -validity 10000 `
        -storepass $storePass `
        -keypass $keyPass `
        -dname "CN=Monit Tour Central, OU=Operaciones, O=Monit Tour, L=Buenos Aires, ST=CABA, C=AR"
    if ($LASTEXITCODE -ne 0) { throw "Error generando keystore con keytool." }

    @(
        "STORE_PASS=$storePass"
        "KEY_PASS=$keyPass"
        "KEY_ALIAS=$KeyAlias"
    ) | Set-Content -Path $SigningEnvPath -Encoding ascii

    Copy-Item $KeystorePath (Join-Path $BackupsDir "monit-tour-release.jks") -Force
    Copy-Item $SigningEnvPath (Join-Path $BackupsDir "monit-tour-release.signing.env") -Force
    Write-Host "    Respaldo guardado en app\backups\monit-tour-release.jks (GUARDAR TAMBIÉN EN DRIVE/USB)." -ForegroundColor Green
}

$SigningVars = @{}
Get-Content $SigningEnvPath | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { $SigningVars[$matches[1].Trim()] = $matches[2].Trim() }
}
$StorePass = $SigningVars["STORE_PASS"]
$KeyPass = $SigningVars["KEY_PASS"]

# 4. Extraer huella SHA-256 del certificado
$KeytoolOut = & $Keytool -list -v -keystore $KeystorePath -alias $KeyAlias -storepass $StorePass 2>&1 | Out-String
if ($KeytoolOut -match 'SHA256:\s*([0-9A-F:]+)') {
    $Sha256Cert = $matches[1].Trim().ToUpper()
} else {
    throw "No se pudo extraer la huella SHA-256 del keystore."
}
Write-Host "    SHA-256 certificado: $Sha256Cert" -ForegroundColor DarkGray

# 5 y 6. Generar proyecto TWA y compilar APK release con Gradle
if (-not $SkipGradle) {
    Push-Location $AndroidDir
    try {
        if (-not (Test-Path (Join-Path $AndroidDir "node_modules\@bubblewrap\core"))) {
            Write-Host "==> Instalando @bubblewrap/core..." -ForegroundColor Cyan
            npm install --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "Error instalando dependencias en app\android." }
        }

        Write-Host "==> Generando proyecto Android TWA..." -ForegroundColor Cyan
        node generate.mjs `
            --host $Domain `
            --package-id $PackageId `
            --version-code $VersionCode `
            --version-name $VersionName `
            --keystore $KeystorePath `
            --alias $KeyAlias `
            --sha256 $Sha256Cert
        if ($LASTEXITCODE -ne 0) { throw "Error generando el proyecto TWA." }
    } finally {
        Pop-Location
    }

    $SdkEscaped = $SdkDir.Replace('\', '\\').Replace(':', '\:')
    "sdk.dir=$SdkEscaped" | Set-Content -Path (Join-Path $ProjectDir "local.properties") -Encoding ascii

    # Más memoria para R8 y menos GC thrashing en Windows
    $GradleProps = Join-Path $ProjectDir "gradle.properties"
    $propsContent = if (Test-Path $GradleProps) { Get-Content $GradleProps -Raw } else { "" }
    if ($propsContent -match 'org\.gradle\.jvmargs=') {
        $propsContent = $propsContent -replace 'org\.gradle\.jvmargs=.*', 'org.gradle.jvmargs=-Xmx3072m -XX:MaxMetaspaceSize=768m'
    } else {
        $propsContent += "`norg.gradle.jvmargs=-Xmx3072m -XX:MaxMetaspaceSize=768m`n"
    }
    [IO.File]::WriteAllText($GradleProps, $propsContent, [Text.UTF8Encoding]::new($false))

    Write-Host "==> Compilando APK con Gradle (assembleRelease)..." -ForegroundColor Cyan
    Push-Location $ProjectDir
    try {
        & .\gradlew.bat assembleRelease `
            "-Pandroid.injected.signing.store.file=$KeystorePath" `
            "-Pandroid.injected.signing.store.password=$StorePass" `
            "-Pandroid.injected.signing.key.alias=$KeyAlias" `
            "-Pandroid.injected.signing.key.password=$KeyPass" `
            --no-daemon
        if ($LASTEXITCODE -ne 0) { throw "Falló la compilación de Gradle." }
    } finally {
        Pop-Location
    }
}

$ReleaseDir = Join-Path $ProjectDir "app\build\outputs\apk\release"
$BuiltApk = Get-ChildItem $ReleaseDir -Filter "*.apk" | Select-Object -First 1
if (-not $BuiltApk) {
    throw "No se encontró ningún APK en $ReleaseDir."
}

$AlignedApk = Join-Path $ReleaseDir "monit-tour-aligned.apk"
$FinalApk = Join-Path $DataAndroidDir "monit-tour.apk"

# 7. Alinear y firmar (garantiza firma v1+v2+v3 limpia aunque Gradle haya dejado unsigned)
Remove-Item $AlignedApk -ErrorAction SilentlyContinue
& $Zipalign -f -p 4 $BuiltApk.FullName $AlignedApk
if ($LASTEXITCODE -ne 0) { throw "Error ejecutando zipalign." }

& $Apksigner sign `
    --ks $KeystorePath `
    --ks-key-alias $KeyAlias `
    --ks-pass "pass:$StorePass" `
    --key-pass "pass:$KeyPass" `
    --out $FinalApk `
    $AlignedApk
if ($LASTEXITCODE -ne 0) { throw "Error firmando el APK con apksigner." }

& $Apksigner verify --print-certs $FinalApk | Out-Null
if ($LASTEXITCODE -ne 0) { throw "La verificación de firma del APK falló." }

# 8. Publicar assetlinks.json y release.json para el backend
$AssetLinks = @(
    @{
        relation = @("delegate_permission/common.handle_all_urls")
        target   = @{
            namespace                = "android_app"
            package_name             = $PackageId
            sha256_cert_fingerprints = @($Sha256Cert)
        }
    }
)
$AssetLinksJson = ConvertTo-Json -InputObject $AssetLinks -Depth 5
[IO.File]::WriteAllText((Join-Path $DataAndroidDir "assetlinks.json"), $AssetLinksJson + "`n", [Text.UTF8Encoding]::new($false))

$ApkHash = (Get-FileHash -Path $FinalApk -Algorithm SHA256).Hash.ToLower()
$ApkSizeKb = [Math]::Round((Get-Item $FinalApk).Length / 1KB, 1)
$ReleaseMeta = [ordered]@{
    package_id   = $PackageId
    host         = $Domain
    version_code = $VersionCode
    version_name = $VersionName
    notes        = $Notes
    published_at = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    sha256       = $ApkHash
    size_kb      = $ApkSizeKb
}
$ReleaseJson = ConvertTo-Json -InputObject $ReleaseMeta -Depth 3
[IO.File]::WriteAllText((Join-Path $DataAndroidDir "release.json"), $ReleaseJson + "`n", [Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "OK! APK publicado en: $FinalApk ($ApkSizeKb KB)" -ForegroundColor Green
Write-Host "    assetlinks.json y release.json actualizados en: $DataAndroidDir" -ForegroundColor Green
Write-Host "    Link de descarga para usuarios: https://$Domain/app" -ForegroundColor Cyan

# 9. Instalación opcional en Samsung Galaxy S22 por ADB
if ($Install) {
    Write-Host "==> Instalando APK en dispositivo Android vía ADB..." -ForegroundColor Cyan
    $devices = & $Adb devices 2>&1 | Out-String
    if ($devices -notmatch "\tdevice") {
        try {
            Start-ScheduledTask -TaskName "ADB_Persistent_Server" -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 3
        } catch {}
        $devices = & $Adb devices 2>&1 | Out-String
        if ($devices -notmatch "\tdevice") {
            & $Adb connect 192.168.1.2:5555 | Out-Null
            Start-Sleep -Seconds 2
        }
    }
    & $Adb install -r $FinalApk
    if ($LASTEXITCODE -ne 0) { throw "Error instalando APK vía ADB." }
    Write-Host "OK! App instalada en el dispositivo." -ForegroundColor Green
}
