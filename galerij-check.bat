@echo off
cd /d "%~dp0"
set "ADB=C:\Users\Idrie\AppData\Local\Microsoft\WinGet\Packages\Google.PlatformTools_Microsoft.Winget.Source_8wekyb3d8bbwe\platform-tools\adb.exe"
if not exist meting mkdir meting
echo Galerij-check (alleen lezen): alles wat je Galerij toont, naar meting\galerij_*.txt
"%ADB%" devices -l > meting\galerij_toestel.txt 2>&1
"%ADB%" shell "content query --uri content://media/external/images/media --projection _data:_size:datetaken:date_modified" > meting\galerij_fotos.txt 2>&1
"%ADB%" shell "content query --uri content://media/external/video/media --projection _data:_size:datetaken:date_modified" > meting\galerij_videos.txt 2>&1
for %%A in (meting\galerij_fotos.txt meting\galerij_videos.txt) do echo %%A: %%~zA bytes
echo Klaar. Laat Claude weten dat dit venster klaar is.
pause
