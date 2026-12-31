@echo off
rem Reports for the caps battery (run_exp_v7caps.bat): capped, civicK, spaces, capped_f85 and capped_f75 against base, paired on the same seeds.
rem Usage: report_v7caps.bat [games per run, default 1000]
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "G=%~1"
if "%G%"=="" set "G=1000"
set "OUT=results\v7caps_4p_%G%"
set "BASE=%OUT%\base"
if not exist %BASE%\games.jsonl (
  echo %BASE%\games.jsonl isn't there yet.
  pause
  exit /b 1
)
set "RUNS="
if exist %OUT%\capped\games.jsonl set "RUNS=%RUNS% %OUT%\capped"
if exist %OUT%\civicK\games.jsonl set "RUNS=%RUNS% %OUT%\civicK"
if exist %OUT%\spaces\games.jsonl set "RUNS=%RUNS% %OUT%\spaces"
if exist %OUT%\capped_f85\games.jsonl set "RUNS=%RUNS% %OUT%\capped_f85"
if exist %OUT%\capped_f75\games.jsonl set "RUNS=%RUNS% %OUT%\capped_f75"
python -m auction_engine.expreport %BASE% %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.closereport %BASE% %RUNS% > %OUT%\close.txt 2>&1
python -m auction_engine.balancereport %BASE% %RUNS% > %OUT%\balance.txt 2>&1
python -m auction_engine.cardcompare %BASE% %RUNS% > %OUT%\cardcompare.txt 2>&1
python -m auction_engine.recallreport %BASE% %RUNS% > %OUT%\recall.txt 2>&1
python -m auction_engine.seatreport %BASE% %RUNS% > %OUT%\seats.txt 2>&1
python -m auction_engine.goalreport %BASE% %RUNS% > %OUT%\goals.txt 2>&1
python -m auction_engine.spacereport %BASE% %RUNS% > %OUT%\spaces.txt 2>&1
type %OUT%\close.txt
type %OUT%\goals.txt
if not "%~2"=="nopause" pause
