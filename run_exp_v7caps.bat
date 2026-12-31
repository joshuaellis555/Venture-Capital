@echo off
rem Caps battery (Dec 30): the solo ceiling test's caps and limits, tested in 4-player games against the current
rem final set (sweep 5 picks + 20 more +1 star + Assayer's Yard H + Kiln I), pick_stops5 Recall rules, two paired
rem runs on the same seeds:
rem   base     the final set as it is
rem   capped   the final set with
rem              Wholesaler Q   at most 6 Red, 4 Green or 2 White per visit
rem              Civic Fund L   every conversion (3x) per visit
rem              Crucible O     Action $2 -> 1 Green (3x)
rem              Lobbying Firm G  Recall 4 Red $4 -> 1 White *2 (1x)
rem              Smelter L (3x), Mill Trust I (2x), Textile Mill K (3x), Smelting Trust N (2x),
rem              Curio Shop K (2x), Refinery N (2x), Museum M (White -> *8 (2x))
rem   civicK   capped, but Civic Fund K: only White is capped (3x); $, Red and Green as many times as you can pay
rem   spaces   the final set with only Wholesaler Q and Civic Fund L (no card changes)
rem
rem A smoke test with weak bots (60 games each) had space points per player 16.7 base, 8.4 capped, 11.7 civicK,
rem 8.8 spaces, and in-game points of winners down about 15.
rem Needs engine 30: run build_rust.bat first (an older build stops with a message).
rem Usage: run_exp_v7caps.bat [games per run, default 1000]. 11 workers (set VC_WORKERS to change). Results in
rem results\v7caps_4p_<games>; report_v7caps.bat writes the reports. A stopped run picks up where it left off.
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
if "%G%"=="" set "G=1000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "OUT=results\v7caps_4p_%G%"
if not exist %OUT% mkdir %OUT%
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "BOTS=--engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "random_starters=0" --set "recall_pick=true" --set "recall_stops=5""
set "CARDS=Agri Combine=O, Assay Office=G, Assayer's Yard=H, Back Room Deal=E, Brewery=N, Broker's Desk=B, Business Meeting=B, Catalog House=D, Central Bank=I, Consultancy=J, Curio Shop=I, Estate Farm=L, Farm Co-op=H, Fence=H, Fixer=C, Floor Exchange=G, Gallery=D, Interest Office=G, Investment House=F, Kiln=I, Lobbying Firm=D, Messenger=I, Museum=G, Pawnbroker=G, Referral=F, Runner=H, Salon=I, Savings & Loan=G, Sketch Studio=F, Stock Exchange=S, Talent Admin=L, Trading Company=L, Trust Company=I"
set "CAPS=Wholesaler=Q, Civic Fund=L, Crucible=O, Lobbying Firm=G, Smelter=L, Mill Trust=I, Textile Mill=K, Smelting Trust=N, Curio Shop=K, Refinery=N, Museum=M"

echo %date% %time%  base: the final set, %G% games, into %OUT%\base
python -m auction_engine.overnight %BOTS% --set "card_tunings=%CARDS%" --games %G% --out %OUT%\base
if errorlevel 1 goto failed

echo %date% %time%  capped: the final set with the caps and limits, %G% games, into %OUT%\capped
python -m auction_engine.overnight %BOTS% --set "card_tunings=%CARDS%, %CAPS%" --games %G% --out %OUT%\capped
if errorlevel 1 goto failed

echo %date% %time%  civicK: capped with Civic Fund K, %G% games, into %OUT%\civicK
python -m auction_engine.overnight %BOTS% --set "card_tunings=%CARDS%, %CAPS%, Civic Fund=K" --games %G% --out %OUT%\civicK
if errorlevel 1 goto failed

echo %date% %time%  spaces: the final set with Wholesaler Q and Civic Fund L only, %G% games, into %OUT%\spaces
python -m auction_engine.overnight %BOTS% --set "card_tunings=%CARDS%, Wholesaler=Q, Civic Fund=L" --games %G% --out %OUT%\spaces
if errorlevel 1 goto failed
call report_v7caps.bat %G% nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
