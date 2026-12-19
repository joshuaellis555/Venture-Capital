@echo off
rem Reads run_exp_v7blocks.bat's results so far (also while it is still running) into close_partial.txt.
rem   report_v7blocks.bat          results\v7blocks_4p_1000
rem   report_v7blocks.bat 600      results\v7blocks_4p_600
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "G=%~1"
if "%G%"=="" set "G=1000"
set "OUT=results\v7blocks_4p_%G%"
set "RUNS="
if exist results\leap_4p_1000\leap_s5b\games.jsonl set "RUNS=results\leap_4p_1000\leap_s5b"
if exist %OUT%\s4\games.jsonl set "RUNS=%RUNS% %OUT%\s4"
if exist %OUT%\s3\games.jsonl set "RUNS=%RUNS% %OUT%\s3"
if exist %OUT%\b4\games.jsonl set "RUNS=%RUNS% %OUT%\b4"
if exist %OUT%\b3\games.jsonl set "RUNS=%RUNS% %OUT%\b3"
if exist %OUT%\sets\games.jsonl set "RUNS=%RUNS% %OUT%\sets"
python -m auction_engine.closereport %RUNS% > %OUT%\close_partial.txt 2>&1
type %OUT%\close_partial.txt
pause
