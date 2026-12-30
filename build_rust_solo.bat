@echo off
rem Builds the Rust engine with the solo ceiling test (Dec 30) as a SEPARATE build, so a sweep that is running keeps
rem its own engine untouched. run_solo_v7.bat uses this build when it's there. Install Rust first (https://rustup.rs).
rem After the sweep, build_rust.bat builds the usual engine, which then has the solo search in it too.

cd /d "%~dp0"
where cargo >nul 2>nul
if errorlevel 1 (
  echo Rust isn't found. Install it from https://rustup.rs, then open a NEW command prompt and run this again.
  pause
  exit /b 1
)
rem Outside the project folder (Dropbox can lock files mid-build); solo.py looks here first.
set "CARGO_TARGET_DIR=%LOCALAPPDATA%\vc_engine\target_solo"
pushd rust_engine
cargo build --release
if errorlevel 1 (
  popd
  echo BUILD FAILED: see the lines above.
  pause
  exit /b 1
)
popd
echo Built %CARGO_TARGET_DIR%\release\vc_engine.exe
pause
exit /b 0
