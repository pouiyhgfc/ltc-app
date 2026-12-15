# Fotobeheer (prototype) - installatie en zelftest.
# Start: rechtsklik op dit bestand > "Uitvoeren met PowerShell"
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
$Log = Join-Path $App "installatie.log"
$Utf8 = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($Log, "Installatie $(Get-Date)`r`n", $Utf8)
function Meld($t, $kleur = "Gray") { Write-Host $t -ForegroundColor $kleur; [IO.File]::AppendAllText($Log, "$t`r`n", $Utf8) }
function Stap($t) { Meld "`r`n== $t" "Cyan" }

Stap "1. Python"
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { Meld "Python niet gevonden. Installeer Python 3.11 of nieuwer en start dit script opnieuw." "Red"; Read-Host "Enter om te sluiten"; exit 1 }
& python --version 2>&1 | ForEach-Object { Meld "$_" }

Stap "2. Eigen Python-omgeving (.venv) met pakketten"
$venv = Join-Path $App ".venv"
$vpy = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $vpy)) { & python -m venv $venv 2>&1 | ForEach-Object { Meld "$_" } }
& $vpy -m pip install --upgrade pip -q 2>&1 | ForEach-Object { Meld "$_" }
& $vpy -m pip install -q -r (Join-Path $App "vereisten.txt") 2>&1 | ForEach-Object { Meld "$_" }
& $vpy -c "import PIL, pillow_heif, timezonefinder; print('pakketten ok')" 2>&1 | ForEach-Object { Meld "$_" }

Stap "3. ExifTool"
$exif = (Get-Command exiftool -ErrorAction SilentlyContinue).Source
if (-not $exif) {
  Meld "ExifTool installeren via winget. Er kan een Windows-venster om toestemming vragen: klik Ja." "Yellow"
  winget install -e --id OliverBetz.ExifTool --accept-source-agreements --accept-package-agreements 2>&1 | ForEach-Object { Meld "$_" }
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
  $exif = (Get-Command exiftool -ErrorAction SilentlyContinue).Source
  if (-not $exif) {
    foreach ($k in @("$env:ProgramFiles\ExifTool\exiftool.exe", "${env:ProgramFiles(x86)}\ExifTool\exiftool.exe", "$env:LOCALAPPDATA\Programs\ExifTool\exiftool.exe")) {
      if (Test-Path $k) { $exif = $k }
    }
  }
}
if ($exif) {
  Meld "ExifTool: $exif"
  & $exif -ver 2>&1 | ForEach-Object { Meld "versie $_" }
  $env:Path = (Split-Path -Parent $exif) + ";" + $env:Path
} else { Meld "ExifTool niet gevonden na installatie." "Red" }

Stap "4. adb"
$adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
if ($adb) { Meld "adb: $adb"; & adb devices -l 2>&1 | ForEach-Object { Meld "$_" } } else { Meld "adb niet gevonden" "Red" }

Stap "5. Instellingen (config.json, nog niet in gebruik: eerst de demo)"
$cfg = Join-Path $App "config.json"
if (-not (Test-Path $cfg)) {
  $c = Get-Content (Join-Path $App "config.voorbeeld.json") -Raw | ConvertFrom-Json
  if ($exif) { $c.exiftool = $exif }
  if ($adb) { $c.adb = $adb }
  [IO.File]::WriteAllText($cfg, ($c | ConvertTo-Json), $Utf8)
  Meld "config.json gemaakt"
} else { Meld "config.json bestond al, niet aangeraakt" }

Stap "6. Zelftest: alle automatische tests, nu op Windows"
Push-Location $App
& $vpy -m pytest -q -p no:cacheprovider tests 2>&1 | ForEach-Object { Meld "$_" }
Pop-Location

Stap "7. Startbestanden"
$exifmap = if ($exif) { Split-Path -Parent $exif } else { "" }
$demo = "@echo off`r`ncd /d `"%~dp0`"`r`nset PATH=$exifmap;%PATH%`r`n`".venv\Scripts\python.exe`" app.py --demo`r`npause`r`n"
[IO.File]::WriteAllText((Join-Path $App "start-demo.bat"), $demo, (New-Object System.Text.ASCIIEncoding))
$sc = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath("Desktop") + "\Fotobeheer demo.lnk")
$sc.TargetPath = Join-Path $App "start-demo.bat"; $sc.WorkingDirectory = $App; $sc.Save()
Meld "Snelkoppeling 'Fotobeheer demo' op je bureaublad gezet"

Meld "`r`nKlaar. Laat Claude weten dat het script klaar is." "Green"
Read-Host "Enter om te sluiten"
