@echo off
rem Reports for run_exp_v7recall.bat (Dec 27), from the games so far: report_v7recall.bat [GAMES] (default 1000).
rem Base: results\v7battery_4p_2000\alts (the Dec 26 battery). The paired comparisons use the seeds both have.
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "G=%~1"
if "%G%"=="" set "G=1000"
set "OUT=results\v7recall_4p_%G%"
set "BASE=results\v7battery_4p_2000\alts"
if not exist %BASE%\games.jsonl (
  echo %BASE%\games.jsonl isn't there.
  pause
  exit /b 1
)
set "RUNS="
if exist %OUT%\stops5\games.jsonl set "RUNS=%RUNS% %OUT%\stops5"
if exist %OUT%\pick\games.jsonl set "RUNS=%RUNS% %OUT%\pick"
if exist %OUT%\pick_stops5\games.jsonl set "RUNS=%RUNS% %OUT%\pick_stops5"
if "%RUNS%"=="" (
  echo No games in %OUT% yet.
  pause
  exit /b 1
)
python -m auction_engine.expreport %BASE% %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.closereport %BASE% %RUNS% > %OUT%\close.txt 2>&1
python -m auction_engine.balancereport %BASE% %RUNS% > %OUT%\balance.txt 2>&1
python -m auction_engine.cardcompare %BASE% %RUNS% > %OUT%\cardcompare.txt 2>&1
python -m auction_engine.recallreport %BASE% %RUNS% > %OUT%\recall.txt 2>&1
python -m auction_engine.seatreport %BASE% %RUNS% > %OUT%\seats.txt 2>&1
type %OUT%\close.txt
type %OUT%\recall.txt
if not "%~2"=="nopause" pause
