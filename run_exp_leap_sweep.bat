@echo off
rem Card sweep on the leap_s5 center (Dec 16). Every game plays leap_s5 (Civic Fund 1 White -> 5, Assayer's Yard
rem 1 Green $10, White sells for $20 at the Wholesaler and Department Store, Steady growth, start track 5) and
rem turns on 8 of these 16 card changes at random, so each change is on in about half the games:
rem
rem   too strong:  Messenger 4 -> 3 points        Ticker Office $2 -> $3      Kiln 4 -> 3 points
rem                Refinery $7 -> $8              Brewery $7 -> $8            Estate Farm $8 -> $9
rem                Middleman $3 -> $4
rem   too weak:    Department Store $6 -> $5      Trading Company 12 -> 13    General Store 2 -> 3 points
rem                Museum $11 -> $10              Salon $7 -> $6              Curio Shop 3 -> 4 points
rem                Investment House $6 -> $5      Corner Shop 2 -> 3 points   Crucible 1 -> 2 points
rem
rem Bots: mcts:6000:2:own:ferg. The plain leap_s5 run (results\leap_4p_1000\leap_s5) is the no-change reference.
rem
rem Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_exp_leap_sweep.bat           4 players, 1500 games
rem   run_exp_leap_sweep.bat 4 1000    4 players, 1000 games
rem
rem Results go to results\leap_sweep_<players>p_<games>\, and the per-change comparison is printed and saved to
rem sweepreport.txt there. A stopped run picks up where it left off when started again with the same arguments.
rem It runs 11 games at once (set VC_WORKERS to change that, for example set VC_WORKERS=6 next to another battery).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v6c13_dec15.json"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "N=%~1"
if "%N%"=="" set "N=4"
set "G=%~2"
if "%G%"=="" set "G=1500"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\leap_sweep_%N%p_%G%"
echo %date% %time%  %N% players, %G% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=%N% --set "place_track=0" --set "start_track=5" --set "card_tunings=Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F, Surplus sale=B, Processing deal=B, Steady growth=B" --changes "Messenger=D, Ticker Office=H, Kiln=G, Refinery=E, Brewery=G, Estate Farm=I, Middleman=D, Department Store=G, Trading Company=H, General Store=B, Museum=G, Salon=D, Curio Shop=F, Corner Shop=F, Crucible=I, Investment House=C" --n 8 --games %G% --out %OUT%
if errorlevel 1 goto failed
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.sweepreport %OUT% > %OUT%\sweepreport.txt 2>&1
type %OUT%\sweepreport.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
