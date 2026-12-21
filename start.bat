@echo off
rem Double-click to run Rebuilt. Close it with Ctrl+C in each of the two server windows.
cd /d "%~dp0"

if not exist web\node_modules (pushd web & call npm install & popd)
if not exist web\.next\BUILD_ID (pushd web & call npm run build & popd)

start "Rebuilt server" /d "%~dp0api" cmd /k uv run python dev.py
start "Rebuilt app" /d "%~dp0web" cmd /k npm run start

echo Starting Rebuilt...
:wait
timeout /t 2 /nobreak >nul
curl -sf -o nul http://localhost:3000/api/v1/health || goto wait

if defined NO_OPEN exit /b
rem Opens in its own window, without browser tabs or an address bar.
start msedge --app=http://localhost:3000 || start http://localhost:3000
