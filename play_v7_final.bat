@echo off
rem Venture Capital v7: play one game in this window, you (P0) against three search bots.
rem Rules: v7 (preset v7: franchise Blocks of up to 2 tier I, 1 tier II, 1 tier III cards of one type, Admins wild,
rem tier 3 star x0.7). Cards: the new v7 of Dec 26 (card_options_v7b.json, the Kept rows: sweep 4 and the battery's
rem alternates with Shadow Broker B). Public spaces have Recalls: at your Recall, each space with your token pays.
rem Bots: mcts:6000:2:own:fergk, the bots of the week-long tune (Block-aware playouts, Dec 21). The text game runs on
rem the Python engine, so each bot move takes a few seconds (about 4 s in Claude's container; a game has ~350 bot
rem moves, so expect 15-25 minutes of bot thinking per game). Set BOT below to mcts:1000:2:own:fergk for ~1 s moves.
rem Every game with a human seat is saved to the played_games folder (a transcript as you play, the full log at
rem the end). Answer each prompt with the number of your choice.
rem
rem   play_v7_final.bat                       new random game, 4 players
rem   play_v7_final.bat --seed 42             replay the deal with seed 42
rem   play_v7_final.bat --players 3           you and two bots (seats start with $6 / $7 / $8)
rem   play_v7_final.bat --players 2           you and one bot, engine 2p rules (second seat $8, 2 stars, track +1)
rem   play_v7_final.bat --players 2 --set "tokens_per_player=7" --set "seat_money=2:0/1 3:0/1/2" --set "seat_points=" --set "seat_track="
rem                                           you and one bot with the TTS v7 2-player rules (7 tokens, second seat $7)
rem   play_v7_final.bat --agents human,human,mcts:6000:2:own:fergk,mcts:6000:2:own:fergk     two people, hot seat
rem No Rust build needed.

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
set "BOT=mcts:6000:2:own:fergk"
set "SEED=%RANDOM%"
python -m auction_engine.play --seed %SEED% --preset v7 --agents human,%BOT%,%BOT%,%BOT% %*
pause
