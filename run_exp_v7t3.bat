@echo off
rem v7 b4 with committed Blocks and lower tier 3 points (Dec 18).
rem
rem Committed Blocks (franchise_commit): an ordinary card goes into a Block when it is franchised and stays there.
rem It joins the Block of its type, with a free slot for it, where it adds the most (in practice the largest
rem Block that can hold it), or starts a new Block. Only Admins are placed at the end, wherever they score best.
rem
rem In b4 (Blocks of 2 T1 + 1 T2 + 1 T3), tier 3 buyers won 33.3% against 28.5% for all buyers, and T3 win rates
rem rose with their points. The runs scale every T3 card's points by x1 ("c100"), x0.85 ("c85") or x0.7 ("c70"),
rem rounded half up, through card_adjust (the card file is not changed). "t85" and "t70" are the same scales with
rem the Blocks of the first battery (arranged freely at the end); they don't run unless named.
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
rem Everything else is the b4 run of run_exp_v7blocks.bat: card_options_v7b.json, preset v7b4, franchise_blocks
rem 2,1,1, mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1. The x1 base is results\v7blocks_4p_<games>\b4 (the
rem same seeds, so the games are paired); it is not played again.
rem
rem Needs the Rust engine, version 19: run build_rust.bat first (after the Blocks battery has finished).
rem
rem   run_exp_v7t3.bat              1000 games each of c100, c85 and c70
rem   run_exp_v7t3.bat 1000 c70     only c70
rem
rem Results go to results\v7t3_4p_<games>\c100\, \c85\ and \c70\. In results\v7t3_4p_<games>\: close.txt (b4 and
rem the new runs side by side: gap, last/winner, leader after round 15, buys, points-heavy players, Admins), report.txt,
rem mix.txt and cardcompare.txt (every card's win rate in each run), plus seats.txt in each run's folder.
rem A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
rem The Dec 18 tier 3 points (the card file's Kept rows have the Dec 19 v7 values since then):
set "OLDT3=Agri Combine=F, Central Bank=C, Holding Company=G, Mill Trust=A, Museum=G, Shadow Broker=A, Smelting Trust=C, Stock Exchange=C, Trading Company=H"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=1000"
set "VARIANTS=%~2"
if "%VARIANTS%"=="" set "VARIANTS=c100 c85 c70"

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
set "COMMIT=true"
set "A85=Trading Company=pts-2, Stock Exchange=pts-2, Mill Trust=pts-1, Agri Combine=pts-1, Smelting Trust=pts-1, Central Bank=pts-1, Museum=pts-1, Shadow Broker=pts-1, Holding Company=pts-1"
set "A70=Trading Company=pts-4, Stock Exchange=pts-3, Mill Trust=pts-3, Agri Combine=pts-3, Smelting Trust=pts-3, Central Bank=pts-2, Museum=pts-2, Shadow Broker=pts-1, Holding Company=pts-1"
if /i "%1"=="c100" set "ADJ="
if /i "%1"=="c85" set "ADJ=%A85%"
if /i "%1"=="c70" set "ADJ=%A70%"
if /i "%1"=="t85" (
  set "ADJ=%A85%"
  set "COMMIT=false"
)
if /i "%1"=="t70" (
  set "ADJ=%A70%"
  set "COMMIT=false"
)
if /i not "%1"=="c100" if "%ADJ%"=="none" (
  echo Unknown variant %1: use c100, c85, c70, t85 or t70.
  exit /b 1
)
echo %date% %time%  v7 b4 %1 ^(committed Blocks: %COMMIT%^), %G% games, into %OUT%\%1
python -m auction_engine.overnight --engine rust --preset v7b4 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "card_tunings=%OLDT3%" --set "franchise_blocks=2,1,1" --set "franchise_commit=%COMMIT%" --set "card_adjust=%ADJ%" --games %G% --out %OUT%\%1
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%1 > %OUT%\%1\seats.txt 2>&1
set "RUNS=%RUNS% %OUT%\%1"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
exit /b 0
