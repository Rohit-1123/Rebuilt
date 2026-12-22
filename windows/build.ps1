# Builds dist\Rebuilt-Setup-<version>.exe. Needs uv, Node and Inno Setup 6 on the build PC only.
param([string]$Version = '0.2.0')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$out = Join-Path $root 'dist\app'
function Invoke-Step($name, [scriptblock]$step) {
    Write-Host "== $name"
    $global:LASTEXITCODE = 0
    & $step
    if ($LASTEXITCODE -ge 8 -or ($LASTEXITCODE -ne 0 -and $name -notlike 'Copy*')) { throw "$name failed ($LASTEXITCODE)" }
}
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null

Invoke-Step 'Copy Python' {
    # base_prefix is the real, relocatable Python, not the project's virtual environment.
    $base = (& uv run --project "$root\api" python -c "import sys; print(sys.base_prefix)").Trim()
    robocopy $base "$out\python" /E /XD __pycache__ /NFL /NDL /NJH /NJS | Out-Null
    Remove-Item "$out\python\Lib\EXTERNALLY-MANAGED" -ErrorAction SilentlyContinue
}
Invoke-Step 'Install Python packages' {
    Push-Location "$root\api"
    uv export --frozen --no-dev --no-hashes --no-emit-project -o "$out\requirements.txt" -q
    uv pip install --python "$out\python\python.exe" --link-mode copy -r "$out\requirements.txt" -q
    Pop-Location
}
Invoke-Step 'Build web app' {
    Push-Location "$root\web"
    $env:STANDALONE = '1'; $env:API_URL = 'http://127.0.0.1:47800'; $env:NEXT_TELEMETRY_DISABLED = '1'
    npm run build
    Remove-Item Env:STANDALONE, Env:API_URL
    Pop-Location
}
Invoke-Step 'Copy web app' {
    robocopy "$root\web\.next\standalone" "$out\web" /E /NFL /NDL /NJH /NJS | Out-Null
    robocopy "$root\web\.next\static" "$out\web\.next\static" /E /NFL /NDL /NJH /NJS | Out-Null
    robocopy "$root\web\public" "$out\web\public" /E /NFL /NDL /NJH /NJS | Out-Null
    # That build proxies to the installed app (port 47800). Remove it so start.bat and launch.ps1 rebuild.
    Remove-Item -Recurse -Force "$root\web\.next"
}
Invoke-Step 'Copy API' {
    robocopy "$root\api\app" "$out\api\app" /E /XD __pycache__ /NFL /NDL /NJH /NJS | Out-Null
    robocopy "$root\api\migrations" "$out\api\migrations" /E /XD __pycache__ /NFL /NDL /NJH /NJS | Out-Null
    Copy-Item "$root\api\dev.py", "$root\api\alembic.ini" "$out\api"
    New-Item -ItemType Directory -Force "$out\node", "$out\windows" | Out-Null
    Copy-Item (Get-Command node).Source "$out\node\node.exe"
    Copy-Item "$PSScriptRoot\launch.ps1", "$PSScriptRoot\restore.ps1", "$PSScriptRoot\rebuilt.ico" "$out\windows"
}
Invoke-Step 'Make installer' {
    $iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    & $iscc "/DVersion=$Version" /Qp "$PSScriptRoot\installer.iss"
}
Get-Item "$root\dist\Rebuilt-Setup-$Version.exe" | ForEach-Object { "Built $($_.FullName), $([math]::Round($_.Length/1MB)) MB" }
