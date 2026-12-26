@echo off
rem Verification of the new v6 final (Dec 16, leap_s5b): 1000 games with the engine's own defaults (preset v6,
rem card_options_v6c14.json), no --set at all, so it checks the defaults as well as the balance.
rem
rem 4 players play seeds 1000-1999: seeds 0-999 are exactly the games already in results\leap_4p_1000\leap_s5b
rem (checked: the new defaults replay them game for game), so these are 1000 new games. 2 and 3 players have no
rem leap runs yet and play seeds 0-999.
rem
rem Bots: mcts:6000:2:own:ferg. Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_verify_v6.bat              4 players, 1000 games
rem   run_verify_v6.bat 4 600        4 players, 600 games
rem   run_verify_v6.bat all          4, 3 and 2 players, 1000 games each
rem
rem Results go to results\v6final_<players>p_<games>\: seats.txt, cardreport.txt, and for 4 players report.txt and
rem cardcompare.txt next to results\leap_4p_1000\leap_s5b when that folder is there. A stopped run picks up where
rem it left off when started again with the same arguments. It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "P=%~1"
if "%P%"=="" set "P=4"
set "G=%~2"
if "%G%"=="" set "G=1000"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"

if /i "%P%"=="all" (
  for %%N in (4 3 2) do (
    call :one %%N
    if errorlevel 1 goto failed
  )
) else (
  call :one %P%
  if errorlevel 1 goto failed
)
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1

:one
set "N=%~1"
set "FIRST=0"
if "%N%"=="4" set "FIRST=1000"
set "OUT=results\v6final_%N%p_%G%"
echo %date% %time%  %N% players, %G% games from seed %FIRST%, into %OUT%
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=%N% --games %G% --first-seed %FIRST% --out %OUT%
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.cardreport %OUT% > %OUT%\cardreport.txt 2>&1
type %OUT%\seats.txt
if not "%N%"=="4" exit /b 0
set "REF=results\leap_4p_1000"
set "CMP=%OUT%"
if exist %REF%\leap_s5b\games.jsonl set "CMP=%REF%\leap_s5b %CMP%"
if exist %REF%\base\games.jsonl set "CMP=%REF%\base %CMP%"
python -m auction_engine.expreport %CMP% > %OUT%\report.txt 2>&1
python -m auction_engine.cardcompare %CMP% > %OUT%\cardcompare.txt 2>&1
type %OUT%\report.txt
exit /b 0
