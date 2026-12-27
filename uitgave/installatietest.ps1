# Installeert LTC-Setup.exe stil, opent beide apps echt, maakt een schermafdruk en test bijwerken en verwijderen.
param([string]$Versie)
$ErrorActionPreference = "Stop"
$b = Join-Path (Split-Path -Parent $PSScriptRoot) "bouw"; $t = Join-Path $b "test"
New-Item -ItemType Directory -Force $t | Out-Null
$fotos = Join-Path $env:TEMP "Mijn foto's"; New-Item -ItemType Directory -Force "$fotos\2025", "$fotos\Vakantie" | Out-Null
$app = "$env:LOCALAPPDATA\Programs\LTC-app"; $geg = "$env:LOCALAPPDATA\LTC-gegevens"
function Zet($args_) {
  $p = Start-Process "$b\LTC-Setup.exe" -ArgumentList ($args_ + @("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=$t\installatie.log")) -PassThru
  $null = $p.Handle                                      # nodig om straks ExitCode te kunnen lezen
  # niet Start-Process -Wait: die wacht ook op de app die de installer daarna opent
  if (-not $p.WaitForExit(240000)) { $p.Kill(); throw "installer hangt" }
  if ($p.ExitCode) { throw "installer stopte met $($p.ExitCode)" }
}
function Open($poort) { for ($i = 0; $i -lt 60; $i++) { try { return Invoke-RestMethod "http://127.0.0.1:$poort/api/versie" -TimeoutSec 3 } catch { Start-Sleep 1 } }; throw "poort $poort antwoordt niet" }
function Stap($x) { Write-Host "$(Get-Date -Format HH:mm:ss) $x" }
function Afdruk($naam) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $s = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $m = New-Object System.Drawing.Bitmap $s.Width, $s.Height
  [System.Drawing.Graphics]::FromImage($m).CopyFromScreen(0, 0, 0, 0, $m.Size); $m.Save("$t\$naam.png")
}
try {
  Zet @("/FOTOS=`"$fotos`"", "/TASKS=bureaublad,telefoon")
  & "$app\python\python.exe" -c "from PIL import Image; import sys; [Image.new('RGB',(900,600),(40*i,120,200-30*i)).save(sys.argv[1]+f'/2025/IMG_2025071{i}_120000.jpg') for i in range(5)]" "$fotos"
  Stap "geinstalleerd"
  $c = Get-Content "$geg\config.json" -Raw -Encoding utf8 | ConvertFrom-Json
  if ($c.bibliotheek -ne $fotos) { throw "fotomap niet goed: $($c.bibliotheek)" }
  if (-not (Test-Path "$geg\platform-tools\adb.exe")) { throw "adb is niet opgehaald" }
  foreach ($n in "LTC Foto's", "LTC-app") { if (-not (Test-Path "$([Environment]::GetFolderPath('Desktop'))\$n.lnk")) { throw "snelkoppeling $n ontbreekt" } }
  Start-Process "$([Environment]::GetFolderPath('Desktop'))\LTC Foto's.lnk"
  $v = Open 8766; if ($v.versie -ne $Versie) { throw "versie $($v.versie)" }
  Start-Sleep 12; Afdruk "ltc-fotos"
  if (-not (Get-Process pythonw | Where-Object { $_.MainWindowTitle -eq "LTC Foto's" })) { throw "venster LTC Foto's niet open" }
  $mini = (Get-ChildItem "$geg\data" -Recurse -File -Filter *.jpg).Count; Stap "LTC Foto's open, $mini miniaturen door het venster opgevraagd"
  if ($mini -lt 1) { throw "venster is open maar toont geen foto's" }
  Start-Process "$([Environment]::GetFolderPath('Desktop'))\LTC-app.lnk"
  Open 8765 | Out-Null; Start-Sleep 10; Afdruk "ltc-app"
  if (-not (Get-Process pythonw | Where-Object { $_.MainWindowTitle -eq "LTC-app" })) { throw "venster LTC-app niet open" }
  foreach ($x in @("ltc-fotos.log", "LTC.Fotos.2"), @("ltc-app.log", "LTC.App.2")) {
    if (-not (Select-String -Path "$geg\$($x[0])" -SimpleMatch "Taakbalk: $($x[1])" -Quiet)) { throw "taakbalk-identiteit $($x[1]) staat niet op het venster" }
  }
  Stap "LTC-app open"
  # Bijwerken terwijl beide openstaan: installer sluit ze, instellingen blijven, LTC Foto's opent weer
  $oud = (Get-FileHash "$geg\config.json").Hash; $pids = (Get-Process pythonw).Id
  Zet @("/START=fotos")
  Open 8766 | Out-Null
  if (Get-Process pythonw | Where-Object { $pids -contains $_.Id }) { throw "oude app bleef draaien" }
  if ((Get-FileHash "$geg\config.json").Hash -ne $oud) { throw "instellingen veranderd door bijwerken" }
  Stap "bijgewerkt, LTC Foto's vanzelf weer open"
  Start-Sleep 6; Afdruk "na-bijwerken"
  Get-Process pythonw | Stop-Process -Force; Start-Sleep 2
  Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait; Start-Sleep 3
  if (Test-Path "$app\app.py") { throw "app niet verwijderd" }
  if ((Get-ChildItem $fotos -Recurse -File).Count -ne 5 -or -not (Test-Path "$geg\config.json")) { throw "foto's of instellingen geraakt" }
  "installatietest goed" | Tee-Object "$t\uitslag.txt"
} catch {
  try { Afdruk "bij-fout" } catch {}
  "$_" | Tee-Object "$t\uitslag.txt"; Get-Process pythonw, LTC-Setup* -ErrorAction SilentlyContinue | Format-Table Id, StartTime, MainWindowTitle | Out-String | Write-Host
  Get-Content "$t\installatie.log" -Tail 25 -ErrorAction SilentlyContinue | Write-Host; Get-Content "$geg\*.log" -Tail 15 -ErrorAction SilentlyContinue | Write-Host
  Copy-Item "$geg\*.log" $t -ErrorAction SilentlyContinue; Copy-Item "$app\*.log" $t -ErrorAction SilentlyContinue; throw
}
