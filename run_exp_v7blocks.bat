@echo off
rem v7 Blocks test (Dec 18): the v6 final rules and economy, with franchising changed. Franchised cards are scored
rem in Blocks, built at the end of the game: a Block holds cards of one type, at most 4 cards ("s4") or 3 cards
rem ("s3") of any tiers, or at most 2 T1 + 1 T2 + 1 T3 ("b4") or 1 T1 + 1 T2 + 1 T3 ("b3"), and scores its
rem count x its points, like a v6 set. A typed starting card
rem fills a T1 slot. Admin (Agency renamed) is wild: any number of Admins can join a Block of one other type, or
rem make Blocks of their own. A player's franchise score at any moment is the best arrangement of their cards,
rem and the bots plan with that. Admin still counts as its own type for "per franchised type".
rem "sets" is the same v7 card file without Blocks: v6 franchising (one set per type), Admin an ordinary type.
rem
rem Card file card_options_v7b.json (Josh's v7 sheet, Dec 18): Admin decks 4 T1 / 3 T2 / 2 T3 with lower points,
rem new Fence, Lobbying Firm and Shadow Broker (the Antitrust Court costs it $0).
rem
rem Bots: mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1 (the same seeds as results\leap_4p_1000\leap_s5b, the
rem v6 final, which the reports use as the reference when that folder is there; it is not played again).
rem
rem Needs the Rust engine, version 18: run build_rust.bat first.
rem
rem   run_exp_v7blocks.bat              1000 games each of s4, s3, b4, b3 and sets (in that order)
rem   run_exp_v7blocks.bat 600          600 games each
rem   run_exp_v7blocks.bat 1000 b3      only b3
rem
rem Results go to results\v7blocks_4p_<games>\s4\, \s3\, \b4\, \b3\ and \sets\. In results\v7blocks_4p_<games>\: close.txt (how close
rem the finishes are: gap, last/winner, leader after round 15, buys, points-heavy players, Admins), report.txt
rem (side by side with the v6 final), mix.txt (franchise against in-game points) and cardcompare.txt.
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
if "%VARIANTS%"=="" set "VARIANTS=s4 s3 b4 b3 sets"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7blocks_4p_%G%"
if not exist %OUT% mkdir %OUT%
set "REF=results\leap_4p_1000\leap_s5b"
set "RUNS="
if exist %REF%\games.jsonl set "RUNS=%REF%"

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
set "CAPS=none"
if /i "%1"=="s4" set "CAPS=4"
if /i "%1"=="s3" set "CAPS=3"
if /i "%1"=="b4" set "CAPS=2,1,1"
if /i "%1"=="b3" set "CAPS=1,1,1"
if /i "%1"=="sets" set "CAPS="
if "%CAPS%"=="none" (
  echo Unknown variant %1: use s4, s3, b4, b3 or sets.
  exit /b 1
)
echo %date% %time%  v7 %1 ^(Blocks: %CAPS%^), %G% games, into %OUT%\%1
python -m auction_engine.overnight --engine rust --preset v7b4 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "card_tunings=%OLDT3%" --set "franchise_blocks=%CAPS%" --games %G% --out %OUT%\%1
if errorlevel 1 exit /b 1
python -m auction_engine.seatreport %OUT%\%1 > %OUT%\%1\seats.txt 2>&1
set "RUNS=%RUNS% %OUT%\%1"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
exit /b 0
