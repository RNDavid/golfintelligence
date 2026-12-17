@echo off
rem Double-click to stop Golf Swing Analyzer. Your analyses stay in the data folder.
docker rm -f golf-analyzer >nul 2>&1
echo Stopped.
pause
