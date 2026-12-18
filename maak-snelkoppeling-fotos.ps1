# maak-snelkoppeling-fotos.ps1 - zet snelkoppelingen "LTC Foto's" (kijkstand) op het bureaublad en in het startmenu.
# Starten: rechtsklik > Uitvoeren met PowerShell, of: powershell -ExecutionPolicy Bypass -File maak-snelkoppeling-fotos.ps1
$ErrorActionPreference = "Stop"
$map = $PSScriptRoot
$pythonw = Join-Path $map ".venv\Scripts\pythonw.exe"
$start = Join-Path $map "kijken.pyw"
$icoon = Join-Path $map "static\ltc.ico"
if (-not (Test-Path $pythonw)) { Write-Host "pythonw.exe niet gevonden in .venv. Draai eerst installeer.ps1." -ForegroundColor Red; exit 1 }
$shell = New-Object -ComObject WScript.Shell
$plekken = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
foreach ($p in $plekken) {
  $pad = Join-Path $p "LTC Foto's.lnk"
  $lnk = $shell.CreateShortcut($pad)
  $lnk.TargetPath = $pythonw
  $lnk.Arguments = '"' + $start + '"'
  $lnk.WorkingDirectory = $map
  $lnk.IconLocation = $icoon
  $lnk.Description = "LTC Foto's (kijken in je Fotobibliotheek)"
  $lnk.Save()
  Write-Host "Snelkoppeling gemaakt: $pad" -ForegroundColor Green
}
Write-Host "Klaar. Open LTC Foto's via het bureaublad of het startmenu."
