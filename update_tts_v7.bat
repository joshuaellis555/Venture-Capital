@echo off
rem Venture Capital v7: update the cards in your existing "Venture Capital v7" Tabletop Simulator save, and
rem nothing else (Dec 26: the new v7 cards, and the rules note gets the Recall rule for public spaces).
rem The v6 save and update_tts.bat aren't touched.
rem Reads "Venture Capital v7.json" in your TTS Saves folder and the v7 card set (card_options_v7b.json's Kept
rem rows, Dec 26). Cards whose text already matches stay exactly as they are, with their cloud images; the board, mats,
rem tokens, layout, snap points and setup buttons aren't touched. Changed cards are drawn onto one small image per
rem deck, in "Venture Capital v7 updates" next to the save, and point at a placeholder:
rem   update_link_tier1_patch_MMDD_HHMM
rem Then: upload each image in TTS (Modding > Cloud Manager), copy its link, and replace the placeholder in the
rem save with it (for example Notepad++ Ctrl+H). The list is also in placeholders_MMDD_HHMM.txt in that folder.
rem The old save is kept in "Venture Capital v7 backups".
rem Options:  update_tts_v7.bat --save "C:\path\to\save.json"
rem           update_tts_v7.bat --tune results\v7tune_4p      a balance tune's current cards and 4-player seat money
rem           update_tts_v7.bat --picks "Stock Exchange=J"    other rows
rem           update_tts_v7.bat --adjust "Kiln=cost+1 pts-1"  hand changes to cost and stars
rem No save yet? Use build_tts_v7.bat to build the whole module.

setlocal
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
python -m auction_engine.tts_v7.update %*
if errorlevel 1 (
  echo Update failed: see the lines above.
  pause
  exit /b 1
)
pause
