@echo off
rem v7 balance-and-closeness tune (Dec 20): a week-long run that nudges every card's cost and star value at random
rem in every game and moves each card's center toward balance and closer finishes (auction_engine\tune.py).
rem
rem Starts from v7 final (preset v7, card_options_v7b.json). All 51 business cards and 12 starting cards are tuned:
rem   - every game plays each card at its center plus a random -1 / 0 / +1 on cost and on star value (starting cards:
rem     star value only); seats 2-4 get a random -1 / 0 / +1 on starting money around their own center
rem   - the random nudges measure, per tier, how much a card's win rate moves per star and per $1, and per card, how
rem     each step changes last / winner (closeness)
rem   - every 500 games, each card with 100+ (effective) buys may move its center one step (star or cost) if that
rem     scores better on:  distance from par  -  0.5 x closeness gain   (each in its typical size, so closeness
rem     counts half as much as balance). Inside 1.5 points of par a move must not leave that band; a card that
rem     moved sits out the next 2 batches; centers stay within 2 star and $2 of the printed card
rem   - old games count less: a game's weight halves every 5000 games played after it
rem   - strategy balance (Dec 21, Josh): players who score 40%+ of their points outside franchising (Recall and End
rem     points) should win as often as the rest. Each card's effect on that gap per step is measured like closeness,
rem     and J also subtracts 0.5 x (how far the step brings the gap toward 0) / its typical size (style=0.5,
rem     style_cut=0.4 in the --tune line)
rem   - effect levers (Dec 21, Josh): cards whose conversions make stars (Gallery, Museum, Salon, Curio Shop, Studio, ...)
rem     also get a random -1 / 0 / +1 on the stars each conversion makes, and the five baseline public spaces one
rem     lever each: Civic Fund's stars per White, the Wholesaler's $ per White ($2 a step), and the $ price of
rem     Smallholding, Grain Cart and Assayer's Yard. A card's lever moves like its stars (balance first); a space's
rem     lever moves only for closeness and strategy balance. Limits: 2 steps either way (levers=1, lim_lever=2)
rem   - noise gates (Dec 21, after the first night moved 60 of 68 cards in 1000 games, mostly on noise): a card's
rem     distance from par counts less 1 SE (noise=1), so a card within its SE of par is treated as on par; and a
rem     closeness or strategy effect counts only past 2 SEs (gain_t=2). A run started before these resumes with them
rem     on (its games keep what they played; tune.json's early moves are re-chosen under the new rule)
rem
rem Bots (Dec 20, Josh): mcts:8000:3:own:fergk = horizon 3, a modest search bump (6000 -> 8000), and Block-aware
rem playouts (flag k). About 2.8x the time per game of the sweeps' mcts:6000:2:own:ferg (Claude's container), so
rem roughly 150-170 games an hour at 11 workers, about 27,000 a week. Change ITERS, HORIZON or FLAGS below if the
rem bot checks (run_exp_botcheck2.bat, run_exp_botcheck3.bat) say otherwise; a run must keep one setting
rem throughout (start a new OUT folder to change it). Needs the Rust engine, version 24 (run build_rust.bat first).
rem
rem   run_exp_v7tune.bat           100000 games (more than a week; stop it with Ctrl+C whenever you like)
rem
rem Results go to results\v7tune_4p\. report_v7tune.bat writes tune.txt at any time (the run can keep going):
rem closeness and balance by phase, the slopes, every card's center and numbers, the seats, and the card list the
rem centers make (as card_adjust text and as sheet changes). Started again, it picks up where it left off with the
rem same choices. It runs 11 games at once (set VC_WORKERS to change that).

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
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "ITERS=8000"
set "HORIZON=3"
set "FLAGS=fergk"
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\v7tune_4p"

echo %date% %time%  v7 balance-and-closeness tune into %OUT% (bots mcts:%ITERS%:%HORIZON%:own:%FLAGS%)
python -m auction_engine.overnight --engine rust --preset v7 --mode all --iters %ITERS% --horizon %HORIZON% --reuse own --flags %FLAGS% --workers %W% --set num_players=4 --set "random_starters=0.25" --tune "batch=500,half=5000,close=0.5,band=1.5,margin=0.25,min_n=100,lim_pts=2,lim_cost=2,cooldown=2,seats=1,style=0.5,style_cut=0.4,levers=1,lim_lever=2,noise=1,gain_t=2" --games 100000 --out %OUT%
if errorlevel 1 goto failed
python -m auction_engine.tunereport %OUT% > %OUT%\tune.txt 2>&1
type %OUT%\tune.txt
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
