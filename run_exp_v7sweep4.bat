@echo off
rem v7 version sweep, round 4 (Dec 22): the annealing sweep again (alternate versions, not nudged numbers), but each
rem version is now judged by the tune's three objectives instead of win rate alone:
rem
rem   balance    how far its buyers' (starters: owners') win rate is from par, less 1 SE (noise=1);
rem   closeness  last place / winner in the games where it was in play, against the card's current best;
rem   strategy   the gap between players with 40%+ of their points from Recall-type and End abilities and the rest,
rem              in those games: how much closer to 0 it is than with the current best.
rem Closeness and strategy differences count only past 2 SE (gain_t=2), as in the tune. Weights: closeness 0.5 and
rem strategy 0.5 of balance (each term scaled by its typical size over all versions). A version takes over when its
rem score beats the current best's by 0.25, with 60+ buys, keeps or games. Public spaces have no win rate, so they
rem are judged by closeness and strategy alone.
rem
rem The game: v7 final with the public spaces' Recall versions (start: Smallholding C R[1 Red], Grain Cart C
rem R[1 Green], Assayer's Yard G R[star 1], Back Room Deal B R[track up 1]; the spaces' no-Recall versions are out).
rem Random starting keeps for 1 player in 4 (so starting cards the bots skip, like Showroom, still get measured).
rem No seat-money or franchise-multiplier dials.
rem
rem Versions (Josh's sheet, "Open for testing" Yes; Dec 22): 50 cards, 107 alternates besides the current version.
rem Each game puts 12 random cards on an alternate (drawn toward the ones with fewer games so far); the rest play
rem their current best:
rem   Agri Combine G H I; Assay Office E; Assayers Yard E F; Back Room Deal C; Bakery A D E F; Brewery J K
rem   Cannery H; Central Bank E F; Clearing House C D E F; Consultancy D E F G H; Corner Shop G; Crucible D A K
rem   Department Store F H I J; Errand Office C; Estate Farm J E; Fixer G A; Floor Exchange C; Gallery E
rem   Glassworks E F G; Grain Cart B; Grange E F G; Head Office B; Holding Company G I J K; Homestead C E
rem   Investment House C E; Kiln I G J; Lobbying Firm B C; Market Garden E F; Messenger E; Middleman E B
rem   Museum H I J; Orchard B C; Pawnbroker B D E; Refinery F J K; Runner F G; Savings & Loan F; Scout A C
rem   Shadow Broker A; Showroom K L M; Sketch Studio E; Smallholding B; Smelter J; Smelting Trust I
rem   Stock Exchange H I J K; Talent Admin J K; Textile Mill G; Ticker Office E I J; Ticker Stand A B
rem   Trading Company M N L; Trust Company B E
rem
rem Evidence rules (added Dec 22; a run started before them switches them on from its next batch when restarted,
rem keeping every game): a version's balance is its expected distance from par, sqrt(distance^2 + SE^2), so having
rem few games counts against it instead of for it; and the off-best games go where the answer is still open: each
rem alternate's share follows its chance of truly beating the current best (never below a 5% floor), and cards
rem whose alternates could still win are taken off their best more often. Each game's versions are still drawn
rem before it is played, so every version's numbers stay fair; only how many games each gets changes.
rem
rem Added Dec 22 (Josh's sheet; for cards with no version near par): Brewery L and M, Crucible L, Messenger F,
rem Stock Exchange L. A sweep started before them takes them in from its next batch when restarted (--anneal-add).
rem Added Dec 23 (Josh's sheet): Crucible M and N, Messenger G and H, Stock Exchange M and N, the same way
rem (the versions already in the sweep are skipped).
rem Added Dec 23 evening (Josh's sheet): Agri Combine K, Assay Office F, Cannery I, Charter C, Corner Shop A,
rem Curio Shop G, Estate Farm K, Fence (Curator) B, Gallery G, Hand Mill B, Interest Office F, Mill Trust F,
rem Museum L, Pawnbroker F, Refinery L, Salon E, Ticker Stand E. Cards new to the sweep start at their v7 version.
rem (A new run started with this file has them from the start.)
rem Added Dec 24 (Josh's sheet): Corner Shop I (sheet's F), Fence (Curator) C and D, Fixer J (sheet's I), Hand Mill C,
rem Scout E, Shadow Broker C, Smelting Trust L, Textile Mill H, Ticker Stand F.
rem Cut Dec 24 (--anneal-drop; marked No in the sheet): 25 versions that clearly weren't helping, v7 versions
rem included. From the next batch they are never drawn or chosen; a card whose best is cut moves to its best
rem other version. Their games still count. Newcomer weight (new_n=200, new_w=0.5): a version with under 200
rem recent games is drawn off-best with weight at least 0.5 x (1 - its recent games / 200), so new versions
rem get games quickly. Both start at the next batch; earlier batches replay as played.
rem Dec 24, spaces (Josh's sheet): Assayer's Yard settled on F (Recall *2), Grain Cart on C, Smallholding on B
rem (Recall $2), Back Room Deal on B (Recall up 1), by cutting the others. Added Wholesaler G (Green $5 each)
rem and Civic Fund I (3 Green -> *3; the sheet's H) and J ($5/3 Red/1 Green -> *1, 1 White -> *5).
rem Dec 25 (Josh): Wholesaler settled on G and Civic Fund on J (the others cut).
rem
rem Old games count less: a game's weight halves every 5,000 games played after it, and nothing is dropped, so a
rem version can come back if the other cards move. The 500 games of results\spacerecall_4p_500\recall4 (exactly the
rem starting versions) count as earlier games if that folder is there.
rem
rem Bots: mcts:6000:2:own:fergk (the tune's bots), 4 players. Needs the Rust engine, version 25 (build_rust.bat).
rem Stop the 6k tune first: both use every core, and this replaces it.
rem
rem   run_exp_v7sweep4.bat            100000 games (a week is about 45,000; meant to be stopped with Ctrl+C)
rem
rem Results go to results\v7sweep4_4p\. report_v7sweep4.bat writes anneal.txt (SCORE = what the run steers by:
rem each version's balance, closeness, strategy gap and score), close.txt, randstart.txt and seats.txt, any time.
rem Started again, it picks up where it left off. It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
set "PYTHONIOENCODING=utf-8"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=100000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7sweep4_4p"
set "PRIOR="
if exist results\spacerecall_4p_500\recall4\games.jsonl set "PRIOR=--anneal-prior results\spacerecall_4p_500\recall4"
if exist %OUT%\meta.json set "PRIOR="

echo %date% %time%  v7 version sweep round 4, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "random_starters=0.25" --set "card_tunings=Smallholding=C, Grain Cart=C, Assayer's Yard=G, Back Room Deal=B" --changes "Agri Combine=G|H|I, Assay Office=E, Assayer's Yard=E|F, Back Room Deal=C, Bakery=A|D|E|F, Brewery=J|K, Cannery=H, Central Bank=E|F, Clearing House=C|D|E|F, Consultancy=D|E|F|G|H, Corner Shop=G, Crucible=D|A|K, Department Store=F|H|I|J, Errand Office=C, Estate Farm=J|E, Fixer=G|A, Floor Exchange=C, Gallery=E, Glassworks=E|F|G, Grain Cart=B, Grange=E|F|G, Head Office=B, Holding Company=G|I|J|K, Homestead=C|E, Investment House=C|E, Kiln=I|G|J, Lobbying Firm=B|C, Market Garden=E|F, Messenger=E, Middleman=E|B, Museum=H|I|J, Orchard=B|C, Pawnbroker=B|D|E, Refinery=F|J|K, Runner=F|G, Savings & Loan=F, Scout=A|C, Shadow Broker=A, Showroom=K|L|M, Sketch Studio=E, Smallholding=B, Smelter=J, Smelting Trust=I, Stock Exchange=H|I|J|K, Talent Admin=J|K, Textile Mill=G, Ticker Office=E|I|J, Ticker Stand=A|B, Trading Company=M|N|L, Trust Company=B|E" --n 12 --anneal 0,250,0.25,60,5000 --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4" --anneal-update "rule=2,explore=1,new_n=200,new_w=0.5" --anneal-add "Agri Combine=K, Assay Office=F, Brewery=L|M, Cannery=I, Charter=C, Corner Shop=A|I, Crucible=L|M|N, Curio Shop=G, Estate Farm=K, Fence=B|C|D, Fixer=J, Gallery=G, Hand Mill=B|C, Interest Office=F, Messenger=F|G|H, Mill Trust=F, Museum=L, Pawnbroker=F, Refinery=L, Salon=E, Scout=E, Shadow Broker=C, Smelting Trust=L, Stock Exchange=L|M|N, Textile Mill=H, Ticker Stand=E|F, Wholesaler=G, Civic Fund=I|J" --anneal-drop "Assayer's Yard=E|G, Back Room Deal=C, Civic Fund=G|I, Grain Cart=B, Smallholding=C, Wholesaler=F, Brewery=D|J, Consultancy=G, Corner Shop=G, Crucible=K, Department Store=F|H, Fixer=A, Floor Exchange=C, Gallery=F, Glassworks=C, Holding Company=G, Homestead=C, Market Garden=A, Messenger=D, Refinery=F|K, Scout=A, Shadow Broker=A, Showroom=J|K, Ticker Stand=A|B|E, Trust Company=E" %PRIOR% --games %G% --out %OUT%
if errorlevel 1 goto failed
call report_v7sweep4.bat nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
