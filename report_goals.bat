@echo off
rem Josh's Dec 28 goals (goalreport): winners' strategy mix (target 53% ability-heavy), distance from the median,
rem win rate by peak track and by rounds at track 20+. Usage: report_goals.bat [DIR ...]
rem With no folders: sweep 5, the pick_stops5 Recall run and the Dec 26 battery's alts run, where they exist.
cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
set "DIRS=%*"
if not "%DIRS%"=="" goto run
if exist results\v7sweep5_4p\games.jsonl set "DIRS=%DIRS% results\v7sweep5_4p"
if exist results\v7recall_4p_1000\pick_stops5\games.jsonl set "DIRS=%DIRS% results\v7recall_4p_1000\pick_stops5"
if exist results\v7battery_4p_2000\alts\games.jsonl set "DIRS=%DIRS% results\v7battery_4p_2000\alts"
:run
if not exist results mkdir results
python -m auction_engine.goalreport %DIRS% > results\goals.txt 2>&1
type results\goals.txt
echo Written to results\goals.txt
pause
