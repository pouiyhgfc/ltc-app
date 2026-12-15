@echo off
cd /d "%~dp0"
set "PATH=C:\Users\Idrie\AppData\Local\Programs\ExifTool;%PATH%"
title LTC-app OUDE TELEFOON (poort 8791) - dit venster open laten
echo OUDE TELEFOON: sluit alleen de oude telefoon aan. De app draait op http://127.0.0.1:8791
".venv\Scripts\python.exe" -u app.py --config config.oude-telefoon.json --geen-browser --log data_oude_telefoon.log
