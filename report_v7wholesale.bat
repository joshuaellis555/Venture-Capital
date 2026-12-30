@echo off
rem Reports for run_exp_v7wholesale.bat (works on a partial run too).
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "OUT=results\v7wholesale_4p"
if not exist %OUT%\games.jsonl (
  echo %OUT%\games.jsonl isn't there yet.
  pause
  exit /b 1
)
python -m auction_engine.annealreport %OUT% > %OUT%\anneal.txt 2>&1
python -m auction_engine.closereport %OUT% > %OUT%\close.txt 2>&1
python -m auction_engine.recallreport %OUT% > %OUT%\recall.txt 2>&1
python -m auction_engine.spacereport %OUT% > %OUT%\spaces.txt 2>&1
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.goalreport %OUT% > %OUT%\goals.txt 2>&1
type %OUT%\close.txt
echo Full report: %OUT%\anneal.txt
if not "%~1"=="nopause" pause
