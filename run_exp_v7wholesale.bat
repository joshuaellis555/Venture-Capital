@echo off
rem v7 Wholesaler sweep (Dec 30): an annealing sweep of the Wholesaler and three cards on the final set Josh picked
rem after sweep 5, under the pick_stops5 Recall rules. Bots, scoring and anneal settings are the same as sweep 5.
rem
rem Final set (33 changes from the card file defaults): sweep 5's picks, star +1 on 20 more businesses for the
rem ability-heavy target, Assayer's Yard H and Kiln I. Spaces are judged on closeness and strategy balance only.
rem
rem Start (current best) and alternates:
rem   Wholesaler     G  | sell 6 / 5 / any / 4 / 3 of one kind at Red $2: G H I J K
rem                       the same at Red $3: L M N O P (Green $5, White $20 in all)
rem   Kiln           I  | E (Recall 1 Green $7 instead of $9)
rem   Shadow Broker  B  | C, D (B at star 3), E (B at $9)
rem   Scout          D  | E ($4 star 2), G ($3 star 1)
rem Each game puts 3 of the 4 on an alternate; the rest play their current best.
rem Usage: run_exp_v7wholesale.bat [games]   (default 4000; stop it any time, run it again to resume or extend)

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
if "%G%"=="" set "G=4000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7wholesale_4p"

echo %date% %time%  v7 Wholesaler sweep, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set "num_players=4" --set "random_starters=0" --set "recall_pick=true" --set "recall_stops=5" --set "card_tunings=Agri Combine=O, Assay Office=G, Assayer's Yard=H, Back Room Deal=E, Brewery=N, Broker's Desk=B, Business Meeting=B, Catalog House=D, Central Bank=I, Consultancy=J, Curio Shop=I, Estate Farm=L, Farm Co-op=H, Fence=H, Fixer=C, Floor Exchange=G, Gallery=D, Interest Office=G, Investment House=F, Kiln=I, Lobbying Firm=D, Messenger=I, Museum=G, Pawnbroker=G, Referral=F, Runner=H, Salon=I, Savings & Loan=G, Sketch Studio=F, Stock Exchange=S, Talent Admin=L, Trading Company=L, Trust Company=I" --changes "Wholesaler=H|I|J|K|L|M|N|O|P, Kiln=E, Shadow Broker=C|D|E, Scout=E|G" --n 3 --anneal 0,250,0.25,60,5000 --anneal-score "close=0.5,style=0.5,noise=1,gain_t=2,cut=0.4" --anneal-update "rule=2,explore=1,new_n=200,new_w=0.5" --games %G% --out %OUT%
if errorlevel 1 goto failed
call report_v7wholesale.bat nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
