@echo off
rem Public spaces with Recall abilities (Dec 21): does adding them change v7 too much? Two runs on the same seeds:
rem
rem   base      v7 final as it is
rem   recall4   v7 final with Josh's four Recall spaces:
rem               Smallholding B    A[$2 -> 1 Red]                 R[1 Red]
rem               Grain Cart B      A[1 Red $2 -> 1 Green]         R[1 Green]
rem               Assayer's Yard E  A[1 Green $10 -> 1 White]      R[star 1]
rem               Back Room Deal B  A[$3 -> track up 2 (1x)]       R[track up 1]   (2 spots: a token on each pays both)
rem
rem At your Recall, every space with your token fires its Recall ability. These are plain gains, so they fire on
rem their own before you order your other Recall abilities.
rem
rem Bots: mcts:6000:2:own:fergk (the tune's bots), 4 players, seeds 0 to N-1.
rem Needs the Rust engine, version 25 (run build_rust.bat first). Stop the tune while this runs: both use every core.
rem
rem   run_exp_spacerecall.bat         500 games each (about 3.5-4 hours in all at 11 workers)
rem   run_exp_spacerecall.bat 1000    1000 games each
rem
rem Results go to results\spacerecall_4p_<games>\: close.txt (how close the finishes are, and whether players with
rem 40%+ of their points outside franchising win their share), report.txt (side by side, then the paired change),
rem mix.txt (where points come from), spaces.txt (tokens per game on each space, Assayer's Yard stars, points by
rem source) and cardcompare.txt (card win rates in each run).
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
if "%G%"=="" set "G=500"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\spacerecall_4p_%G%"
if not exist %OUT% mkdir %OUT%

echo %date% %time%  v7 final, %G% games, into %OUT%\base
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --games %G% --out %OUT%\base
if errorlevel 1 goto failed
echo %date% %time%  v7 final with the four Recall spaces, %G% games, into %OUT%\recall4
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "card_tunings=Smallholding=B, Grain Cart=B, Assayer's Yard=E, Back Room Deal=B" --games %G% --out %OUT%\recall4
if errorlevel 1 goto failed
set "RUNS=%OUT%\base %OUT%\recall4"
python -m auction_engine.closereport %RUNS% > %OUT%\close.txt 2>&1
python -m auction_engine.expreport %RUNS% > %OUT%\report.txt 2>&1
python -m auction_engine.mixreport %RUNS% > %OUT%\mix.txt 2>&1
python -m auction_engine.spacereport %RUNS% > %OUT%\spaces.txt 2>&1
python -m auction_engine.cardcompare %RUNS% > %OUT%\cardcompare.txt 2>&1
type %OUT%\close.txt
type %OUT%\spaces.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
