@echo off
rem v7 test (Dec 17): six types (Agency and Mill spread over the other six) on the v6 final rules, with every type
rem set's franchise points scaled by franchise_points_mult. The card file is card_options_v7.json; only the types
rem change (see README.md for where each card went). Hand Mill and Errand Office become untyped starting cards
rem (their flat points are not scaled).
rem
rem   x1.0   v7 types, franchise points as printed
rem   x0.65  x0.8  x0.5  x0.35   franchise points scaled (fractional points are allowed while testing)
rem
rem In the v6 final, franchise points are about 56% of the score; x0.65 to x0.8 is near an even split if play
rem doesn't change, x0.5 and x0.35 lean on in-game points.
rem
rem Bots: mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1 (the same seeds as results\leap_4p_1000\leap_s5b, the
rem new v6 final, which the report uses as its reference when that folder is there).
rem
rem Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_exp_v7.bat                       600 games each of x1.0, x0.65, x0.8, x0.5, x0.35 (in that order)
rem   run_exp_v7.bat 1000                  1000 games each
rem   run_exp_v7.bat 600 "1.0 0.6 0.45"    other scales
rem
rem Results go to results\v7_4p_<games>\x<scale>\, and report.txt (side by side, paired with the reference),
rem mix.txt (franchise against in-game points, and which score mix wins) and cardcompare.txt in results\v7_4p_<games>\.
rem A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7.json"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=600"
set "MULTS=%~2"
if "%MULTS%"=="" set "MULTS=1.0 0.65 0.8 0.5 0.35"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7_4p_%G%"
set "REF=results\leap_4p_1000\leap_s5b"
set "RUNS="
if exist %REF%\games.jsonl set "RUNS=%REF%"

for %%M in (%MULTS%) do (
  call :one %%M
  if errorlevel 1 goto failed
)
python -m auction_engine.expreport %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.mixreport %RUNS% > %OUT%\mix.txt 2>&1
python -m auction_engine.cardcompare %RUNS% > %OUT%\cardcompare.txt 2>&1
type %OUT%\mix.txt
type %OUT%\report.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1

:one
echo %date% %time%  v7 x%1, %G% games, into %OUT%\x%1
python -m auction_engine.overnight --engine rust --preset v7types --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "franchise_points_mult=%1" --games %G% --out %OUT%\x%1
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\x%1 > %OUT%\x%1\seats.txt 2>&1
set "RUNS=%RUNS% %OUT%\x%1"
python -m auction_engine.mixreport %RUNS% > %OUT%\mix.txt 2>&1
exit /b 0
