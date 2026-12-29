param(
    [string]$DeepTutorRoot = 'D:\Program Files\DeepTutor'
)

$ErrorActionPreference = 'Stop'
$assetDir = Join-Path $PSScriptRoot 'autostart'
$DeepTutorRoot = (Resolve-Path -LiteralPath $DeepTutorRoot).Path.TrimEnd('\')
$scriptsDir = Join-Path $DeepTutorRoot 'scripts'
$startCmd = Join-Path $DeepTutorRoot 'Start-DeepTutor.cmd'
$stopCmd = Join-Path $DeepTutorRoot 'Stop-DeepTutor.cmd'
if (-not (Test-Path -LiteralPath $startCmd) -or -not (Test-Path -LiteralPath $stopCmd)) {
    throw "DeepTutor start/stop scripts were not found under $DeepTutorRoot"
}
New-Item -ItemType Directory -Path $scriptsDir -Force | Out-Null

$helper = Join-Path $scriptsDir 'bilibili-panel-control.ps1'
Copy-Item -LiteralPath (Join-Path $assetDir 'bilibili-panel-control.ps1') -Destination $helper -Force

# v0.7.9 accidentally created a Windows sign-in shortcut. This integration is
# intentionally scoped to the DeepTutor launcher only: remove that legacy
# entry (and its VBS template) when it is ours, without touching unrelated
# Startup shortcuts.
$legacyVbs = Join-Path $scriptsDir 'Start-DeepTutor-Autostart.vbs'
$startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
$legacyShortcut = Join-Path $startup 'DeepTutor.lnk'
if (Test-Path -LiteralPath $legacyShortcut) {
    $shell = New-Object -ComObject WScript.Shell
    $existing = $shell.CreateShortcut($legacyShortcut)
    if ($existing.TargetPath -ieq (Join-Path $env:WINDIR 'System32\wscript.exe') -and
        $existing.Arguments -like '*Start-DeepTutor-Autostart.vbs*') {
        Remove-Item -LiteralPath $legacyShortcut -Force
        Write-Output "Removed legacy sign-in shortcut: $legacyShortcut"
    }
}
if (Test-Path -LiteralPath $legacyVbs) {
    Remove-Item -LiteralPath $legacyVbs -Force
    Write-Output "Removed legacy sign-in launcher: $legacyVbs"
}

function Backup-Launcher([string]$Path) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backup = "$Path.bak-bili-$stamp"
    Copy-Item -LiteralPath $Path -Destination $backup
    return $backup
}

# Patch Start-DeepTutor.cmd only when the panel hook is not already present.
$startText = [IO.File]::ReadAllText($startCmd)
$startMarker = 'bilibili-panel-control.ps1" -Action start'
if (-not $startText.Contains($startMarker)) {
    $startAnchor = 'echo Waiting for the local service, then opening your browser...'
    if (-not $startText.Contains($startAnchor)) {
        throw 'Unrecognized Start-DeepTutor.cmd layout; no change was made.'
    }
    $backup = Backup-Launcher $startCmd
    $startBlock = @(
        'echo Starting the Bilibili subtitle console...'
        'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bilibili-panel-control.ps1" -Action start'
        'if errorlevel 1 ('
        '    echo WARNING: The Bilibili subtitle console could not be started.'
        '    echo The embedded player may show a connection error. Check the installed DeepTutor plugin.'
        ')'
        ''
    ) -join "`r`n"
    $startText = $startText.Replace($startAnchor, $startBlock + $startAnchor)
    [IO.File]::WriteAllText($startCmd, $startText, [Text.Encoding]::ASCII)
    Write-Output "Patched startup script; backup: $backup"
} else {
    Write-Output 'Startup script already includes the subtitle console hook.'
}

# Patch Stop-DeepTutor.cmd so stopping DeepTutor does not leave the panel behind.
$stopText = [IO.File]::ReadAllText($stopCmd)
$stopMarker = 'bilibili-panel-control.ps1" -Action stop'
if (-not $stopText.Contains($stopMarker)) {
    $stopAnchor = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%DT_EMBED%" -Action stop'
    if (-not $stopText.Contains($stopAnchor)) {
        throw 'Unrecognized Stop-DeepTutor.cmd layout; no change was made.'
    }
    $backup = Backup-Launcher $stopCmd
    $stopBlock = @(
        'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bilibili-panel-control.ps1" -Action stop'
        'if errorlevel 1 ('
        '    echo WARNING: DeepTutor stopped, but the Bilibili subtitle console could not be stopped.'
        ')'
    ) -join "`r`n"
    $stopText = $stopText.Replace($stopAnchor, $stopBlock + "`r`n" + $stopAnchor)
    [IO.File]::WriteAllText($stopCmd, $stopText, [Text.Encoding]::ASCII)
    Write-Output "Patched stop script; backup: $backup"
} else {
    Write-Output 'Stop script already includes the subtitle console hook.'
}

Write-Output 'Integration scope: DeepTutor launcher only; no Windows sign-in shortcut was created.'
Write-Output "Start DeepTutor with: $startCmd"
