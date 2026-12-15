@echo off
rem Venture Capital v6 final: build the Tabletop Simulator module from scratch.
rem Draws every card, the player mats and the tokens from the final card set and writes into your TTS Saves
rem folder (Documents\My Games\Tabletop Simulator\Saves):
rem   Venture Capital v6.json            the save, under Games > Save & Load in TTS
rem   Venture Capital v6.png             its thumbnail
rem   Venture Capital v6 images\         the card sheets, mats and tokens
rem The board image and the table layout come from the designer's own TTS table.
rem In TTS: Create > Singleplayer > Games > Save & Load > "Venture Capital v6", then press Set up 2/3/4 players.
rem
rem New images are linked as files on this PC, which only you can see. To play online with others: load the save,
rem Modding > Cloud Manager > Upload all loaded files, save over it, then run adopt_tts.bat so later builds keep
rem the cloud links.
rem
rem Already have a "Venture Capital v6" save you've customised? Use update_tts.bat instead: it only redraws cards.
rem This batch stops if that save exists; to rebuild it anyway (the old one is kept in the images\backups folder):
rem   build_tts.bat --replace
rem Other options:  build_tts.bat --saves "D:\path\to\Saves"     build_tts.bat --cards path\to\cards.json

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
python -c "import PIL" 2>nul
if errorlevel 1 (
  echo Pillow is missing. Run:  pip install pillow
  pause
  exit /b 1
)
if /i "%~1"=="--replace" goto replace
if not "%~1"=="" goto custom
python -c "import os, sys; from auction_engine.tts import build as b; sys.exit(2 if os.path.exists(os.path.join(b.default_saves(), b.SAVE_NAME + '.json')) else 0)"
if errorlevel 2 (
  echo A save named "Venture Capital v6" is already in your Tabletop Simulator Saves folder.
  echo To redraw only the cards in it, keeping your board and layout, run update_tts.bat.
  echo To replace it with a fresh build ^(the old one is backed up^), run:  build_tts.bat --replace
  pause
  exit /b 1
)
python -m auction_engine.tts.build
goto done
:replace
python -m auction_engine.tts.build %2 %3 %4 %5 %6 %7 %8 %9
goto done
:custom
python -m auction_engine.tts.build %*
:done
if errorlevel 1 (echo BUILD FAILED: see the lines above.)
pause
