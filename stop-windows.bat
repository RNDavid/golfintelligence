@echo off
rem Double-click to stop Golf Swing Analyzer. Your analyses are kept in the data folder.
cd /d "%~dp0"
docker compose down
echo Stopped.
pause
