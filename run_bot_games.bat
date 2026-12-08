@echo off
rem Venture Capital v6 final: search bots play each other on the final rules and cards, and the results are
rem summarized by seat. Needs the Rust engine: run build_rust.bat first.
rem
rem   run_bot_games.bat                   4 players, 200 games, normal bots (mcts:3000)
rem   run_bot_games.bat 2 1000            2 players, 1,000 games
rem   run_bot_games.bat 3 500 strong      3 players, 500 games, strong bots (mcts:6000, about twice as slow)
rem
rem Results go to results\v6_<players>p_<games>_<bots>\: games.jsonl (every game, saved as it finishes),
rem summary.json, cards.csv, meta.json and seats.txt. A stopped run picks up where it left off when started again
rem with the same arguments. It uses every CPU core but one.

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "P=%~1"
if "%P%"=="" set "P=4"
set "G=%~2"
if "%G%"=="" set "G=200"
set "BOTS=%~3"
if "%BOTS%"=="" set "BOTS=normal"
set "ITERS=3000"
if /i "%BOTS%"=="strong" set "ITERS=6000"
set "NAME=v6_%P%p_%G%_%BOTS%"

python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
if not exist results mkdir results
echo %date% %time%  starting %NAME%: %P% players, %G% games, mcts:%ITERS%
python -m auction_engine.overnight --engine rust --preset v6 --mode all --iters %ITERS% --reuse own --flags ferg --set num_players=%P% --games %G% --out results\%NAME%
if errorlevel 1 (
  echo RUN FAILED: see the lines above.
  pause
  exit /b 1
)
python -m auction_engine.seatreport results\%NAME% > results\%NAME%\seats.txt 2>&1
type results\%NAME%\seats.txt
echo %date% %time%  finished %NAME%
pause
