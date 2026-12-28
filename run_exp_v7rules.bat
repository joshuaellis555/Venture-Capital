@echo off
rem Rules battery after sweep 5 (Dec 28): two rule ideas of Josh's, tested on sweep 5's final cards under the
rem pick_stops5 Recall rules, four paired runs on the same seeds:
rem   base    sweep 5's final cards, rules as now
rem   ret     $1 for every stake token that comes back to your supply (a losing bidder's tokens on a bought card,
rem           tokens home from an incorporated card, return effects, tokens the Antitrust Court frees; Recall and
rem           paying with tokens already give $1, moves don't count), with Errand Office D ("return one of your
rem           tokens from any card, $1", was $2) and Management Co. / Middleman G ("return one of your tokens from
rem           any card", was $1)
rem   stay5   at Recall: move your Investments Track marker to 0, to 5, or stay where it is if it's below 5
rem   both    ret and stay5 together
rem
rem The cards are read once from results\v7sweep5_4p (its base cards with each swept card at the version its last
rem batch used) and saved in the output folder as cards.txt, so a restart plays the same cards. Let sweep 5 finish
rem (or stop it where you want it) before starting this. Delete cards.txt to read them again.
rem
rem Usage: run_exp_v7rules.bat [games per run, default 1000]. 11 workers (set VC_WORKERS to change). Results in
rem results\v7rules_4p_<games>; report_v7rules.bat writes the reports. A stopped run picks up where it left off.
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
if "%G%"=="" set "G=1000"
python -c "from auction_engine.overnight import check_rust; check_rust()"
if errorlevel 1 (
  echo Run build_rust.bat first, then start this again.
  pause
  exit /b 1
)
set "SWEEP=results\v7sweep5_4p"
set "OUT=results\v7rules_4p_%G%"
if not exist %OUT% mkdir %OUT%
if exist %OUT%\cards.txt goto havecards
if not exist %SWEEP%\anneal.json (
  echo %SWEEP%\anneal.json isn't there: sweep 5's results are needed for the cards.
  pause
  exit /b 1
)
python -m auction_engine.sweepbest %SWEEP% > %OUT%\cards.txt
if errorlevel 1 goto failed
:havecards
set /p CARDS=<%OUT%\cards.txt
echo Cards: %CARDS%
set "W=11"
if defined VC_WORKERS set "W=%VC_WORKERS%"
set "BOTS=--engine rust --preset v7 --mode all --iters 6000 --horizon 2 --reuse own --flags fergk --workers %W% --set num_players=4 --set "random_starters=0" --set "recall_pick=true" --set "recall_stops=5""
set "RET=Errand Office=D, Middleman=G"

echo %date% %time%  base: sweep 5's final cards, %G% games, into %OUT%\base
python -m auction_engine.overnight %BOTS% --set "card_tunings=%CARDS%" --games %G% --out %OUT%\base
if errorlevel 1 goto failed

echo %date% %time%  ret: $1 per returned token, %G% games, into %OUT%\ret
python -m auction_engine.overnight %BOTS% --set "return_pay=true" --set "card_tunings=%CARDS%, %RET%" --games %G% --out %OUT%\ret
if errorlevel 1 goto failed

echo %date% %time%  stay5: stay on your track space at Recall if below 5, %G% games, into %OUT%\stay5
python -m auction_engine.overnight %BOTS% --set "recall_stay_below=5" --set "card_tunings=%CARDS%" --games %G% --out %OUT%\stay5
if errorlevel 1 goto failed

echo %date% %time%  both rules, %G% games, into %OUT%\both
python -m auction_engine.overnight %BOTS% --set "return_pay=true" --set "recall_stay_below=5" --set "card_tunings=%CARDS%, %RET%" --games %G% --out %OUT%\both
if errorlevel 1 goto failed
call report_v7rules.bat %G% nopause
echo %date% %time%  all done
pause
exit /b 0

:failed
echo RUN FAILED: see the lines above.
pause
exit /b 1
