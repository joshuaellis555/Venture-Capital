@echo off
rem v7 battery (Dec 25): the end of version sweep round 4. Three runs on the same seeds:
rem
rem   v7final   v7 final as of Dec 20 (before the sweep): the v7 cards, and the public spaces without Recall
rem             (Smallholding A, Grain Cart A, Assayer's Yard D, Back Room Deal A, Wholesaler F, Civic Fund G)
rem             (pinned since Dec 26, when the card file's Kept rows became the new v7 = the alts run with
rem             Shadow Broker B)
rem   sweep     each card at sweep 4's best (the choice before game 22,000) and Josh's settled spaces:
rem             Smallholding B, Grain Cart C, Assayer's Yard F, Back Room Deal B, Wholesaler G, Civic Fund J
rem   alts      sweep, with 7 cards on the alternate nearest par on both the whole-run and recent numbers
rem             (150+ games): Textile Mill H, Holding Company K, Shadow Broker C, Cannery I, Messenger F,
rem             Runner F, Estate Farm I
rem
rem Bots: mcts:6000:2:own:fergk (the sweep's bots), 4 players, seeds 0 to N-1, no random starter keeps.
rem Needs the Rust engine, version 25 (build_rust.bat). Stop the sweep first: both use every core.
rem
rem   run_exp_v7battery.bat          2000 games each (about 22 hours in all at 11 workers)
rem   run_exp_v7battery.bat 1000     1000 games each
rem
rem Results go to results\v7battery_4p_<games>\: close.txt (how close the finishes are), balance.txt (how evenly
rem the cards win: spread of win rates from par, and the part noise doesn't explain), report.txt (side by side,
rem then the paired change from v7final), cardcompare.txt (each card's win rate in each run), spaces.txt, mix.txt
rem and seats.txt. report_v7battery.bat writes them from the games so far, any time.
rem A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that).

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
if "%G%"=="" set "G=2000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7battery_4p_%G%"
if not exist %OUT% mkdir %OUT%

echo %date% %time%  v7 final, %G% games, into %OUT%\v7final
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "card_tunings=Assay Office=D, Assayer's Yard=D, Back Room Deal=A, Brewery=D, Cannery=E, Civic Fund=G, Clearing House=B, Crucible=J, Errand Office=B, Gallery=F, Glassworks=C, Grain Cart=A, Grange=B, Head Office=F, Holding Company=H, Investment House=D, Lobbying Firm=A, Market Garden=A, Messenger=D, Refinery=I, Runner=B, Savings & Loan=C, Showroom=J, Sketch Studio=C, Smallholding=A, Smelting Trust=K, Talent Admin=I, Textile Mill=A, Ticker Office=H, Trading Company=O, Wholesaler=F" --games %G% --out %OUT%\v7final
if errorlevel 1 goto failed
echo %date% %time%  sweep bests and settled spaces, %G% games, into %OUT%\sweep
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=E, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=J, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=E, Refinery=L, Savings & Loan=F, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=G, Ticker Office=J, Trading Company=M, Wholesaler=G" --games %G% --out %OUT%\sweep
if errorlevel 1 goto failed
echo %date% %time%  sweep with 7 alternates nearer par, %G% games, into %OUT%\alts
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Cannery=I, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=I, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=K, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=F, Refinery=L, Runner=F, Savings & Loan=F, Shadow Broker=C, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=H, Ticker Office=J, Trading Company=M, Wholesaler=G" --games %G% --out %OUT%\alts
if errorlevel 1 goto failed
call report_v7battery.bat %G% nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
