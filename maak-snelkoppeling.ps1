# maak-snelkoppeling.ps1 - zet snelkoppelingen "LTC-app" op het bureaublad en in het startmenu.
# Starten: rechtsklik > Uitvoeren met PowerShell, of: powershell -ExecutionPolicy Bypass -File maak-snelkoppeling.ps1
$ErrorActionPreference = "Stop"
$map = $PSScriptRoot
$pythonw = Join-Path $map ".venv\Scripts\pythonw.exe"
$start = Join-Path $map "start.pyw"
$icoon = Join-Path $map "static\ltc.ico"
if (-not (Test-Path $pythonw)) { Write-Host "pythonw.exe niet gevonden in .venv. Draai eerst installeer.ps1." -ForegroundColor Red; exit 1 }
$shell = New-Object -ComObject WScript.Shell
$plekken = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
foreach ($p in $plekken) {
  $lnk = $shell.CreateShortcut((Join-Path $p "LTC-app.lnk"))
  $lnk.TargetPath = $pythonw
  $lnk.Arguments = '"' + $start + '"'
  $lnk.WorkingDirectory = $map
  $lnk.IconLocation = $icoon
  $lnk.Description = "LTC-app (Fotobeheer)"
  $lnk.Save()
  Write-Host "Snelkoppeling gemaakt: $(Join-Path $p 'LTC-app.lnk')" -ForegroundColor Green
}
# 16 dec: Windows onthoudt iconen per pad; ververs de icoon-cache zodat het nieuwe oranje-zwarte icoon meteen zichtbaar is.
try { & "$env:WINDIR\System32\ie4uinit.exe" -show } catch { Write-Host "Icoon verversen lukte niet; na opnieuw aanmelden is het nieuwe icoon er." -ForegroundColor Yellow }
Write-Host "Klaar. Open de LTC-app via het bureaublad of het startmenu."
