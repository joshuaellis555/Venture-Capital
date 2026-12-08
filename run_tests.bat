@echo off
rem Venture Capital v6 final: run the test suite (about 5 to 10 minutes).
rem Needs:  pip install pytest pillow lupa   (lupa runs the Tabletop Simulator setup script's Lua in the tests)
rem The tests that compare the Rust engine with the Python engine run only after build_rust.bat; until then they
rem are skipped (shown as "s").

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
python -c "import pytest, PIL, lupa" 2>nul
if errorlevel 1 (
  echo pytest, Pillow or lupa is missing. Run:  pip install pytest pillow lupa
  pause
  exit /b 1
)
python -m pytest -q -p no:cacheprovider tests
if errorlevel 1 (
  echo.
  echo SOME TESTS FAILED: see the lines above.
) else (
  echo.
  echo ALL TESTS PASSED
)
pause
