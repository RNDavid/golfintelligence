@echo off
rem Double-click to start Golf Swing Analyzer; it opens in your browser.
rem Videos and results are kept in the "data" folder next to this file.
cd /d "%~dp0"
set IMAGE=golf-analyzer:latest
set NAME=golf-analyzer
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker is not running. Open Docker Desktop, wait until it says it is running, then try again.
  pause
  exit /b 1
)
rem Load the app the first time, and again when these files are a newer version.
set WANT=
if exist image-version.txt set /p WANT=<image-version.txt
set HAVE=
for /f "delims=" %%v in ('docker image inspect -f "{{.Config.Labels.golf_analyzer_version}}" %IMAGE% 2^>nul') do set "HAVE=%%v"
set LOAD=
if not defined HAVE set LOAD=1
if defined WANT if not "%HAVE%"=="%WANT%" set LOAD=1
if defined LOAD if exist golf-analyzer-image.tar.xz (
  echo Loading the app into Docker, about a minute...
  docker load -i golf-analyzer-image.tar.xz
  if errorlevel 1 (
    echo Could not load the app, see above.
    pause
    exit /b 1
  )
)
rem Still running an older version? Replace it; saved swings in "data" are kept.
set IMGV=
for /f "delims=" %%v in ('docker image inspect -f "{{.Config.Labels.golf_analyzer_version}}" %IMAGE% 2^>nul') do set "IMGV=%%v"
set CONV=
for /f "delims=" %%v in ('docker inspect -f "{{.Config.Labels.golf_analyzer_version}}" %NAME% 2^>nul') do set "CONV=%%v"
if not "%CONV%"=="%IMGV%" docker rm -f %NAME% >nul 2>&1
set RUNNING=
for /f %%r in ('docker inspect -f "{{.State.Running}}" %NAME% 2^>nul') do set RUNNING=%%r
if not "%RUNNING%"=="true" (
  docker rm -f %NAME% >nul 2>&1
  if not exist data mkdir data
  echo Starting Golf Swing Analyzer...
  docker run -d --name %NAME% -p 127.0.0.1:8081:8081 -v "%cd%\data:/data" --restart unless-stopped %IMAGE% >nul
  if errorlevel 1 (
    echo Something went wrong, see above.
    pause
    exit /b 1
  )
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
