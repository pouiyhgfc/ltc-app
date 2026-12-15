@echo off
cd /d "%~dp0"
set "PATH=C:\Users\Idrie\AppData\Local\Programs\ExifTool;%PATH%"
title LTC-app ECHT (poort 8765, Claude kijkt mee) - dit venster open laten
echo ECHTE bibliotheek. Claude bedient de app via de browser. Sluit de gewone LTC-app eerst.
".venv\Scripts\python.exe" -u app.py --config config.json --geen-browser --log data\echt.log
