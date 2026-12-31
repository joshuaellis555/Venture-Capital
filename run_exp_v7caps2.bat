@echo off
rem Caps battery, part 2 (Dec 31): the capped arm with every incorporation star scaled down (config
rem franchise_points_mult), to bring the incorporation / in-game split back toward the final set's ~55/45
rem (capped was 62/38). Same seeds and folder as run_exp_v7caps.bat; start it after that one has finished.
rem   capped_f85   capped, incorporation points x0.85
rem   capped_f75   capped, incorporation points x0.75
rem (Points become fractional; if one of these looks right, it gets turned into star changes on the cards.)
rem
rem Usage: run_exp_v7caps2.bat [games per run, default 1000]. 11 workers (set VC_WORKERS to change). Results in
rem results\v7caps_4p_<games>; report_v7caps.bat writes the reports for every arm that is there.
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

echo %date% %time%  capped_f85: capped, incorporation x0.85, %G% games, into %OUT%\capped_f85
python -m auction_engine.overnight %BOTS% --set "franchise_points_mult=0.85" --set "card_tunings=%CARDS%, %CAPS%" --games %G% --out %OUT%\capped_f85
if errorlevel 1 goto failed

echo %date% %time%  capped_f75: capped, incorporation x0.75, %G% games, into %OUT%\capped_f75
python -m auction_engine.overnight %BOTS% --set "franchise_points_mult=0.75" --set "card_tunings=%CARDS%, %CAPS%" --games %G% --out %OUT%\capped_f75
if errorlevel 1 goto failed
call report_v7caps.bat %G% nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
