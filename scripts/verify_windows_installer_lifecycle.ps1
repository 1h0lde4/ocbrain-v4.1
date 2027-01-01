$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $repoRoot 'dist'
$installerCandidates = Get-ChildItem -LiteralPath $dist -Filter 'ocbrain-*-setup.exe' |
    Where-Object { $_.Name -notmatch '-upgrade-setup\.exe$' }
$installer = $installerCandidates | Select-Object -First 1
if (-not $installer) { throw 'NSIS installer artifact is missing' }

$installDir = Join-Path $env:RUNNER_TEMP ("ocbrain-f08-" + $env:GITHUB_RUN_ID + "-" + $env:GITHUB_RUN_ATTEMPT)
if (Test-Path -LiteralPath $installDir) { throw "Refusing to reuse existing test installation path: $installDir" }

$previousLocalAppData = $env:LOCALAPPDATA
$runtimeHome = Join-Path $env:RUNNER_TEMP ("ocbrain-f08-appdata-" + $env:GITHUB_RUN_ID + "-" + $env:GITHUB_RUN_ATTEMPT)
$stateRoot = Join-Path $runtimeHome 'OCBrain'
$marker = Join-Path $stateRoot '.f08-package-lifecycle-sentinel'
$runtimeHomeCreated = $false

$desktopShortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) 'OCBrain.lnk'
if (Test-Path -LiteralPath $desktopShortcut) { throw 'Refusing to overwrite a pre-existing OCBrain desktop shortcut' }
$runKey = 'Software\Microsoft\Windows\CurrentVersion\Run'
function Get-OcBrainStartupValue {
    $registryKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($runKey, $false)
    if ($null -eq $registryKey) { return $null }
    try {
        return $registryKey.GetValue(
            'OCBrain',
            $null,
            [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames
        )
    }
    finally {
        $registryKey.Dispose()
    }
}
$previousStartup = Get-OcBrainStartupValue
if ($null -ne $previousStartup) { throw 'Refusing to overwrite a pre-existing OCBrain startup value' }

$upgradeNsiPath = Join-Path $dist 'ocbrain_installer_upgrade.nsi'
$upgradeInstaller = $null

function Invoke-Installer([string]$Path) {
    $process = Start-Process -FilePath $Path -ArgumentList @('/S', "/D=$installDir") -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS installer failed with exit code $($process.ExitCode): $Path" }
}

try {
    if (Test-Path -LiteralPath $runtimeHome) { throw "Refusing to reuse isolated runtime root: $runtimeHome" }
    # The runtime resolves %LOCALAPPDATA%\OCBrain; point it at this run's
    # isolated tree so lifecycle checks never read or mutate the real user state.
    $env:LOCALAPPDATA = $runtimeHome
    New-Item -ItemType Directory -Force -Path $stateRoot | Out-Null
    $runtimeHomeCreated = $true
    if (Test-Path -LiteralPath $marker) { throw 'Refusing to overwrite pre-existing user state marker' }
    Set-Content -LiteralPath $marker -Value 'preserve this user state' -NoNewline

    Invoke-Installer $installer.FullName
    $required = @('ocbrain.exe', 'ocbrain-start.exe', 'LICENSE', 'NOTICE', 'NOTICE.thirdparty', 'third-party-licenses-windows.json', 'uninstall.exe')
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Installer omitted $path" }
    }
    $sourceNotice = Join-Path $dist 'NOTICE.thirdparty'
    $installedNotice = Join-Path $installDir 'NOTICE.thirdparty'
    if ((Get-FileHash -LiteralPath $sourceNotice -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $installedNotice -Algorithm SHA256).Hash) {
        throw 'Installed third-party NOTICE differs from the current Windows build report'
    }
    if (-not (Test-Path -LiteralPath $desktopShortcut -PathType Leaf)) { throw 'Desktop shortcut was not created' }
    $startup = Get-OcBrainStartupValue
    if ($startup -ne (Join-Path $installDir 'ocbrain-start.exe')) { throw 'Startup registry value does not match installed service executable' }

    if ($env:GITHUB_EVENT_NAME -eq 'pull_request') {
        if ([string]::IsNullOrWhiteSpace($env:OCBRAIN_LEGACY_BASE_SHA)) {
            throw 'Pull-request migration proof has no exact base commit SHA'
        }
        $legacySource = Join-Path $repoRoot 'legacy-source'
        if (-not (Test-Path -LiteralPath (Join-Path $legacySource 'pyproject.toml') -PathType Leaf)) {
            throw 'Pre-PR legacy-source checkout is missing'
        }
        $migrationVerifier = Join-Path $repoRoot 'scripts\verify_legacy_wheel_migration.py'
        & python $migrationVerifier --legacy-source $legacySource --expected-base-sha $env:OCBRAIN_LEGACY_BASE_SHA --service-binary (Join-Path $installDir 'ocbrain-start.exe') --runtime-root $stateRoot
        if ($LASTEXITCODE -ne 0) {
            throw "Pre-PR wheel to native Windows migration proof failed with exit code $LASTEXITCODE"
        }
    }
    else {
        Write-Host '[legacy-wheel-migration] SKIP: exact PR base checkout is available only on pull_request runs'
    }

    # Compile a second installer with a higher version to test a real in-place upgrade.
    $version = (Get-Content -LiteralPath (Join-Path $repoRoot 'version.txt') -Raw).Trim()
    $upgradeVersion = "$version.1"
    $nsiPath = Join-Path $dist 'ocbrain_installer.nsi'
    $nsi = Get-Content -LiteralPath $nsiPath -Raw
    $nsi = $nsi.Replace("`r`n", "`n")
    $appVersionPattern = '(?m)^!define APP_VERSION "[^"]+"$'
    $outFilePattern = '(?m)^OutFile "ocbrain-[^"]+-setup\.exe"$'
    if (-not [regex]::IsMatch($nsi, $appVersionPattern)) { throw 'NSIS script has no APP_VERSION define' }
    if (-not [regex]::IsMatch($nsi, $outFilePattern)) { throw 'NSIS script has no versioned OutFile declaration' }
    $nsi = [regex]::Replace($nsi, $appVersionPattern, ('!define APP_VERSION "' + $upgradeVersion + '"'), 1)
    $nsi = [regex]::Replace($nsi, $outFilePattern, ('OutFile "ocbrain-' + $upgradeVersion + '-upgrade-setup.exe"'), 1)
    if (-not $nsi.Contains('!define APP_VERSION "' + $upgradeVersion + '"')) { throw 'Could not set the higher NSIS app version' }
    $upgradeInstaller = Join-Path $dist ("ocbrain-" + $upgradeVersion + "-upgrade-setup.exe")
    Set-Content -LiteralPath $upgradeNsiPath -Value $nsi -NoNewline

    $makensis = 'C:\Program Files (x86)\NSIS\makensis.exe'
    if (-not (Test-Path -LiteralPath $makensis -PathType Leaf)) { throw 'NSIS compiler is missing from the hosted runner' }
    Push-Location $dist
    try {
        & $makensis 'ocbrain_installer_upgrade.nsi'
        if ($LASTEXITCODE -ne 0) { throw "NSIS upgrade installer build failed with exit code $LASTEXITCODE" }
    }
    finally { Pop-Location }
    if (-not (Test-Path -LiteralPath $upgradeInstaller -PathType Leaf)) { throw 'Higher-version NSIS installer was not produced' }

    Invoke-Installer $upgradeInstaller
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Higher-version update removed $path" }
    }
    if ((Get-FileHash -LiteralPath $sourceNotice -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $installedNotice -Algorithm SHA256).Hash) {
        throw 'In-place upgrade changed or replaced the generated third-party NOTICE'
    }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Installer modified persistent user data' }

    $uninstaller = Join-Path $installDir 'uninstall.exe'
    $process = Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS uninstaller failed with exit code $($process.ExitCode)" }
    if (Test-Path -LiteralPath $installDir) { throw 'Uninstaller left the application installation directory behind' }
    if (Test-Path -LiteralPath $desktopShortcut) { throw 'Uninstaller left the desktop shortcut behind' }
    $startup = Get-OcBrainStartupValue
    if ($null -ne $startup) { throw 'Uninstaller left the startup registry value behind' }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Uninstaller removed or modified persistent user data' }
    Write-Host '[package-lifecycle] Windows install -> higher-version upgrade -> uninstall PASS'
}
finally {
    if (Test-Path -LiteralPath $installDir) {
        $uninstaller = Join-Path $installDir 'uninstall.exe'
        if (Test-Path -LiteralPath $uninstaller) {
            Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru | Out-Null
        }
        if (Test-Path -LiteralPath $installDir) {
            Remove-Item -LiteralPath $installDir -Recurse -Force
        }
    }
    if ($null -ne $upgradeInstaller) {
        Remove-Item -LiteralPath $upgradeInstaller -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $upgradeNsiPath -Force -ErrorAction SilentlyContinue
    if ($runtimeHomeCreated -and (Test-Path -LiteralPath $runtimeHome)) {
        Remove-Item -LiteralPath $runtimeHome -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($null -eq $previousLocalAppData) {
        Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue
    }
    else {
        $env:LOCALAPPDATA = $previousLocalAppData
    }
}
