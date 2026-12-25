@echo off
rem Dec 15 experiment: the "up 1" on Place is easy to forget at the table. Two fixes are tested against v6 final:
rem
rem   base       v6 final: Place moves you up 1 on the track
rem   no_up1     Place no longer moves you up (place_track=0)
rem   turn_up1   Place no longer moves you up; instead every player moves up 1 at the start of each of their turns
rem              (place_track=0, turn_start_track=1)
rem   event_up1  Place no longer moves you up; the 8 Quiet rounds become Market rally events: each player gets up 1
rem              (place_track=0, Market rally=B in card_options_v6c13_dec15.json)
rem   event_all  Place no longer moves you up; every event card also gives each player up 1, so the Quiet
rem              rounds are up 1 and Market dip is down 1 (place_track=0, event_track=1)
rem
rem All five play the same seeds, so compare.py pairs them game for game. Needs the Rust engine: run
rem build_rust.bat first (this experiment needs engine version 16).
rem
rem   run_exp_up1.bat                 4 players, 300 games per rule set
rem   run_exp_up1.bat 2 500           2 players, 500 games per rule set
rem   run_exp_up1.bat all 200         2, 3 and 4 players, 200 games per rule set each
rem
rem Results go to results\up1_<players>p_<games>\<rule set>\ (games.jsonl, summary.json, cards.csv, seats.txt).
rem The comparison is printed at the end and saved to results\up1_<players>p_<games>\report.txt.
rem A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v6c13_dec15.json"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "P=%~1"
if "%P%"=="" set "P=4"
set "G=%~2"
if "%G%"=="" set "G=300"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
rem Search processes to run at once: set VC_WORKERS to change it (setx VC_WORKERS 8), otherwise 11.
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"

if /i "%P%"=="all" (
  for %%N in (4 3 2) do (
    call :battery %%N
    if errorlevel 1 goto failed
  )
) else (
  call :battery %P%
  if errorlevel 1 goto failed
)
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1

:battery
set "N=%~1"
set "OUT=results\up1_%N%p_%G%"
echo %date% %time%  %N% players, %G% games per rule set, into %OUT%
call :one %N% base
if errorlevel 1 exit /b 1
call :one %N% no_up1 --set "place_track=0"
if errorlevel 1 exit /b 1
call :one %N% turn_up1 --set "place_track=0" --set "turn_start_track=1"
if errorlevel 1 exit /b 1
call :one %N% event_up1 --set "place_track=0" --set "card_tunings=Market rally=B"
if errorlevel 1 exit /b 1
call :one %N% event_all --set "place_track=0" --set "event_track=1"
if errorlevel 1 exit /b 1
python -m auction_engine.expreport %OUT%\base %OUT%\no_up1 %OUT%\turn_up1 %OUT%\event_up1 %OUT%\event_all > %OUT%\report.txt 2>&1
if errorlevel 1 (
  type %OUT%\report.txt
  exit /b 1
)
type %OUT%\report.txt
exit /b 0

:one
echo %date% %time%  starting %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 3000 --reuse own --flags ferg --workers %W% --set num_players=%1 %3 %4 %5 %6 --games %G% --out %OUT%\%2
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%2 > %OUT%\%2\seats.txt 2>&1
exit /b 0
