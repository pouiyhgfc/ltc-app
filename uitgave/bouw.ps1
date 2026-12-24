# Bouwt LTC-Setup.exe (draait op GitHub, zie .github/workflows/uitgave.yml). Gebruik: bouw.ps1 -Versie 1.0.0
param([Parameter(Mandatory)][string]$Versie)
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
$wortel = Split-Path -Parent $PSScriptRoot
$b = Join-Path $wortel "bouw"; $app = Join-Path $b "app"; $tmp = Join-Path $b "tmp"
Remove-Item $b -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $app, $tmp | Out-Null
function Faal($t) { throw $t }

# 1. Eigen Python (de kleine, officiële versie van python.org) met de pakketten erin
$py = "3.11.9"
Invoke-WebRequest "https://www.python.org/ftp/python/$py/python-$py-embed-amd64.zip" -OutFile "$tmp\python.zip"
Expand-Archive "$tmp\python.zip" "$app\python"
Set-Content "$app\python\python311._pth" "python311.zip`r`n.`r`nLib\site-packages`r`nimport site" -Encoding ascii
python -m pip install -q --disable-pip-version-check --target "$app\python\Lib\site-packages" -r "$PSScriptRoot\vereisten.txt"
if ($LASTEXITCODE) { Faal "pakketten installeren mislukt" }

# 2. ExifTool (exiftool.org), met controlesom
$v = (Invoke-WebRequest "https://exiftool.org/ver.txt").Content.Trim()
$zip = "exiftool-${v}_64.zip"
Invoke-WebRequest "https://sourceforge.net/projects/exiftool/files/$zip/download" -OutFile "$tmp\$zip" -UserAgent "Wget/1.21"
$sommen = (Invoke-WebRequest "https://exiftool.org/checksums.txt").Content
$som = (Get-FileHash "$tmp\$zip" -Algorithm SHA256).Hash.ToLower()
if ($sommen -notmatch $som) { Faal "ExifTool: controlesom klopt niet ($som)" }
Expand-Archive "$tmp\$zip" "$tmp\exif"
$e = (Get-ChildItem "$tmp\exif" -Directory | Select-Object -First 1).FullName
New-Item -ItemType Directory -Force "$app\hulp\exiftool" | Out-Null
Copy-Item "$e\exiftool(-k).exe" "$app\hulp\exiftool\exiftool.exe"
Copy-Item "$e\exiftool_files" "$app\hulp\exiftool\exiftool_files" -Recurse

# 3. De app zelf
foreach ($x in "app.py", "start.pyw", "kijken.pyw", "instellen.py", "kern", "acties", "static") { Copy-Item (Join-Path $wortel $x) $app -Recurse }
Copy-Item "$PSScriptRoot\LICENTIES.txt" $app
Get-ChildItem $app -Recurse -Directory -Filter "__pycache__" | Where-Object { $_.FullName -notlike "*\site-packages\*" } | Remove-Item -Recurse -Force
Set-Content "$app\VERSIE" $Versie -NoNewline -Encoding ascii

# 4. Rooktest met precies deze Python en hulpprogramma's
& "$app\python\python.exe" "$PSScriptRoot\rooktest.py" $app
if ($LASTEXITCODE) { Faal "rooktest mislukt" }

# 5. Installer
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { choco install innosetup -y --no-progress | Out-Null; $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $iscc /Qp "/DVersie=$Versie" "$PSScriptRoot\ltc.iss"
if ($LASTEXITCODE) { Faal "installer bouwen mislukt" }
Get-Item "$b\LTC-Setup.exe" | Select-Object Name, Length
