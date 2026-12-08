@echo off
rem Venture Capital v6 final: build the Rust engine and check that it plays exactly the same games as the
rem Python engine. Needed for run_bot_games.bat and for the Rust tests in run_tests.bat; the text game
rem (play_v6_final.bat) and the Tabletop Simulator tools don't need it.
rem Install Rust first (https://rustup.rs), then open a NEW command prompt so cargo is found. The first build
rem downloads a few libraries and takes a few minutes. Run it again after any change to rust_engine\.

cd /d "%~dp0"
if defined VC_CONDA_ENV call conda activate %VC_CONDA_ENV%
set "VC_CARD_DATA="
python --version >nul 2>nul
if errorlevel 1 (
  echo Python isn't found. Install Python 3.10 or newer ^(see README.md^), then run this again.
  pause
  exit /b 1
)
where cargo >nul 2>nul
if errorlevel 1 (
  echo Rust isn't found. Install it from https://rustup.rs, then open a NEW command prompt and run this again.
  pause
  exit /b 1
)

rem Build outside the project folder: Dropbox, OneDrive or antivirus can lock files in a synced folder mid-build.
rem The engine lands in %LOCALAPPDATA%\vc_engine\target\release\vc_engine.exe, where Python looks first.
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\vc_engine\target"

pushd rust_engine
cargo build --release
if errorlevel 1 (
  popd
  echo BUILD FAILED: see the lines above.
  pause
  exit /b 1
)
popd

echo.
echo Self-check: the Rust engine must make the same moves as the Python engine.
python -m auction_engine.export
python rust_engine\tests_py\parity.py 10
if errorlevel 1 goto fail
python rust_engine\tests_py\parity.py 5 num_players=3 hold_limit=12
if errorlevel 1 goto fail
python rust_engine\tests_py\game_parity.py 3 mcts:25:2:own:fer,mcts:25:2:own:fer,mcts:25:2:own:fer,greedy
if errorlevel 1 goto fail
python rust_engine\tests_py\record_parity.py 2 mcts:25:2:own:fer,mcts:25:2:own:fer,greedy,greedy
if errorlevel 1 goto fail
echo.
echo ALL CHECKS PASSED
pause
exit /b 0

:fail
echo.
echo SELF-CHECK FAILED: see the lines above.
pause
exit /b 1
