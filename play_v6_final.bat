@echo off
rem Venture Capital v6 final: play one game in this window, you (P0) against three search bots.
rem Rules: v6 final (preset v6). Cards: the final set (card_options_v6c13.json, Card Options sheet revision 721).
rem Every game with a human seat is saved to the played_games folder (a transcript as you play, the full log at
rem the end). Answer each prompt with the number of your choice.
rem
rem   play_v6_final.bat                                                  new random game, 4 players
rem   play_v6_final.bat --seed 42                                        replay the deal with seed 42
rem   play_v6_final.bat --players 2                                      you and one bot
rem   play_v6_final.bat --players 3                                      you and two bots
rem   play_v6_final.bat --agents human,human,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg         two people, hot seat
rem   play_v6_final.bat --agents human,mcts:3000:2:own:ferg,mcts:3000:2:own:ferg,mcts:3000:2:own:ferg   stronger bots
rem
rem With 2 players the second seat starts with $8, 2 stars and on track space 3; with 3 players the seats start
rem with $6 / $7 / $8. The bots search 1,000 steps per move (about a second each). The balance runs used
rem mcts:3000:2:own:ferg (normal) and mcts:6000:2:own:ferg (strong, several seconds per move).
rem No Rust build needed: the text game runs on the Python engine.

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
set "SEED=%RANDOM%"
python -m auction_engine.play --seed %SEED% --preset v6 --agents human,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg,mcts:1000:2:own:ferg %*
pause
