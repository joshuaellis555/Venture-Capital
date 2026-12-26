@echo off
rem Venture Capital v7: after you've uploaded the v7 module's images with TTS's Cloud Manager and saved,
rem this takes that save as the v7 layout template and records its cloud links, so later builds
rem (build_tts_v7.bat) keep your table layout and reuse the uploaded images. Adopt a save made before Set up.
rem   adopt_tts_v7.bat                                  the "Venture Capital v7" save in your TTS Saves folder
rem   adopt_tts_v7.bat "C:\path\to\some save.json"     another save

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
set "PYTHONIOENCODING=utf-8"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
python -m auction_engine.tts_v7.build --adopt %*
if errorlevel 1 (echo Adopt failed: see the lines above.)
pause
