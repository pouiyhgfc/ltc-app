@echo off
rem Eenmalig: zoeken op wat er op je foto's staat (23 dec). Eigen omgeving in data\beeld; je foto's blijven zoals ze zijn.
cd /d "%~dp0"
set B=data\beeld
if not exist "%B%\venv\Scripts\python.exe" .venv\Scripts\python.exe -m venv "%B%\venv" || goto fout
echo Hulpprogramma's ophalen...
"%B%\venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check onnxruntime==1.32.0 tokenizers==0.23.3 rapidocr==3.10.1 onnx numpy pillow pillow-heif || goto fout
"%B%\venv\Scripts\python.exe" kern\beeld_werker.py --installeer "%B%" || goto fout
pause
exit /b 0
:fout
echo.
echo Er ging iets mis. Maak een foto van dit venster voor Claude.
pause
exit /b 1
