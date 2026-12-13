@echo off
rem Double-click to start Golf Swing Analyzer, then it opens in your browser.
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker is not running. Open Docker Desktop, wait until it says it is running, then try again.
  pause
  exit /b 1
)
echo Starting Golf Swing Analyzer. The first time takes a few minutes while it downloads and builds.
docker compose up -d --build
if errorlevel 1 (
  echo Something went wrong, see above.
  pause
  exit /b 1
)
echo Waiting for it to be ready...
for /l %%i in (1,1,90) do (
  curl -fs http://localhost:8081/api/health >nul 2>&1 && goto ready
  timeout /t 1 /nobreak >nul
)
:ready
start "" http://localhost:8081
echo Golf Swing Analyzer is running at http://localhost:8081 - you can close this window.
pause
