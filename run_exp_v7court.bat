@echo off
rem v7 with a $5 Antitrust Court (Dec 19). v7 is now c70: committed b4 Blocks (2 T1 + 1 T2 + 1 T3; an ordinary
rem card joins a Block when it is franchised, Admins are placed at the end) with tier 3 points x0.7, in
rem card_options_v7b.json's Kept rows. "court5" plays it with Antitrust Court E: "$5 -> Buy a market card that has
rem your token, even if you aren't the winning bid" (D costs $10). Shadow Broker's static still makes it $0.
rem
rem Bots: mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1. The base is results\v7t3_4p_<games>\c70 (the same
rem games as v7 now, verified), so the games are paired; it is not played again.
rem
rem Needs the Rust engine, version 19 (the build from the committed-Blocks battery).
rem
rem   run_exp_v7court.bat           1000 games of court5
rem   run_exp_v7court.bat 600       600 games
rem
rem Results go to results\v7court_4p_<games>\court5\. In results\v7court_4p_<games>\: close.txt (c70 and court5 side
rem by side), report.txt (with the paired change and Court buys per game), mix.txt and cardcompare.txt, plus seats.txt.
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
set "OUT=results\v7court_4p_%G%"
if not exist %OUT% mkdir %OUT%
set "BASE=results\v7t3_4p_%G%\c70"
set "RUNS="
if exist %BASE%\games.jsonl (
  set "RUNS=%BASE%"
) else (
  echo Note: %BASE% isn't there, so the reports won't include the $10 Court base.
)

echo %date% %time%  v7 with the $5 Antitrust Court, %G% games, into %OUT%\court5
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "card_tunings=Antitrust Court=E" --games %G% --out %OUT%\court5
if errorlevel 1 goto failed
python -m auction_engine.seatreport %OUT%\court5 > %OUT%\court5\seats.txt 2>&1
set "RUNS=%RUNS% %OUT%\court5"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
python -m auction_engine.expreport %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.mixreport %RUNS% > %OUT%\mix.txt 2>&1
python -m auction_engine.cardcompare %RUNS% > %OUT%\cardcompare.txt 2>&1
type %OUT%\close.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
