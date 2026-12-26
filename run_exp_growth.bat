@echo off
rem Dec 15 experiment: Steady growth. Place no longer moves you up (place_track=0). Surplus sale, Processing deal
rem and the Quiet rounds all become Steady growth events (each player gets up 1): 12 of them, with 2 Harvest,
rem 2 Good season, 2 Dividend and 4 Market dip. Everyone starts higher on the track to make up the difference:
rem
rem   growth_s2   start on track 2 (as v6 final)
rem   growth_s5   start on track 5
rem   growth_s7   start on track 7
rem
rem It shares the up-1 battery's folder and seeds, so it reuses that base (or the Dec 15 battery's base) and the
rem report also lists no_up1, turn_up1, event_up1 and event_all when they are there. Needs the Rust engine,
rem version 16: run build_rust.bat first.
rem
rem   run_exp_growth.bat              4 players, 300 games per run
rem   run_exp_growth.bat all 200      2, 3 and 4 players, 200 games per run each
rem
rem Results go to results\up1_<players>p_<games>\growth_s*\, the report to results\up1_<players>p_<games>\report_growth.txt.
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
rem Reuse a base this battery already has elsewhere (same seeds and settings) instead of playing it again.
if not exist %OUT%\base\games.jsonl if exist results\dec15_%N%p_%G%\base\games.jsonl xcopy /e /i /q results\dec15_%N%p_%G%\base %OUT%\base >nul
call :one %N% base
if errorlevel 1 exit /b 1
call :one %N% growth_s2 --set "place_track=0" --set "start_track=2" --set "card_tunings=Surplus sale=B, Processing deal=B, Steady growth=B"
if errorlevel 1 exit /b 1
call :one %N% growth_s5 --set "place_track=0" --set "start_track=5" --set "card_tunings=Surplus sale=B, Processing deal=B, Steady growth=B"
if errorlevel 1 exit /b 1
call :one %N% growth_s7 --set "place_track=0" --set "start_track=7" --set "card_tunings=Surplus sale=B, Processing deal=B, Steady growth=B"
if errorlevel 1 exit /b 1
python -m auction_engine.expreport %OUT%\base %OUT%\growth_s2 %OUT%\growth_s5 %OUT%\growth_s7 %OUT%\no_up1 %OUT%\turn_up1 %OUT%\event_up1 %OUT%\event_all > %OUT%\report_growth.txt 2>&1
if errorlevel 1 (
  type %OUT%\report_growth.txt
  exit /b 1
)
type %OUT%\report_growth.txt
exit /b 0

:one
echo %date% %time%  starting %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 3000 --reuse own --flags ferg --workers %W% --set num_players=%1 %3 %4 %5 %6 %7 %8 --games %G% --out %OUT%\%2
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%2 > %OUT%\%2\seats.txt 2>&1
exit /b 0
