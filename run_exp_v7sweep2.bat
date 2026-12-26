@echo off
rem v7 annealing card sweep, round 2 (Dec 19 evening). Same rules as run_exp_v7sweep.bat (v7 = c70: committed b4
rem Blocks, tier 3 points x0.7; random starting keeps for 1 player in 4), with three changes:
rem
rem 1. More cards and versions. Letters are card_options_v7b.json's, which match Josh's v7 cards sheet. Dropped from
rem    round 1: Crucible K, Middleman B, Consultancy G H, Holding Company G I, Market Garden F, Pawnbroker D,
rem    Department Store H I. Added: Josh's new sheet rows and Claude's cost/star rows.
rem
rem   Errand Office C          Crucible J              Middleman F             Consultancy E F I
rem   Holding Company J K L    Investment House D E    Trust Company E F G     Central Bank F G H
rem   Market Garden E          Estate Farm J E         Agri Combine H I J      Pawnbroker C E
rem   Department Store J K L M Trading Company M N O   Ticker Stand B C D      Homestead D E F
rem   Strongbox B              Corner Shop H           Head Office F           Clearing House C D F
rem   Fixer A H I              General Store C D       Smelting Trust J K      Scout C D
rem   Brewery H I
rem
rem    6 of these 25 cards play a version other than their current best in each game (round 1: 4 of 14). The
rem    version is drawn by weight 1 / (its buys or keeps so far + 50), so new versions catch up on data.
rem
rem 2. A looser switching rule: a version takes over when it is closer to the average than the current best by more
rem    than a quarter of its standard error, with 30+ buys or keeps (round 1: a whole SE and 40; it switched only
rem    twice in 1,200 games). A lucky version that takes over then plays most games, so it soon shows, and the old
rem    best takes back over. Choices start at once (no warmup).
rem
rem 3. Round 1's games count in every choice (--anneal-prior): all of results\v7anneal_4p_4000's games below its
rem    first missing seed when this run starts. Stop round 1 first (Ctrl+C in its window). Trading Company N and O
rem    have new points since round 1 (6 and 7), so round 1's games of those two versions are left out.
rem
rem Bots: mcts:6000:2:own:ferg, 4 players. Needs the Rust engine, version 20 (no rebuild needed since round 1).
rem
rem   run_exp_v7sweep2.bat           4000 games (about 10 hours at 11 workers)
rem   run_exp_v7sweep2.bat 2000      2000 games
rem
rem Results go to results\v7anneal2_4p_<games>\: anneal.txt (round 1 shows as the "prior" phase), sweepreport.txt,
rem randstart.txt, seats.txt, close.txt. report_v7sweep2.bat writes them from a run that is still going or stopped.
rem A stopped run picks up where it left off, with the same choices, when started again with the same arguments.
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
set "PRIOR=results\v7anneal_4p_4000"
if not exist %PRIOR%\games.jsonl (
  echo %PRIOR%\games.jsonl isn't there: round 1's games are needed.
  pause
  exit /b 1
)

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7anneal2_4p_%G%"

echo %date% %time%  v7 annealing card sweep round 2, %G% games, into %OUT% (with %PRIOR%'s games)
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "random_starters=0.25" --changes "Errand Office=C, Crucible=J, Middleman=F, Consultancy=E|F|I, Holding Company=J|K|L, Investment House=D|E, Trust Company=E|F|G, Central Bank=F|G|H, Market Garden=E, Estate Farm=J|E, Agri Combine=H|I|J, Pawnbroker=C|E, Department Store=J|K|L|M, Trading Company=M|N|O, Ticker Stand=B|C|D, Homestead=D|E|F, Strongbox=B, Corner Shop=H, Head Office=F, Clearing House=C|D|F, Fixer=A|H|I, General Store=C|D, Smelting Trust=J|K, Scout=C|D, Brewery=H|I" --n 6 --anneal 0,220,0.25,30 --anneal-prior %PRIOR% --anneal-prior-skip "Trading Company=N|O" --games %G% --out %OUT%
if errorlevel 1 goto failed
call :reports
type %OUT%\anneal.txt
type %OUT%\randstart.txt
echo %date% %time%  all done
pause
exit /b 0

:reports
python -m auction_engine.annealreport %OUT% > %OUT%\anneal.txt 2>&1
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.sweepreport %OUT% > %OUT%\sweepreport.txt 2>&1
python -m auction_engine.randstartreport %OUT% > %OUT%\randstart.txt 2>&1
python -m auction_engine.closereport %OUT% > %OUT%\close.txt 2>&1
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
