@echo off
echo Stopt alle draaiende LTC-app vensters (python met app.py of start.pyw).
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'app\.py|start\.pyw' } | ForEach-Object { Write-Host ('Gestopt: ' + $_.ProcessId + '  ' + $_.CommandLine); Stop-Process -Id $_.ProcessId -Force }"
echo.
echo Klaar. Start nu start-echt-meekijken.bat opnieuw.
pause
