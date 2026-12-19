@echo off
rem v7 b4 with lower tier 3 points (Dec 18). In b4 (Blocks of 2 T1 + 1 T2 + 1 T3), tier 3 buyers won 33.3% against
rem 28.5% for all buyers, and T3 win rates rose with their points. This scales every T3 card's points by x0.85
rem ("t85") or x0.7 ("t70"), rounded half up, through card_adjust (the card file is not changed):
rem
rem   card               x1   x0.85   x0.7
rem   Trading Company    13    11      9
rem   Stock Exchange     11     9      8
rem   Mill Trust         10     9      7
rem   Agri Combine        9     8      6
rem   Smelting Trust      9     8      6
rem   Central Bank        7     6      5
rem   Museum              7     6      5
rem   Shadow Broker       5     4      4
rem   Holding Company     4     3      3
rem
rem Everything else is the b4 run of run_exp_v7blocks.bat: card_options_v7b.json, preset v7, franchise_blocks
rem 2,1,1, mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1. The x1 base is results\v7blocks_4p_<games>\b4 (the
rem same seeds, so the games are paired); it is not played again.
rem
rem Needs the Rust engine, version 18 (the same build as the Blocks battery).
rem
rem   run_exp_v7t3.bat              1000 games each of t85 and t70
rem   run_exp_v7t3.bat 1000 t70     only t70
rem
rem Results go to results\v7t3_4p_<games>\t85\ and \t70\. In results\v7t3_4p_<games>\: close.txt (b4, t85, t70
rem side by side: gap, last/winner, leader after round 15, buys, points-heavy players, Admins), report.txt,
rem mix.txt and cardcompare.txt (every card's win rate in each run), plus seats.txt in each run's folder.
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
set "VARIANTS=%~2"
if "%VARIANTS%"=="" set "VARIANTS=t85 t70"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7t3_4p_%G%"
if not exist %OUT% mkdir %OUT%
set "BASE=results\v7blocks_4p_%G%\b4"
set "RUNS="
if exist %BASE%\games.jsonl (
  set "RUNS=%BASE%"
) else (
  echo Note: %BASE% isn't there yet, so the reports won't include the x1 base.
)

for %%V in (%VARIANTS%) do (
  call :one %%V
  if errorlevel 1 goto failed
)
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

:one
set "ADJ=none"
if /i "%1"=="t85" set "ADJ=Trading Company=pts-2, Stock Exchange=pts-2, Mill Trust=pts-1, Agri Combine=pts-1, Smelting Trust=pts-1, Central Bank=pts-1, Museum=pts-1, Shadow Broker=pts-1, Holding Company=pts-1"
if /i "%1"=="t70" set "ADJ=Trading Company=pts-4, Stock Exchange=pts-3, Mill Trust=pts-3, Agri Combine=pts-3, Smelting Trust=pts-3, Central Bank=pts-2, Museum=pts-2, Shadow Broker=pts-1, Holding Company=pts-1"
if "%ADJ%"=="none" (
  echo Unknown variant %1: use t85 or t70.
  exit /b 1
)
echo %date% %time%  v7 b4 %1, %G% games, into %OUT%\%1
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "franchise_blocks=2,1,1" --set "card_adjust=%ADJ%" --games %G% --out %OUT%\%1
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%1 > %OUT%\%1\seats.txt 2>&1
set "RUNS=%RUNS% %OUT%\%1"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
exit /b 0
