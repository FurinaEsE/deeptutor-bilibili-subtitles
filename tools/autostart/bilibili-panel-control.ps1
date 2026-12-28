param(
    [ValidateSet('start', 'stop', 'status')]
    [string]$Action = 'start',
    [int]$Port = 8768
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtimeHome = Join-Path $root 'runtime'
$env:DEEPTUTOR_HOME = $runtimeHome
$stateUrl = "http://127.0.0.1:$Port/api/state"

function Get-PanelState {
    try {
        $state = Invoke-RestMethod -Uri $stateUrl -TimeoutSec 2
        if ($state.ok -eq $true -and $state.version -and $state.psObject.Properties.Name -contains 'logged_in') {
            return $state
        }
    } catch {}
    return $null
}

if ($Action -eq 'status') {
    $current = Get-PanelState
    if ($current) {
        Write-Output "running version=$($current.version) logged_in=$($current.logged_in)"
        exit 0
    }
    Write-Output "not running on port $Port"
    exit 1
}

if ($Action -eq 'stop') {
    $owned = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -match '^pythonw?(\.exe)?$' -and
        $_.CommandLine -match 'deeptutor_bili_subtitles\.panel' -and
        $_.CommandLine -match "--port\s+$Port(\s|$)"
    }
    foreach ($process in $owned) {
        try { Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop } catch {}
    }
    exit 0
}

$current = Get-PanelState
if ($current) {
    Write-Output "Subtitle console already running (version $($current.version))."
    exit 0
}

if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    Write-Error "Port $Port is occupied by a process that is not the subtitle console."
    exit 1
}

$cli = Join-Path $root '.venv\Scripts\deeptutor.exe'
$pluginInfo = $null
# A login or an in-place upgrade can briefly race the CLI and the plugin registry.
# Retry discovery for up to 20 seconds before reporting a real configuration error.
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    try {
        $candidate = & $cli plugin info io.github.furinaese.bilibili-subtitles | ConvertFrom-Json
        if ($LASTEXITCODE -eq 0 -and $candidate.installation.python_path -and $candidate.status -eq 'enabled') {
            $pluginInfo = $candidate
            break
        }
    } catch {}
    Start-Sleep -Milliseconds 500
}
if (-not $pluginInfo) {
    Write-Error 'The Bilibili subtitle plugin is not installed and enabled in DeepTutor.'
    exit 1
}

$python = $pluginInfo.installation.python_path
$pythonw = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
$executable = if (Test-Path -LiteralPath $pythonw) { $pythonw } else { $python }
Start-Process -FilePath $executable -ArgumentList @('-m', 'deeptutor_bili_subtitles.panel', '--port', "$Port", '--no-browser') -WorkingDirectory $env:USERPROFILE -WindowStyle Hidden | Out-Null

for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 500
    $current = Get-PanelState
    if ($current) {
        Write-Output "Subtitle console started (version $($current.version))."
        exit 0
    }
}
Write-Error "Subtitle console did not become ready at $stateUrl."
exit 1
