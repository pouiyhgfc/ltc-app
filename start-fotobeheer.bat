@echo off
cd /d "%~dp0"
set "PATH=C:\Users\Idrie\AppData\Local\Programs\ExifTool;%PATH%"
echo Pakketten controleren...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r vereisten.txt
echo Fotobeheer start met je ECHTE bestanden. Eerst altijd proefdraaien. Logboek: fotobeheer.log
echo.
".venv\Scripts\python.exe" -u app.py --log fotobeheer.log
echo.
echo Gestopt met code %ERRORLEVEL%. Laat Claude weten dat dit venster klaar is.
pause
