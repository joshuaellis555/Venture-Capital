@echo off
rem Venture Capital v7: rebuild the Tabletop Simulator module ("Venture Capital v7") with a balance tune's current
rem card costs and stars and its 4-player seat money (results\v7tune_4p\tune.json from run_exp_v7tune.bat).
rem The tune can keep running while you do this; the module takes the centers of its latest batch.
rem The old save is backed up in the images\backups folder. Cards whose cost or star changed get new images, which
rem stay on this PC until you upload them (Modding > Cloud Manager > Upload all loaded files, save, adopt_tts_v7.bat).
rem Another run folder:   build_tts_v7_tune.bat results\other_run
rem Extra hand changes on top:   build_tts_v7_tune.bat results\v7tune_4p --adjust "Kiln=cost+1 pts-1"

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
set "RUN=%~1"
if "%RUN%"=="" set "RUN=results\v7tune_4p"
if not exist "%RUN%\tune.json" (
  echo No tune.json in %RUN%. Start run_exp_v7tune.bat first and wait for its first batch.
  pause
  exit /b 1
)
python -m auction_engine.tts_v7.build --tune "%RUN%" %2 %3 %4 %5 %6 %7 %8 %9
if errorlevel 1 (echo BUILD FAILED: see the lines above.)
pause
