@echo off
rem Venture Capital v7: print sheets for every card in the game (Dec 26). The three business decks, the starting
rem cards, the public spaces (every copy the game uses: 2 Back Room Deals, 2 Broker's Desks) and the 22-card
rem event deck, 9 cards to a page at true size (2.5 x 3.5 in, poker size), 95 cards on 13 pages.
rem The faces are the Tabletop Simulator module's, from the same card set (card_options_v7b.json's Kept rows,
rem with the printed names of auction_engine\tts_v7\names.py), so printed and TTS cards match.
rem Writes to the print_v7 folder here:
rem   Venture Capital v7 cards.pdf             faces only (for sleeves, or cards with no printed back)
rem   Venture Capital v7 cards (duplex).pdf    each page of faces followed by its backs: print double-sided,
rem                                            flip on the long edge
rem   card list.txt                            which cards are on which page
rem   cards\                                   one PNG of each unique card (76), a folder per deck, and the backs
rem Each deck starts on a new page. Print at 100%% (actual size), not "fit to page"; cut along the marks.
rem Options:  print_cards_v7.bat --paper a4           A4 paper (default letter)
rem           print_cards_v7.bat --picks "Museum=M"   other rows
rem           print_cards_v7.bat --adjust "Kiln=cost+1 pts-1"
rem           print_cards_v7.bat --out "D:\some folder"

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
python -m auction_engine.tts_v7.printsheets %*
if errorlevel 1 (
  echo Print sheets failed: see the lines above.
  pause
  exit /b 1
)
pause
