@echo off
rem Venture Capital v6 final: update the cards in an existing Tabletop Simulator save, and nothing else.
rem Reads "Venture Capital v6.json" in your TTS Saves folder and the final card set (card_options_v6c13.json).
rem Cards whose text already matches stay exactly as they are; the board, card sizes, layout and setup buttons
rem aren't touched, apart from small edits to the setup script and the rules note so the Set up buttons use the
rem v6 final starting rules (track markers on 2; 3 players $6 / $7 / $8 by seat; with 2 players the second seat
rem gets $8, 2 stars and track 3). Changed cards are drawn onto one small image per deck, in
rem "Venture Capital v6 updates" next to the save, and point at a placeholder:
rem   update_link_tier1_patch_MMDD_HHMM
rem Then: upload each image in TTS (Modding > Cloud Manager), copy its link, and replace the placeholder in the
rem save with it (for example Notepad++ Ctrl+H). The list is also in placeholders_MMDD_HHMM.txt in that folder.
rem The old save is kept in "Venture Capital v6 backups".
rem Options:  update_tts.bat --save "C:\path\to\save.json"   --cards path\to\cards.json
rem No save yet? Use build_tts.bat to build the whole module.

setlocal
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
python -m auction_engine.tts.update --cards "auction_engine\data\card_options_v6c13.json" %*
if errorlevel 1 (
  echo Update failed: see the lines above.
  pause
  exit /b 1
)
pause
