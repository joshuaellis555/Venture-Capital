@echo off
rem Leap test (Dec 15): a new center for the economy, against v6 final, with the strong bots.
rem
rem   base     v6 final
rem   leap     Civic Fund: 1 White -> 5 points (the other rates stay: $10, 6 Red or 3 Green -> 2)
rem            Assayer's Yard: 1 Green $10 -> 1 White (was $8)
rem            Wholesaler: White sells for $20 each (was $15; Red $2 and Green $4 stay, 6 at most)
rem            Department Store: 1 White -> $20 (1x) (was $16)
rem   leap_s5  leap plus Steady growth s5: Place no longer moves you up, Surplus sale, Processing deal and the
rem            Quiet rounds become 12 Steady growth events (each player gets up 1), everyone starts on track 5
rem
rem Runs go in the order base, leap_s5, leap, so a stop in the morning still has the combined run.
rem
rem Bots: mcts:6000:2:own:ferg (the strong bots; the other batteries used 3000), so the base is played again here
rem and can't reuse an earlier one. All runs play the same seeds, so expreport pairs them game for game.
rem
rem Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_exp_leap.bat              4 players, 1000 games per run
rem   run_exp_leap.bat 4 600        4 players, 600 games per run
rem   run_exp_leap.bat all 600      2, 3 and 4 players, 600 games per run each
rem
rem Results go to results\leap_<players>p_<games>\<run>\, and the comparison is printed and saved to
rem results\leap_<players>p_<games>\report.txt. Card stats per run: cards.csv in each run folder; the per-card
rem comparison is saved to cardcompare.txt.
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
if "%G%"=="" set "G=1000"
set "ITERS=6000"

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
set "OUT=results\leap_%N%p_%G%"
echo %date% %time%  %N% players, %G% games per run, into %OUT%
call :one %N% base
if errorlevel 1 exit /b 1
call :one %N% leap_s5 --set "place_track=0" --set "start_track=5" --set "card_tunings=Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F, Surplus sale=B, Processing deal=B, Steady growth=B"
if errorlevel 1 exit /b 1
python -m auction_engine.expreport %OUT%\base %OUT%\leap_s5 > %OUT%\report.txt 2>&1
python -m auction_engine.cardcompare %OUT%\base %OUT%\leap_s5 > %OUT%\cardcompare.txt 2>&1
call :one %N% leap --set "card_tunings=Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F"
if errorlevel 1 exit /b 1
python -m auction_engine.expreport %OUT%\base %OUT%\leap_s5 %OUT%\leap > %OUT%\report.txt 2>&1
if errorlevel 1 (
  type %OUT%\report.txt
  exit /b 1
)
type %OUT%\report.txt
python -m auction_engine.cardcompare %OUT%\base %OUT%\leap_s5 %OUT%\leap > %OUT%\cardcompare.txt 2>&1
exit /b 0

:one
rem %1 players, %2 run name, then up to six more arguments for the runner (--set "k=v" pairs; none = v6 final)
echo %date% %time%  starting %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters %ITERS% --reuse own --flags ferg --workers %W% --set num_players=%1 %3 %4 %5 %6 %7 %8 --games %G% --out %OUT%\%2
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%2 > %OUT%\%2\seats.txt 2>&1
exit /b 0
