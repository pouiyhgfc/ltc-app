@echo off
rem Proef 2 (23 dec): alleen het betere tekstmodel ophalen (565 MB). Claude doet daarna de vergelijking.
cd /d "%~dp0"
set PROEF=data\proef-beeld
if not exist "%PROEF%\venv\Scripts\python.exe" (
  echo Eigen omgeving voor de proef maken, je app blijft zoals hij is...
  .venv\Scripts\python.exe -m venv "%PROEF%\venv" || goto fout
)
echo Hulpprogramma's ophalen...
"%PROEF%\venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check onnxruntime==1.32.0 tokenizers==0.23.3 rapidocr==3.10.1 numpy pillow pillow-heif || goto fout
"%PROEF%\venv\Scripts\python.exe" tools\proef_beeld.py --haal onnx/text_model_fp16.onnx || goto fout
pause
exit /b 0
:fout
echo.
echo Er ging iets mis. Maak een foto of kopie van dit venster voor Claude.
pause
exit /b 1
