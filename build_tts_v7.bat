@echo off
rem Venture Capital v7: build the Tabletop Simulator module from scratch, as a save of its own. The v6 module
rem (build_tts.bat, "Venture Capital v6") is not touched.
rem Draws every card, the board, the player mats, the franchise (Block) tiles and the tokens from the v7 card set
rem (card_options_v7b.json Kept rows = the new v7, Dec 26) and writes into your TTS Saves folder
rem (Documents\My Games\Tabletop Simulator\Saves):
rem   Venture Capital v7.json            the save, under Games > Save & Load in TTS
rem   Venture Capital v7.png             its thumbnail
rem   Venture Capital v7 images\         the card sheets, board, mats, tiles and tokens
rem The table layout is Josh's v6 table with the snap points centred, 4 token snap points under every market
rem card and public space, and 8 on each mat (auction_engine\tts_v7\layout_v7.json).
rem In TTS: Create > Singleplayer > Games > Save & Load > "Venture Capital v7", then press Set up 2/3/4 players.
rem Every image is linked as a file on this PC, which only you can see. To play online with others: load the save,
rem Modding > Cloud Manager > Upload all loaded files, save over it, then run adopt_tts_v7.bat so later builds
rem keep the cloud links.
rem This batch stops if a "Venture Capital v7" save exists; to rebuild it anyway (the old one is kept in the
rem images\backups folder):   build_tts_v7.bat --replace
rem Other options:  build_tts_v7.bat --saves "D:\path\to\Saves"

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
set "PYTHONIOENCODING=utf-8"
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
python -c "import os, sys; from auction_engine.tts_v7 import build as b; sys.exit(2 if os.path.exists(os.path.join(b.default_saves(), b.SAVE_NAME + '.json')) else 0)"
if errorlevel 2 (
  echo A save named "Venture Capital v7" is already in your Tabletop Simulator Saves folder.
  echo To replace it with a fresh build ^(the old one is backed up^), run:  build_tts_v7.bat --replace
  pause
  exit /b 1
)
python -m auction_engine.tts_v7.build
goto done
:replace
python -m auction_engine.tts_v7.build %2 %3 %4 %5 %6 %7 %8 %9
goto done
:custom
python -m auction_engine.tts_v7.build %*
:done
if errorlevel 1 (echo BUILD FAILED: see the lines above.)
pause
