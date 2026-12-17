@echo off
rem Leave-out sweep on the v6 final (Dec 17): what each card's absence does to the game's balance.
rem
rem Every game leaves 4 of the 60 business and starting cards out, chosen at random (at most one starting card,
rem so at most one random seat is dealt 2 starting cards instead of 3). The rest of each left-out card's type get
rem their points scaled up so the type keeps its franchise value: x (type's total points x franchise rate) / (the same
rem without the left-out card), with franchise rates from the baseline v6 final games below.
rem dropreport fits every card at once: each card's effect is "this card out minus this card in".
rem
rem Baseline (franchise rates; read only, not replayed): results\leap_4p_1000\leap_s5b and
rem results\v6final_4p_1000. At least one of them must be there.
rem
rem Bots: mcts:6000:2:own:ferg, 4 players, seeds 0 to N-1. About 24 hours for 10800 games with 11 workers
rem (about 88 s a game each): each business card is out in about 780 games, each starting card in about 460.
rem
rem Needs the Rust engine, version 17: run build_rust.bat first (this sweep's changes are new in 17).
rem
rem   run_exp_dropout.bat              10800 games
rem   run_exp_dropout.bat 5400         fewer games
rem
rem Results go to results\dropout_v6_4p\: report.txt (dropreport) and the usual run files. A stopped run picks up
rem where it left off when started again (keep the same number of games). To see results part way, in another
rem window: python -m auction_engine.dropreport results\dropout_v6_4p
rem It runs 11 games at once (set VC_WORKERS to change that).

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "G=%~1"
if "%G%"=="" set "G=10800"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"

set "OUT=results\dropout_v6_4p"
set "BASE=results\leap_4p_1000\leap_s5b,results\v6final_4p_1000"
echo %date% %time%  leave-out sweep, %G% games, 4 cards out per game, into %OUT%
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters 6000 --reuse own --flags ferg --workers %W% --games %G% --drop 4 --drop-base "%BASE%" --out %OUT%
if errorlevel 1 goto failed
python -m auction_engine.dropreport %OUT% > %OUT%\report.txt 2>&1
type %OUT%\report.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
