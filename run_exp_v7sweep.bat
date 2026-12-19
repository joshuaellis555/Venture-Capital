@echo off
rem v7 card sweep (Dec 19). Every game plays v7 (c70: committed b4 Blocks, tier 3 points x0.7) and puts 4 of these
rem 14 cards on a random one of their test versions (the "Open for testing" rows in Josh's v7 cards sheet); the
rem other cards keep their v7 version. Each card is changed in about 2 games in 7, so the games that leave it
rem alone are its control in the same run. Letters are card_options_v7b.json's (the sheet now uses the same ones).
rem
rem   Errand Office C        Crucible J K          Middleman B F          Consultancy E F G H
rem   Holding Company G I J K                      Investment House D E   Trust Company E
rem   Central Bank F G       Market Garden E F     Estate Farm J E        Agri Combine H I
rem   Pawnbroker C D         Department Store H I J                       Trading Company M N O
rem
rem Random starting keeps: each player, 1 time in 4, keeps a random 2 of their 3 dealt starting cards instead of
rem choosing (random_starters=0.25; the tier 1 and tier 2 opening picks stay the bots' own). The record lists them.
rem
rem Bots: mcts:6000:2:own:ferg, 4 players. Needs the Rust engine, version 20: run build_rust.bat first.
rem
rem   run_exp_v7sweep.bat           4000 games (about 10 hours at 11 workers)
rem   run_exp_v7sweep.bat 2000      2000 games
rem
rem Results go to results\v7sweep_4p_<games>\: sweepreport.txt (each test version against the games that left
rem its card alone, as win rate / points per copy), randstart.txt (random keepers vs choosers, each starting card's
rem win rate kept vs given up at random, games with and without a random keeper), seats.txt and close.txt.
rem report_v7sweep.bat writes the same reports from a run that is still going or was stopped.
rem A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=4000"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7sweep_4p_%G%"

echo %date% %time%  v7 card sweep with random starting keeps, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "random_starters=0.25" --changes "Errand Office=C, Crucible=J|K, Middleman=B|F, Consultancy=E|F|G|H, Holding Company=G|I|J|K, Investment House=D|E, Trust Company=E, Central Bank=F|G, Market Garden=E|F, Estate Farm=J|E, Agri Combine=H|I, Pawnbroker=C|D, Department Store=H|I|J, Trading Company=M|N|O" --n 4 --games %G% --out %OUT%
if errorlevel 1 goto failed
call :reports
type %OUT%\sweepreport.txt
type %OUT%\randstart.txt
echo %date% %time%  all done
pause
exit /b 0

:reports
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.sweepreport %OUT% > %OUT%\sweepreport.txt 2>&1
python -m auction_engine.randstartreport %OUT% > %OUT%\randstart.txt 2>&1
python -m auction_engine.closereport %OUT% > %OUT%\close.txt 2>&1
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
