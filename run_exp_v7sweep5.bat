@echo off
rem v7 version sweep, round 5 (Dec 28): an annealing sweep of only the cards and spaces Josh reworked, under the
rem pick_stops5 Recall rules (partial Recall: take back the tokens of the cards you choose, only those fire; the
rem track drops to 5 or 0). Every other card stays at the Dec 26 v7 version. Versions are judged as in sweep 4
rem (balance less 1 SE, closeness and strategy balance past 2 SE, evidence-guided draws, newcomer weight).
rem
rem The board has 10 spaces, one copy each: Smallholding, Grain Cart, Assayer's Yard, Wholesaler, Civic Fund,
rem Antitrust Court, Back Room Deal D (B at 1 copy), Broker's Desk, Business Meeting, Referral.
rem
rem Start (current best) and alternates:
rem   Salon          D  | F: Recall 1 Green $1 -> star 2 (2x), 1 White $3 -> star 7
rem                       G: Recall 2 Green -> star 3, 1 White $3 -> star 7
rem                       H: Action 1 Green -> star 2 (1x); Recall 1 White $3 -> star 7
rem   Central Bank   G  | I: Action $4; Recall $3 -> star 1 (3x)
rem                       J: Action $6 -> star 2 (2x), no End
rem                       K: Action $4; End star 1 per $3 you hold (max star 8)
rem   Agri Combine   J  | all at incorporate 2 Red 1 Green 1 White, no End:
rem                       L: Action 2 Red; Recall 2 Red -> star 1 (4x)
rem                       M: Action 3 Red -> star 2 (2x), then 2 Red
rem                       N: Action 2 Red, then 3 Red -> star 1 (3x)
rem   Stock Exchange G  | O, P, Q: Recall stop at 10, star 7 / 8 / 9
rem                       R, S: Recall stop at 15, star 7 / 8
rem                       T: keep any track at Recall (keep up to 40), star 7
rem   Broker's Desk  B: Pay $3, $1 -> track up 1 (any number), then a free token on a market card
rem                     | C: the old text ($2 -> up 1, then the free token), 1 copy
rem   Business Meeting B: $2 -> track up 1 (any number), then you may place a token on a market card and take its Action
rem                     | A: not in the game
rem   Back Room Deal D (B at 1 copy) | E: $4 -> track up 3 (1x), Recall up 1
rem   Referral       C: reveal the top card of a deck of your choice for $2, then you may put a token on it
rem                     | B: $2, then you may place a token on it and take its Action
rem                       D: tier 1 $2, tier 2 $3, tier 3 $4, then the token; E: $2 with no token; A: not in the game
rem
rem Each game puts 3 of the 8 on an alternate; the rest play their current best.
rem
rem Dec 28 at about game 1,750 (Josh): from the next batch, Referral F ($5 any tier) and G ($4 / $7 / $10), both
rem reveal only, join and B, C, D are cut; Curator (Fence) C $4 / D $3 star 1, Curio Shop H $2 star 4 / I $3 star 5
rem and Ceramics Studio (Kiln) G star 3 / I, J (White at $9) join; 4 cards off their best per game instead of 3.
rem All of these are safe to pass on every start.
rem Dec 28 at about game 2,900 (Josh): spaces settled on Back Room Deal E, Broker's Desk B, Business
rem Meeting B (the others cut), and more Fence and Kiln alternates, from the next batch:
rem   Fence B (7 Red / 7 Green), E $3, F $5, G $4 star 1;  Kiln H $6, K $6 star 3, L $7, M $7 star 3
rem Dec 29 (Josh): Referral settles on F ($5 any tier, reveal only; now worded "$5 -> Reveal the top card of a deck
rem   of your choice into the market (1x)", same effect): A, E and G cut from the next batch.
rem Dec 29 (Josh): extended to 12,000 games. Wholesaler I (sell any number of one kind) waits for a dedicated
rem   Wholesaler sweep after this one, with sell-3/sell-4 versions and Red $3 versions of each.
rem Dec 29 (Josh): Wholesaler H = G selling 5 of one kind instead of 6, from the next batch.
rem Dec 29 (Josh): Assayer's Yard H = F at $12 (1 Green $12 -> 1 White, Recall star 2), from the next batch.
rem Dec 29 (Josh): aim the winners' ability-heavy share at ~55% (was ~63%). Static estimate from the
rem sweep's games: every business's incorporation star x1.1 gets there, so each business gets a version at
rem the rounded-up star (rounded down = its current version); 12 cards off their best per game instead of 4.
rem Usage: run_exp_v7sweep5.bat [games]   (default 10000; stop it any time, run it again to resume)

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
if "%G%"=="" set "G=12000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7sweep5_4p"

echo %date% %time%  v7 version sweep round 5, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "random_starters=0" --set "recall_pick=true" --set "recall_stops=5" --set "card_tunings=Back Room Deal=D, Broker's Desk=B, Business Meeting=B, Referral=C" --changes "Salon=F|G|H, Central Bank=I|J|K, Agri Combine=L|M|N, Back Room Deal=E, Stock Exchange=O|P|Q|R|S|T, Broker's Desk=C, Business Meeting=A, Referral=A|B|D|E" --n 3 --anneal 0,250,0.25,60,5000 --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4" --anneal-update "rule=2,explore=1,new_n=200,new_w=0.5" --anneal-add "Assayer's Yard=H, Wholesaler=H, Referral=F|G, Fence=B|C|D|E|F|G|H, Curio Shop=H|I|J, Kiln=G|H|I|J|K|L|M|N, Agri Combine=O, Assay Office=G, Bakery=G, Brewery=N, Cannery=J, Catalog House=D, Central Bank=L, Clearing House=I, Consultancy=J, Department Store=N, Estate Farm=L, Exhibit Hall=G, Farm Co-op=H, Fixer=C, Floor Exchange=G, Gallery=D, General Store=C, Glassworks=H, Grange=H, Holding Company=H, Interest Office=G, Investment House=F, Lobbying Firm=D, Market Garden=G, Messenger=I, Middleman=H, Mill Trust=G, Museum=G, Pawnbroker=G, Refinery=M, Runner=H, Salon=I, Savings & Loan=G, Scout=F, Shadow Broker=A, Sketch Studio=F, Smelter=K, Smelting Trust=M, Stock Exchange=S, Talent Admin=L, Textile Mill=I, Ticker Office=I, Trading Company=L, Trust Company=I" --anneal-drop "Referral=A|B|C|D|E|G, Back Room Deal=D, Broker's Desk=C, Business Meeting=A" --anneal-n 12 --games %G% --out %OUT%
if errorlevel 1 goto failed
call report_v7sweep5.bat nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
