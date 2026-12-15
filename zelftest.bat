@echo off
cd /d "%~dp0"
set "PATH=C:\Users\Idrie\AppData\Local\Programs\ExifTool;%PATH%"
echo Zelftest start. Logboek: zelftest.log
echo.
".venv\Scripts\python.exe" -u zelftest.py
echo.
echo Klaar met code %ERRORLEVEL%. Laat Claude weten dat dit venster klaar is.
pause
