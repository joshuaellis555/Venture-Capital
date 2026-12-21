@echo off
rem Bot check, part 3 (Dec 20): Block-aware playouts (MCTS flag k). The playout bot inside the search used to buy and
rem franchise by printed star value and place at random; with k it plays toward v7 franchise Blocks (a card is worth
rem what it adds to the best Block arrangement, Admins wild), places on cards it wants and can win, and keeps a little
rem randomness. Each candidate plays the base bot mcts:6000:2:own:ferg, two of each at every 4-player v7 table:
rem
rem   k6k_h2   mcts:6000:2:own:fergk    (only the new playouts: is k better by itself?)
rem   k8k_h3   mcts:8000:3:own:fergk    (the tune's new bot: k + horizon 3 + 8000 iterations)
rem
rem   run_exp_botcheck3.bat         250 games each (roughly 1.5-2 hours in all at 11 workers; a guess)
rem   run_exp_botcheck3.bat 150     150 games each
rem
rem Results go to results\botcheck_4p\; botcheck.txt is rewritten with every candidate run so far. A candidate is
rem better if it wins clearly more than 25% (about 2 SE, roughly 28%+ at 250 games) or scores clearly above the table.
rem Needs the Rust engine, version 23 (run build_rust.bat first). Run it after the other bot checks, not alongside.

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

call :one 6000:2:own:fergk k6k_h2
call :one 8000:3:own:fergk k8k_h3
set "ALL="
for %%d in (deep18k_h2 deep18k_h3 h3_6k h4_10k k6k_h2 k8k_h3) do if exist "%OUT%\%%d\games.jsonl" call set "ALL=%%ALL%% %OUT%\%%d"
python -m auction_engine.botcheck %ALL% > %OUT%\botcheck.txt 2>&1
type %OUT%\botcheck.txt
echo %date% %time%  all done
pause
exit /b 0

:one
set "CAND=mcts:%1"
echo %date% %time%  %CAND% vs %BASE%, %G% games into %OUT%\%2
python -m auction_engine.overnight --engine rust --preset v7 --mode mix --agents %CAND%,%BASE%,%CAND%,%BASE% --workers %W% --set num_players=4 --set "random_starters=0" --games %G% --out %OUT%\%2
exit /b 0
