@echo off
rem v7 rebalance sweep (Dec 31): the caps battery's civicK set (final set + solo caps, Civic Fund K) with incorporation
rem points x0.80 (franchise_points_mult=0.8), under the pick_stops5 Recall rules. The battery put ability-heavy winners
rem at 48% at x0.85 and 66% at x0.75, so x0.80 should land near Josh's 50-55% band; cards tuned at full incorporation
rem points drift apart there (ability cards hot, incorporation cards cold), so this sweep rebalances them.
rem
rem Every business and starting card plays its current version or an alternate: star +1 and star -1 on all of them,
rem cost +1 on the hot ability cards (Grange, Fixer, Shadow Broker, Interest Office, Museum, Savings & Loan, Gallery,
rem Fence, Salon, Sketch Studio), cost +1 star -1 on the hottest four, cost -1 on the cold ones (General Store,
rem Bakery, Department Store, Clearing House, Teller Window), star +2 on Crucible and Corner Shop. 144 versions on
rem 63 cards; each game puts 12 cards off their best. Bots, scoring and anneal settings as in sweep 5.
rem Jan 1 (run_exp_v7rebal2.bat): resumes the same run and adds ability versions where no cost/star version came
rem near par: Sketch Studio J/K/L (Recall 1x, $2, 1x at star 4) and Fixer K/L (Action 1x, 3 Red -> 2 Red).
rem Usage: run_exp_v7rebal2.bat [games]   (default 8000; stop it any time, run it again to resume or extend)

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
if "%G%"=="" set "G=8000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7rebal_4p"

echo %date% %time%  v7 rebalance sweep at incorporation x0.80, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set "num_players=4" --set "random_starters=0" --set "recall_pick=true" --set "recall_stops=5" --set "franchise_points_mult=0.8" --set "card_tunings=Agri Combine=O, Assay Office=G, Assayer's Yard=H, Back Room Deal=E, Brewery=N, Broker's Desk=B, Business Meeting=B, Catalog House=D, Central Bank=I, Consultancy=J, Curio Shop=K, Estate Farm=L, Farm Co-op=H, Fence=H, Fixer=C, Floor Exchange=G, Gallery=D, Interest Office=G, Investment House=F, Kiln=I, Lobbying Firm=G, Messenger=I, Museum=M, Pawnbroker=G, Referral=F, Runner=H, Salon=I, Savings & Loan=G, Sketch Studio=F, Stock Exchange=S, Talent Admin=L, Trading Company=L, Trust Company=I, Wholesaler=Q, Civic Fund=K, Crucible=O, Smelter=L, Mill Trust=I, Textile Mill=K, Smelting Trust=N, Refinery=N" --changes "Fixer=F|H|I, Middleman=H|I, Scout=F|G, Fence=I|C|J|F, Interest Office=H|E|I, Savings & Loan=H|F|I, Teller Window=C|D|B, Messenger=J|F, Runner=I|F, Ticker Office=I|K, Grange=H|B|I, Orchard=D|E, Market Garden=G|H, Curio Shop=M|N, Exhibit Hall=G|C, Sketch Studio=G|E|H|I, Bakery=G|A|H, Cannery=J|K, Gristmill=C|D, Assay Office=H|E, Kiln=O|J, Smelter=O|P, General Store=C|A|D, Market Stall=E|D, Pawnbroker=H|C, Consultancy=K|I, Talent Admin=B|J, Lobbying Firm=H|I, Investment House=G|E, Trust Company=J|H, Clearing House=I|B|G, Floor Exchange=H|D, Estate Farm=M|I, Farm Co-op=I|C, Gallery=H|G|I|F, Salon=J|H|K|L, Brewery=O|L, Textile Mill=M|N, Glassworks=H|I, Refinery=P|Q, Catalog House=E|B, Department Store=N|O|P, Holding Company=H|M, Shadow Broker=A|D|E, Central Bank=M|N, Stock Exchange=U|R, Agri Combine=P|J, Museum=N|O|P, Mill Trust=K|L, Smelting Trust=Q|R, Trading Company=I|M, Errand Office=B|E, Strongbox=B|C, Ticker Stand=G|H, Homestead=G|H, Studio=H|E, Hand Mill=D|E, Crucible=U|V, Corner Shop=F|J|K, Charter=D|B, Guild Hall=F, Head Office=F|G, Showroom=N" --n 12 --anneal 0,250,0.25,60,5000 --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4" --anneal-update "rule=2,explore=1,new_n=200,new_w=0.5" --anneal-add "Sketch Studio=J|K|L, Fixer=K|L" --games %G% --out %OUT%
if errorlevel 1 goto failed
call report_v7rebal.bat nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
