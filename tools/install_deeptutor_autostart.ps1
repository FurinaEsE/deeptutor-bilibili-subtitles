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

$template = [IO.File]::ReadAllText((Join-Path $assetDir 'Start-DeepTutor-Autostart.vbs.template'))
$vbsPath = Join-Path $scriptsDir 'Start-DeepTutor-Autostart.vbs'
$vbs = $template.Replace('@@START_CMD@@', $startCmd)
[IO.File]::WriteAllText($vbsPath, $vbs, [Text.Encoding]::ASCII)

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

$startup = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup'
New-Item -ItemType Directory -Path $startup -Force | Out-Null
$shortcutPath = Join-Path $startup 'DeepTutor.lnk'
if (Test-Path -LiteralPath $shortcutPath) {
    Remove-Item -LiteralPath $shortcutPath -Force
}
$wscript = Join-Path $env:WINDIR 'System32\wscript.exe'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $wscript
$shortcut.Arguments = '//B //NoLogo "' + $vbsPath + '"'
$shortcut.WorkingDirectory = $scriptsDir
$shortcut.Description = 'Start DeepTutor, local embedding and Bilibili subtitle console at sign-in'
$shortcut.WindowStyle = 7
$shortcut.Save()
Write-Output "Autostart shortcut: $shortcutPath"
