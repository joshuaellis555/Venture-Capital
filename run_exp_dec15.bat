@echo off
rem Dec 15 experiments: three changes, each tested on its own against v6 final, with a sweep of versions.
rem Every run plays the same seeds as the base, so expreport pairs them game for game.
rem
rem   base            v6 final
rem   Civic Fund: 1 White now gives more points (v6 final: 1 White -> 2 points)
rem     civic_w3 .. civic_w6     $10 -> 2, 6 Red -> 2, 3 Green -> 2, 1 White -> 3 / 4 / 5 / 6 points
rem   Events: Surplus sale and Processing deal (2 copies each) come out of the event deck
rem     ev_quiet      all 4 become Quiet rounds
rem     ev_goods      Surplus sale becomes Harvest (1 Red), Processing deal becomes Good season (1 Green): 4 of each
rem     ev_mix        half and half: 3 Harvest, 3 Good season, 2 more Quiet rounds
rem   Business Registry replaces the Antitrust Court. Its Action: reveal the top card of a deck of your choice
rem   into the market, paying by its tier
rem     reg_none      no Antitrust Court and nothing in its place (the control)
rem     reg_135       tier 1 $1, tier 2 $3, tier 3 $5
rem     reg_246       tier 1 $2, tier 2 $4, tier 3 $6
rem     reg_135_claim reg_135, and you may place a token on the new card (no Action, no track)
rem     reg_246_claim reg_246, and you may place a token on the new card (no Action, no track)
rem
rem Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_exp_dec15.bat                     4 players, 300 games per run, all three groups (civic, registry, events)
rem   run_exp_dec15.bat 4 300 registry      only the base and the Business Registry runs
rem   run_exp_dec15.bat all 200             2, 3 and 4 players, 200 games per run each
rem
rem Groups: all, civic, events, registry ("all" runs them in that order: civic, registry, events). Results go to results\dec15_<players>p_<games>\<run>\. Each group's
rem comparison is printed and saved to results\dec15_<players>p_<games>\report_<group>.txt.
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
set "GROUP=%~3"
if "%GROUP%"=="" set "GROUP=all"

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
set "OUT=results\dec15_%N%p_%G%"
echo %date% %time%  %N% players, %G% games per run, into %OUT%
call :one %N% base ""
if errorlevel 1 exit /b 1
if /i "%GROUP%"=="all" goto do_civic
if /i "%GROUP%"=="civic" goto do_civic
goto skip_civic
:do_civic
call :one %N% civic_w3 "Civic Fund=E"
if errorlevel 1 exit /b 1
call :one %N% civic_w4 "Civic Fund=F"
if errorlevel 1 exit /b 1
call :one %N% civic_w5 "Civic Fund=G"
if errorlevel 1 exit /b 1
call :one %N% civic_w6 "Civic Fund=H"
if errorlevel 1 exit /b 1
call :report civic civic_w3 civic_w4 civic_w5 civic_w6
if errorlevel 1 exit /b 1
:skip_civic
if /i "%GROUP%"=="all" goto do_registry
if /i "%GROUP%"=="registry" goto do_registry
goto skip_registry
:do_registry
call :one %N% reg_none "Antitrust Court=A"
if errorlevel 1 exit /b 1
call :one %N% reg_135 "Antitrust Court=A, Business Registry=B"
if errorlevel 1 exit /b 1
call :one %N% reg_246 "Antitrust Court=A, Business Registry=C"
if errorlevel 1 exit /b 1
call :one %N% reg_135_claim "Antitrust Court=A, Business Registry=D"
if errorlevel 1 exit /b 1
call :one %N% reg_246_claim "Antitrust Court=A, Business Registry=E"
if errorlevel 1 exit /b 1
call :report registry reg_none reg_135 reg_246 reg_135_claim reg_246_claim
if errorlevel 1 exit /b 1
:skip_registry
if /i "%GROUP%"=="all" goto do_events
if /i "%GROUP%"=="events" goto do_events
goto skip_events
:do_events
call :one %N% ev_quiet "Surplus sale=B, Processing deal=B"
if errorlevel 1 exit /b 1
call :one %N% ev_goods "Surplus sale=B, Processing deal=B, Harvest=C, Good season=C"
if errorlevel 1 exit /b 1
call :one %N% ev_mix "Surplus sale=B, Processing deal=B, Harvest=B, Good season=B"
if errorlevel 1 exit /b 1
call :report events ev_quiet ev_goods ev_mix
if errorlevel 1 exit /b 1
:skip_events
exit /b 0

:one
rem %1 players, %2 run name, %3 card tunings in quotes ("" = v6 final)
echo %date% %time%  starting %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 3000 --reuse own --flags ferg --workers %W% --set num_players=%1 --set "card_tunings=%~3" --games %G% --out %OUT%\%2
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%2 > %OUT%\%2\seats.txt 2>&1
exit /b 0

:report
rem %1 group name, then up to 5 run names
python -m auction_engine.expreport %OUT%\base %OUT%\%2 %OUT%\%3 %OUT%\%4 %OUT%\%5 %OUT%\%6 > %OUT%\report_%1.txt 2>&1
if errorlevel 1 (
  type %OUT%\report_%1.txt
  exit /b 1
)
type %OUT%\report_%1.txt
exit /b 0
