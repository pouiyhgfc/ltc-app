@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0maak-snelkoppeling.ps1"
echo.
echo Klaar. Dit venster mag dicht.
pause
