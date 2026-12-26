@echo off
rem Leave-out sweep, results so far (Dec 17): runs dropreport on results\dropout_v6_4p while the sweep is still
rem playing (safe to run at any time; it only reads games.jsonl). Writes report_partial.txt and shows it.
rem
rem   report_dropout.bat                      results\dropout_v6_4p
rem   report_dropout.bat results\other_run    another leave-out run

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "OUT=%~1"
if "%OUT%"=="" set "OUT=results\dropout_v6_4p"
if not exist %OUT%\games.jsonl (
  echo No games yet in %OUT%.
  pause
  exit /b 1
)
python -m auction_engine.dropreport %OUT% > %OUT%\report_partial.txt 2>&1
type %OUT%\report_partial.txt
echo.
echo Saved to %OUT%\report_partial.txt
pause
