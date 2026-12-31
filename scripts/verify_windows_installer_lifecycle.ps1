$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $repoRoot 'dist'
$installer = Get-ChildItem -LiteralPath $dist -Filter 'ocbrain-*-setup.exe' | Select-Object -First 1
if (-not $installer) { throw 'NSIS installer artifact is missing' }

$installDir = Join-Path $env:RUNNER_TEMP ("ocbrain-f08-" + $env:GITHUB_RUN_ID + "-" + $env:GITHUB_RUN_ATTEMPT)
if (Test-Path -LiteralPath $installDir) { throw "Refusing to reuse existing test installation path: $installDir" }

$stateRoot = Join-Path $env:LOCALAPPDATA 'OCBrain'
$marker = Join-Path $stateRoot '.f08-package-lifecycle-sentinel'
$stateRootExisted = Test-Path -LiteralPath $stateRoot
New-Item -ItemType Directory -Force -Path $stateRoot | Out-Null
if (Test-Path -LiteralPath $marker) { throw 'Refusing to overwrite pre-existing user state marker' }
Set-Content -LiteralPath $marker -Value 'preserve this user state' -NoNewline

$desktopShortcut = Join-Path ([Environment]::GetFolderPath('Desktop')) 'OCBrain.lnk'
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'

function Invoke-Installer {
    $process = Start-Process -FilePath $installer.FullName -ArgumentList @("/S", "/D=$installDir") -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS installer failed with exit code $($process.ExitCode)" }
}

