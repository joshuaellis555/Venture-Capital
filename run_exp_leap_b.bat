@echo off
rem leap_s5b (Dec 16): the leap_s5 center with the card changes picked from the leap_s5 sweep, then a small sweep
rem on top of it.
rem
rem   leap_s5b  leap_s5 plus:  Messenger 4 -> 3 points       Ticker Office $2 -> $3     Refinery $7 -> $9
rem                            Estate Farm $8 -> $9           Investment House $6 -> $5  Trading Company 12 -> 13
rem                            General Store 2 -> 3 points    Museum $11 -> $10          Salon $7 -> $6
rem                            Curio Shop 3 -> 4 points
rem             (Brewery, Corner Shop, Crucible, Kiln, Middleman and Department Store stay as in leap_s5)
rem   sweep     every game plays leap_s5b and turns on 1 of these: Kiln (4 -> 3 points, or $5 -> $6) or
rem             Middleman 3 -> 4 points
rem
rem leap_s5b plays the same seeds as results\leap_4p_1000\leap_s5, so the report pairs them game for game when that
rem folder is there (base and leap_s5 are not played again).
rem
rem Bots: mcts:6000:2:own:ferg. Needs the Rust engine, version 16: run build_rust.bat first.
rem
rem   run_exp_leap_b.bat              4 players, 1000 games of leap_s5b, then 1500 sweep games
rem   run_exp_leap_b.bat 1000 0       leap_s5b only
rem   run_exp_leap_b.bat 0 1500       the sweep only
rem
rem Results: results\leap_4p_<games>\leap_s5b\ (report_b.txt and cardcompare_b.txt next to it) and
rem results\leap_b_sweep_4p_<games>\ (sweepreport.txt). A stopped run picks up where it left off when started
rem again with the same arguments. It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v6c13_dec15.json"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=1000"
set "GS=%~2"
if "%GS%"=="" set "GS=1500"
set "N=4"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "TUNE=card_tunings=Civic Fund=G, Assayer's Yard=D, Wholesaler=F, Department Store=F, Surplus sale=B, Processing deal=B, Steady growth=B, Messenger=D, Ticker Office=H, Refinery=F, Estate Farm=I, Investment House=C, Trading Company=H, General Store=B, Museum=G, Salon=D, Curio Shop=F"

if "%G%"=="0" goto sweep
set "OUT=results\leap_%N%p_%G%"
echo %date% %time%  leap_s5b, %N% players, %G% games, into %OUT%\leap_s5b
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=%N% --set "place_track=0" --set "start_track=5" --set "%TUNE%" --games %G% --out %OUT%\leap_s5b
if errorlevel 1 goto failed
python -m auction_engine.seatreport %OUT%\leap_s5b > %OUT%\leap_s5b\seats.txt 2>&1
set "CMP=%OUT%\leap_s5b"
if exist %OUT%\leap_s5\games.jsonl set "CMP=%OUT%\leap_s5 %CMP%"
if exist %OUT%\base\games.jsonl set "CMP=%OUT%\base %CMP%"
python -m auction_engine.expreport %CMP% > %OUT%\report_b.txt 2>&1
python -m auction_engine.cardcompare %CMP% > %OUT%\cardcompare_b.txt 2>&1
type %OUT%\report_b.txt

:sweep
if "%GS%"=="0" goto done
set "OUT=results\leap_b_sweep_%N%p_%GS%"
echo %date% %time%  sweep on leap_s5b, %N% players, %GS% games, into %OUT%
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --set num_players=%N% --set "place_track=0" --set "start_track=5" --set "%TUNE%" --changes "Kiln=G|H, Middleman=A" --n 1 --games %GS% --out %OUT%
if errorlevel 1 goto failed
python -m auction_engine.seatreport %OUT% > %OUT%\seats.txt 2>&1
python -m auction_engine.sweepreport %OUT% > %OUT%\sweepreport.txt 2>&1
type %OUT%\sweepreport.txt

:done
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
