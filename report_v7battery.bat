@echo off
rem Reports for run_exp_v7battery.bat from the games played so far (runs can still be going):
rem   report_v7battery.bat          the 2000-game battery
rem   report_v7battery.bat 1000     the 1000-game one
rem Writes close.txt, balance.txt, report.txt, cardcompare.txt, spaces.txt, mix.txt and seats.txt in
rem results\v7battery_4p_<games>\.
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "G=%~1"
if "%G%"=="" set "G=2000"
set "OUT=results\v7battery_4p_%G%"
if not exist %OUT%\v7final\games.jsonl (
  echo %OUT%\v7final\games.jsonl isn't there yet.
  pause
  exit /b 1
)
set "RUNS=%OUT%\v7final"
if exist %OUT%\sweep\games.jsonl set "RUNS=%RUNS% %OUT%\sweep"
if exist %OUT%\alts\games.jsonl set "RUNS=%RUNS% %OUT%\alts"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
python -m auction_engine.balancereport %RUNS% > %OUT%\balance.txt 2>&1
python -m auction_engine.expreport %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.cardcompare %RUNS% > %OUT%\cardcompare.txt 2>&1
python -m auction_engine.spacereport %RUNS% > %OUT%\spaces.txt 2>&1
python -m auction_engine.mixreport %RUNS% > %OUT%\mix.txt 2>&1
python -m auction_engine.seatreport %RUNS% > %OUT%\seats.txt 2>&1
type %OUT%\close.txt
type %OUT%\balance.txt
if not "%~2"=="nopause" pause