try {
    Invoke-Installer
    $required = @('ocbrain.exe', 'ocbrain-start.exe', 'LICENSE', 'NOTICE', 'third-party-licenses-windows.json', 'uninstall.exe')
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Installer omitted $path" }
    }
    if (-not (Test-Path -LiteralPath $desktopShortcut -PathType Leaf)) { throw 'Desktop shortcut was not created' }
    $startup = Get-ItemPropertyValue -Path $runKey -Name 'OCBrain' -ErrorAction SilentlyContinue
    if ($startup -ne (Join-Path $installDir 'ocbrain-start.exe')) { throw 'Startup registry value does not match installed service executable' }

    # Compile a second installer with a higher version to test a real in-place upgrade.
    $version = (Get-Content -LiteralPath (Join-Path $repoRoot 'version.txt') -Raw).Trim()
    $upgradeVersion = "$version.1"
    $nsiPath = Join-Path $dist 'ocbrain_installer.nsi'
    $upgradeNsiPath = Join-Path $dist 'ocbrain_installer_upgrade.nsi'
    $upgradeInstaller = Join-Path $dist ("ocbrain-" + $upgradeVersion + "-upgrade-setup.exe")
    $nsi = Get-Content -LiteralPath $nsiPath -Raw
    $nsi = [regex]::Replace($nsi, '(?m)^!define APP_VERSION "[^"]+"
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "In-place update removed $path" }
    }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Installer modified persistent user data' }

    $uninstaller = Join-Path $installDir 'uninstall.exe'
    $process = Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS uninstaller failed with exit code $($process.ExitCode)" }
    if (Test-Path -LiteralPath $installDir) { throw 'Uninstaller left the application installation directory behind' }
    if (Test-Path -LiteralPath $desktopShortcut) { throw 'Uninstaller left the desktop shortcut behind' }
    $startup = Get-ItemPropertyValue -Path $runKey -Name 'OCBrain' -ErrorAction SilentlyContinue
    if ($null -ne $startup) { throw 'Uninstaller left the startup registry value behind' }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Uninstaller removed or modified persistent user data' }
    Write-Host '[package-lifecycle] Windows install -> in-place update -> uninstall PASS'
}
finally {
    if (Test-Path -LiteralPath $installDir) {
        $uninstaller = Join-Path $installDir 'uninstall.exe'
        if (Test-Path -LiteralPath $uninstaller) {
            Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru | Out-Null
        }
    }
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
    if (-not $stateRootExisted -and (Test-Path -LiteralPath $stateRoot)) {
        $remaining = Get-ChildItem -LiteralPath $stateRoot -Force -ErrorAction SilentlyContinue
        if (-not $remaining) { Remove-Item -LiteralPath $stateRoot -Force }
    }
}
, ('!define APP_VERSION "' + $upgradeVersion + '"'), 1)
    $nsi = [regex]::Replace($nsi, '(?m)^OutFile "ocbrain-[^"]+-setup\.exe"
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "In-place update removed $path" }
    }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Installer modified persistent user data' }

    $uninstaller = Join-Path $installDir 'uninstall.exe'
    $process = Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS uninstaller failed with exit code $($process.ExitCode)" }
    if (Test-Path -LiteralPath $installDir) { throw 'Uninstaller left the application installation directory behind' }
    if (Test-Path -LiteralPath $desktopShortcut) { throw 'Uninstaller left the desktop shortcut behind' }
    $startup = Get-ItemPropertyValue -Path $runKey -Name 'OCBrain' -ErrorAction SilentlyContinue
    if ($null -ne $startup) { throw 'Uninstaller left the startup registry value behind' }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Uninstaller removed or modified persistent user data' }
    Write-Host '[package-lifecycle] Windows install -> in-place update -> uninstall PASS'
}
finally {
    if (Test-Path -LiteralPath $installDir) {
        $uninstaller = Join-Path $installDir 'uninstall.exe'
        if (Test-Path -LiteralPath $uninstaller) {
            Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru | Out-Null
        }
    }
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
    if (-not $stateRootExisted -and (Test-Path -LiteralPath $stateRoot)) {
        $remaining = Get-ChildItem -LiteralPath $stateRoot -Force -ErrorAction SilentlyContinue
        if (-not $remaining) { Remove-Item -LiteralPath $stateRoot -Force }
    }
}
, ('OutFile "ocbrain-' + $upgradeVersion + '-upgrade-setup.exe"'), 1)
    if (-not $nsi.Contains('!define APP_VERSION "' + $upgradeVersion + '"')) { throw 'Could not set the higher NSIS app version' }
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
    $upgradeProcess = Start-Process -FilePath $upgradeInstaller -ArgumentList @('/S', "/D=$installDir") -Wait -PassThru
    if ($upgradeProcess.ExitCode -ne 0) { throw "NSIS in-place upgrade failed with exit code $($upgradeProcess.ExitCode)" }
    foreach ($name in $required) {
        $path = Join-Path $installDir $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "In-place update removed $path" }
    }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Installer modified persistent user data' }

    $uninstaller = Join-Path $installDir 'uninstall.exe'
    $process = Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "NSIS uninstaller failed with exit code $($process.ExitCode)" }
    if (Test-Path -LiteralPath $installDir) { throw 'Uninstaller left the application installation directory behind' }
    if (Test-Path -LiteralPath $desktopShortcut) { throw 'Uninstaller left the desktop shortcut behind' }
    $startup = Get-ItemPropertyValue -Path $runKey -Name 'OCBrain' -ErrorAction SilentlyContinue
    if ($null -ne $startup) { throw 'Uninstaller left the startup registry value behind' }
    if ((Get-Content -LiteralPath $marker -Raw) -ne 'preserve this user state') { throw 'Uninstaller removed or modified persistent user data' }
    Write-Host '[package-lifecycle] Windows install -> in-place update -> uninstall PASS'
}
finally {
    if (Test-Path -LiteralPath $installDir) {
        $uninstaller = Join-Path $installDir 'uninstall.exe'
        if (Test-Path -LiteralPath $uninstaller) {
            Start-Process -FilePath $uninstaller -ArgumentList '/S' -Wait -PassThru | Out-Null
        }
    }
    Remove-Item -LiteralPath $marker -Force -ErrorAction SilentlyContinue
    if (-not $stateRootExisted -and (Test-Path -LiteralPath $stateRoot)) {
        $remaining = Get-ChildItem -LiteralPath $stateRoot -Force -ErrorAction SilentlyContinue
        if (-not $remaining) { Remove-Item -LiteralPath $stateRoot -Force }
    }
}
