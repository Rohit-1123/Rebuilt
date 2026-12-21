# Rebuilt as a Windows app: starts the servers with no console windows, opens the app in its own window,
# and stops everything when that window is closed. Works both installed (bundled Python and Node) and from a
# source checkout (uv and npm).
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$api = Join-Path $root 'api'
$web = Join-Path $root 'web'
$installed = Test-Path "$root\python\python.exe"

if ($installed) {
    $data = Join-Path $env:LOCALAPPDATA 'Rebuilt'
    $webPort = 47801
    $env:REBUILT_DATA = $data
    $env:REBUILT_NO_SEED = '1'
    $env:API_PORT = '47800'          # must match the address built into the web app (build.ps1)
    $env:PORT = "$webPort"
    $env:HOSTNAME = '127.0.0.1'      # this PC only
    $pgctl = "$root\python\Lib\site-packages\pgserver\pginstall\bin\pg_ctl.exe"
} else {
    $data = Join-Path $api 'var'
    $webPort = 3000
    $pgctl = "$api\.venv\Lib\site-packages\pgserver\pginstall\bin\pg_ctl.exe"
}
$url = "http://localhost:$webPort"
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1

function Show-Problem($text) { (New-Object -ComObject WScript.Shell).Popup($text, 0, 'Rebuilt', 48) | Out-Null }
function Test-App { try { (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$webPort/api/v1/health" -TimeoutSec 3).StatusCode -eq 200 } catch { $false } }
function Open-Window {
    # Its own profile, so this process lives exactly as long as the app window.
    Start-Process $edge -PassThru -ArgumentList "--app=$url", "--user-data-dir=`"$data\window`"",
        '--no-first-run', '--disable-background-mode'
}

if (-not $edge) { Show-Problem 'Microsoft Edge was not found.'; exit 1 }
if (Test-App) { Open-Window | Out-Null; exit }   # already running: just show it

$logs = Join-Path $data 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$servers = @()
try {
    if ($installed) {
        $apiExe = "$root\python\python.exe"; $apiArgs = 'dev.py'
        $webExe = "$root\node\node.exe"; $webArgs = 'server.js'
    } else {
        if (-not (Test-Path "$web\node_modules")) { Start-Process cmd '/c npm install' -WorkingDirectory $web -WindowStyle Hidden -Wait }
        if (-not (Test-Path "$web\.next\BUILD_ID")) { Start-Process cmd '/c npm run build' -WorkingDirectory $web -WindowStyle Hidden -Wait }
        $apiExe = 'cmd'; $apiArgs = '/c uv run python dev.py'
        $webExe = 'cmd'; $webArgs = '/c npm run start'
    }
    $servers += Start-Process $apiExe $apiArgs -WorkingDirectory $api -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$logs\api.log" -RedirectStandardError "$logs\api-errors.log"
    $servers += Start-Process $webExe $webArgs -WorkingDirectory $web -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$logs\web.log" -RedirectStandardError "$logs\web-errors.log"

    $deadline = (Get-Date).AddMinutes(4)   # the first start creates the database
    while (-not (Test-App)) {
        if ((Get-Date) -gt $deadline -or ($servers | Where-Object HasExited)) { throw "Rebuilt did not start. See the logs in $logs" }
        Start-Sleep -Seconds 1
    }
    (Open-Window).WaitForExit()
}
catch { Show-Problem "$_" }
finally {
    # Stop the database properly first; killing it can make the next start slow.
    if ($servers -and (Test-Path "$data\pg\postmaster.pid")) {
        $ErrorActionPreference = 'Continue'
        & $pgctl -D "$data\pg" -w -m fast stop | Out-Null
    }
    foreach ($server in $servers) { if (-not $server.HasExited) { taskkill /PID $server.Id /T /F | Out-Null } }
}
