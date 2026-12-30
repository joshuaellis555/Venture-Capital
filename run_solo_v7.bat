@echo off
rem Solo ceiling test (Dec 30, Josh): one player, only the public spaces, starting with one card, no buying, no
rem events, 22 rounds, pick_stops5 Recall rules, the final card set after sweep 5. The Rust engine searches each game
rem for the highest final score (nested rollout policy adaptation, level 3 x 60, 4 restarts). Every business card
rem (T1-T3) and starting card is tested from round 1, and each business card also from its median buy round in
rem sweep 5's games (results\v7sweep5_4p\games.jsonl, if it's there). Lift = best score less the no-card baseline.
rem
rem Usage: run_solo_v7.bat                     every card (a test already done is skipped, so it resumes)
rem        run_solo_v7.bat "Kiln, Fence"       only these cards (file names)
rem Pairs and reruns: python -m auction_engine.solo --out results\solo_v7 --pairs "Kiln+Fence" (same --set lines),
rem   or add --redo with --cards to search those cards again with new seeds (the best game is kept).
rem Needs build_rust_solo.bat once first (it leaves the engine a running sweep uses alone).
rem Results: results\solo_v7\solo.txt (ranking), solo_lines.txt (each best game round by round), solo.jsonl.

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
python -c "from auction_engine.solo import solo_binary; solo_binary()"
if errorlevel 1 (
  echo Run build_rust_solo.bat first, then start this again.
  pause
  exit /b 1
)
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "OUT=results\solo_v7"
set "GAMES="
if exist results\v7sweep5_4p\games.jsonl set "GAMES=--from-games results\v7sweep5_4p\games.jsonl"
set "ONLY="
if not "%~1"=="" set "ONLY=--cards "%~1""

echo %date% %time%  solo ceiling test into %OUT%
python -m auction_engine.solo --out %OUT% --set "recall_pick=true" --set "recall_stops=5" --set "card_tunings=Agri Combine=O, Assay Office=G, Assayer's Yard=H, Back Room Deal=E, Brewery=N, Broker's Desk=B, Business Meeting=B, Catalog House=D, Central Bank=I, Consultancy=J, Curio Shop=I, Estate Farm=L, Farm Co-op=H, Fence=H, Fixer=C, Floor Exchange=G, Gallery=D, Interest Office=G, Investment House=F, Kiln=I, Lobbying Firm=D, Messenger=I, Museum=G, Pawnbroker=G, Referral=F, Runner=H, Salon=I, Savings & Loan=G, Sketch Studio=F, Stock Exchange=S, Talent Admin=L, Trading Company=L, Trust Company=I" --level 3 --iters 60 --restarts 4 --workers %W% %GAMES% %ONLY%
if errorlevel 1 goto failed
echo %date% %time%  all done. Ranking: %OUT%\solo.txt   Best games: %OUT%\solo_lines.txt
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
