@echo off
rem Bot strength check (Dec 20), before the week-long tune: are deeper bots stronger than the 6000-iteration bots
rem (mcts:6000:2:own:ferg) every sweep so far used? Each battery seats two candidate bots and two base bots at every
rem 4-player v7 table (seat order cycled), so the candidates play the base bots directly.
rem
rem   deep18k_h2   candidate mcts:18000:2:own:ferg   (3x the search, same 2-round rollouts)
rem   deep18k_h3   candidate mcts:18000:3:own:ferg   (3x the search, 3-round rollouts)
rem
rem   run_exp_botcheck.bat         250 games each (about 3 hours at 11 workers)
rem   run_exp_botcheck.bat 150     150 games each
rem
rem Results go to results\botcheck_4p\: botcheck.txt has each bot's win rate (even = 25%), score vs the table and
rem seconds per game. A candidate is worth using only if it wins clearly more than 25% (about 2 SE, roughly 28%+
rem at 250 games) and the slowdown is affordable. Needs the Rust engine, version 22 (run build_rust.bat first).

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

call :one 18000:2 deep18k_h2
call :one 18000:3 deep18k_h3
python -m auction_engine.botcheck %OUT%\deep18k_h2 %OUT%\deep18k_h3 > %OUT%\botcheck.txt 2>&1
type %OUT%\botcheck.txt
echo %date% %time%  all done
pause
exit /b 0

:one
set "CAND=mcts:%1:own:ferg"
echo %date% %time%  %CAND% vs %BASE%, %G% games into %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v7 --mode mix --agents %CAND%,%BASE%,%CAND%,%BASE% --workers %W% --set num_players=4 --set "random_starters=0" --games %G% --out %OUT%\%2
exit /b 0
