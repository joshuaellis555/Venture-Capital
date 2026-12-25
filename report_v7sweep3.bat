@echo off
rem Reports for run_exp_v7sweep3.bat, from the games played so far (the run can still be going).
rem   report_v7sweep3.bat         results\v7anneal3_4p_10000
rem   report_v7sweep3.bat 6000    results\v7anneal3_4p_6000
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "G=%~1"
if "%G%"=="" set "G=10000"
set "OUT=results\v7anneal3_4p_%G%"
if not exist %OUT%\games.jsonl (
  echo %OUT%\games.jsonl isn't there yet.
  pause
  exit /b 1
)
python -m auction_engine.annealreport %OUT% > %OUT%\anneal.txt 2>&1
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.sweepreport %OUT% > %OUT%\sweepreport.txt 2>&1
python -m auction_engine.randstartreport %OUT% > %OUT%\randstart.txt 2>&1
python -m auction_engine.closereport %OUT% > %OUT%\close.txt 2>&1
type %OUT%\anneal.txt
type %OUT%\randstart.txt
pause
