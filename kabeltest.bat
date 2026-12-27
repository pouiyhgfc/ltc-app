@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -u kabeltest.py
echo.
echo Klaar. Laat Claude weten dat de kabeltest klaar is.
pause
