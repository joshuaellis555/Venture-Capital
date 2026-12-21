@echo off
rem Bot strength check, part 2 (Dec 20): is the horizon, not the extra search, what makes the bot stronger?
rem Part 1 (run_exp_botcheck.bat) found 18000 iterations at horizon 2 no better than the base bot, while 18000 at
rem horizon 3 led early. This seats mcts:6000:3:own:ferg (base search, 3-round rollouts) against the base bot
rem mcts:6000:2:own:ferg, two of each at every 4-player v7 table, same as part 1.
rem
rem   run_exp_botcheck2.bat         250 games
rem   run_exp_botcheck2.bat 150     150 games
rem
rem Results go to results\botcheck_4p\h3_6k; botcheck.txt is rewritten with all three candidates.
rem Start it after run_exp_botcheck.bat has finished (it uses all 11 workers too).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA=card_options_v7b.json"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=250"
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\botcheck_4p"
set "BASE=mcts:6000:2:own:ferg"
set "CAND=mcts:6000:3:own:ferg"
echo %date% %time%  %CAND% vs %BASE%, %G% games into %OUT%\h3_6k
python -m auction_engine.overnight --engine rust --preset v7 --mode mix --agents %CAND%,%BASE%,%CAND%,%BASE% --workers %W% --set num_players=4 --set "random_starters=0" --games %G% --out %OUT%\h3_6k
python -m auction_engine.botcheck %OUT%\deep18k_h2 %OUT%\deep18k_h3 %OUT%\h3_6k > %OUT%\botcheck.txt 2>&1
type %OUT%\botcheck.txt
echo %date% %time%  all done
pause
