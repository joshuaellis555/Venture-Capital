@echo off
rem Recall battery (Dec 27, Josh): four Recall rule tests, each paired game for game with the Dec 26 battery's
rem "alts" run (results\v7battery_4p_2000\alts: the new v7 except Shadow Broker C instead of B, so these runs use
rem Shadow Broker C too and the old run is the baseline; nothing is replayed).
rem
rem   stops5       Recall stops at 0 and 5: at Recall your marker drops to 0 or to 5 (if it is at 5 or more), $1 for
rem                each step it moves. Stock Exchange O: G with "Recall stop at 10" instead of keep up to 7
rem   stops3       the same with stops at 0 and 3 (Stock Exchange O still adds 10)
rem   pick         partial Recall: you choose which cards to take your tokens back from (at least one; all your
rem                tokens on a card go together); only those cards' Recalls fire and pay $1 a token; the rest stay
rem                where they are. The track drops to 0 as usual. Stock Exchange G as in v7
rem   pick_stops5  partial Recall and the 0 / 5 stops together (Stock Exchange O)
rem
rem Bots: mcts:6000:2:own:fergk, 4 players, seeds 0 to N-1, no random starter keeps (as in the Dec 26 battery).
rem Needs the Rust engine, version 26: run build_rust.bat first.
rem
rem   run_exp_v7recall.bat          2000 games each (about 30 hours in all at 11 workers)
rem   run_exp_v7recall.bat 1000     1000 games each (compared with the first 1000 games of alts)
rem
rem Results go to results\v7recall_4p_<games>\: report.txt (side by side, then the paired change from alts),
rem close.txt, balance.txt, cardcompare.txt, recall.txt (how players used the stops and partial Recall), seats.txt.
rem report_v7recall.bat writes them from the games so far, any time. A stopped run picks up where it left off
rem when started again with the same arguments. It runs 11 games at once (set VC_WORKERS to change that).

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
if not exist results\v7battery_4p_2000\alts\games.jsonl (
  echo The baseline results\v7battery_4p_2000\alts isn't here: the Dec 26 battery's alts run is the base.
  echo Copy it into results\v7battery_4p_2000\alts, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7recall_4p_%G%"
if not exist %OUT% mkdir %OUT%
set "BOTS=--engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4"

echo %date% %time%  Recall stops 0 / 5, Stock Exchange stop 10, %G% games, into %OUT%\stops5
python -m auction_engine.overnight %BOTS% --set "recall_stops=5" --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Cannery=I, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=I, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=K, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=F, Refinery=L, Runner=F, Savings & Loan=F, Shadow Broker=C, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=H, Ticker Office=J, Trading Company=M, Wholesaler=G, Stock Exchange=O" --games %G% --out %OUT%\stops5
if errorlevel 1 goto failed

echo %date% %time%  Recall stops 0 / 3, Stock Exchange stop 10, %G% games, into %OUT%\stops3
python -m auction_engine.overnight %BOTS% --set "recall_stops=3" --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Cannery=I, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=I, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=K, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=F, Refinery=L, Runner=F, Savings & Loan=F, Shadow Broker=C, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=H, Ticker Office=J, Trading Company=M, Wholesaler=G, Stock Exchange=O" --games %G% --out %OUT%\stops3
if errorlevel 1 goto failed

echo %date% %time%  partial Recall, %G% games, into %OUT%\pick
python -m auction_engine.overnight %BOTS% --set "recall_pick=true" --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Cannery=I, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=I, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=K, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=F, Refinery=L, Runner=F, Savings & Loan=F, Shadow Broker=C, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=H, Ticker Office=J, Trading Company=M, Wholesaler=G" --games %G% --out %OUT%\pick
if errorlevel 1 goto failed

echo %date% %time%  partial Recall and stops 0 / 5, %G% games, into %OUT%\pick_stops5
python -m auction_engine.overnight %BOTS% --set "recall_pick=true" --set "recall_stops=5" --set "card_tunings=Assay Office=E, Assayer's Yard=F, Back Room Deal=B, Brewery=L, Cannery=I, Civic Fund=J, Clearing House=C, Crucible=D, Errand Office=C, Estate Farm=I, Gallery=G, Glassworks=G, Grain Cart=C, Grange=F, Head Office=B, Holding Company=K, Investment House=E, Lobbying Firm=B, Market Garden=F, Messenger=F, Refinery=L, Runner=F, Savings & Loan=F, Shadow Broker=C, Showroom=M, Sketch Studio=E, Smallholding=B, Smelting Trust=I, Talent Admin=J, Textile Mill=H, Ticker Office=J, Trading Company=M, Wholesaler=G, Stock Exchange=O" --games %G% --out %OUT%\pick_stops5
if errorlevel 1 goto failed
call report_v7recall.bat %G% nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
