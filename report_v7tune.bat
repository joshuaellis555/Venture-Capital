@echo off
rem Report for run_exp_v7tune.bat (or another tune folder given as the first argument), from the games played so far (the run can still be going): writes
rem results\v7tune_4p\tune.txt and tunecards.csv.
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "OUT=results\v7tune_4p"
if not "%~1"=="" set "OUT=%~1"
if not exist %OUT%\games.jsonl (
  echo %OUT%\games.jsonl isn't there yet.
  pause
  exit /b 1
)
python -m auction_engine.tunereport %OUT% > %OUT%\tune.txt 2>&1
type %OUT%\tune.txt
pause
