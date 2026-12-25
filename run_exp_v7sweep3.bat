@echo off
rem v7 annealing card sweep, round 3 (Dec 20). Same rules as round 2 (run_exp_v7sweep2.bat: v7 = c70, random
rem starting keeps for 1 player in 4, a version takes over when it is closer to the average than the current best by
rem more than a quarter of its SE, with 30+ buys or keeps, batches of 220, no warmup), with three changes:
rem
rem 1. Old games count less. Each game's weight halves every 1,500 games played after it (--anneal 0,220,0.25,30,1500),
rem    because a card's win rate drifts as the other cards change (round 2 found defaults that had moved 2-3.5 SE
rem    since round 1). Nothing is dropped: a version a choice overshoots keeps its numbers and can come back. The SE
rem    and the 30+ rule use each version's effective number of games, and so do the weighted draws.
rem
rem 2. Rounds 1 and 2 both count (--anneal-prior), round 1 first, so round 2's games weigh more. Stop round 2 first
rem    (Ctrl+C in its window). Left out as changed since: round 1's Trading Company N and O (new points) and round 2's
rem    Clearing House F (that letter is now Josh's new row; round 2's F, $5 star 4, is now G).
rem
rem 3. More versions: 31 cards, 7 off their current best in each game. Stock Exchange's "keep up to N track at
rem    Recall" is now a Static (it works at every Recall, token or not; Rust engine 21, so run build_rust.bat first).
rem    Its Recall versions are out of the sweep: it starts at H (Static keep 5, star 8) and tries G (keep 7, star 7),
rem    I (keep 5, star 6), J (keep 3, star 8) and K (keep 7, star 5). The earlier rounds' Stock Exchange games played
rem    the Recall version, so they are left out.
rem
rem   Errand Office C          Crucible J              Middleman F             Consultancy E F I
rem   Holding Company J K L    Investment House D E    Trust Company E F G H   Central Bank F G H
rem   Market Garden E          Estate Farm J E         Agri Combine H I J      Pawnbroker C E
rem   Department Store J K L M Trading Company M N O   Ticker Stand B C D      Homestead D E F
rem   Strongbox B              Corner Shop H           Head Office F           Clearing House C D E F G H
rem   Fixer A H I              General Store C D       Smelting Trust J K      Scout C D
rem   Brewery H I              Museum K                Gallery F               Cannery G
rem   Teller Window B          Stock Exchange H G I J K Refinery G I
rem
rem Bots: mcts:6000:2:own:ferg, 4 players. Needs the Rust engine, version 21: run build_rust.bat once first.
rem
rem   run_exp_v7sweep3.bat           10000 games (about 23 hours at 11 workers; meant to be stopped with Ctrl+C)
rem   run_exp_v7sweep3.bat 6000      6000 games
rem
rem Results go to results\v7anneal3_4p_<games>\. Stopping it with Ctrl+C loses only the games being played;
rem report_v7sweep3.bat then writes anneal.txt (its "NOW" section is what the run steers by), sweepreport.txt,
rem randstart.txt, seats.txt and close.txt. Started again with the same arguments, it picks up where it left off.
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
if "%G%"=="" set "G=10000"
set "PRIOR1=results\v7anneal_4p_4000"
set "PRIOR2=results\v7anneal2_4p_4000"
if not exist %PRIOR1%\games.jsonl (
  echo %PRIOR1%\games.jsonl isn't there: round 1's games are needed.
  pause
  exit /b 1
)
if not exist %PRIOR2%\games.jsonl (
  echo %PRIOR2%\games.jsonl isn't there: round 2's games are needed.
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
set "OUT=results\v7anneal3_4p_%G%"

echo %date% %time%  v7 annealing card sweep round 3, %G% games, into %OUT% (with rounds 1 and 2)
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=4 --set "random_starters=0.25" --set "card_tunings=Stock Exchange=H" --changes "Errand Office=C, Crucible=J, Middleman=F, Consultancy=E|F|I, Holding Company=J|K|L, Investment House=D|E, Trust Company=E|F|G|H, Central Bank=F|G|H, Market Garden=E, Estate Farm=J|E, Agri Combine=H|I|J, Pawnbroker=C|E, Department Store=J|K|L|M, Trading Company=M|N|O, Ticker Stand=B|C|D, Homestead=D|E|F, Strongbox=B, Corner Shop=H, Head Office=F, Clearing House=C|D|E|F|G|H, Fixer=A|H|I, General Store=C|D, Smelting Trust=J|K, Scout=C|D, Brewery=H|I, Museum=K, Gallery=F, Cannery=G, Teller Window=B, Stock Exchange=G|I|J|K, Refinery=G|I" --n 7 --anneal 0,220,0.25,30,1500 --anneal-prior %PRIOR1%,%PRIOR2% --anneal-prior-skip "1:Trading Company=N|O, 2:Clearing House=F, Stock Exchange=H" --games %G% --out %OUT%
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
