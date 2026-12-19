@echo off
rem  Set up JARVIS on a new laptop. Copy the whole Jarvis_Upgraded folder to the new laptop first
rem  (any drive, e.g. C:\Jarvis_Upgraded or E:\Jarvis_Upgraded), then double-click this file.
cd /d "%~dp0"
echo.
echo === JARVIS new-laptop setup ===
echo.
python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Python 3.13 is not installed, or "python" does not start it.
  echo Install "Python 3.13" from the Microsoft Store ^(the old laptop used that one^), then run this file again.
  pause
  exit /b 1
)
echo [1/4] Installing the exact package versions from the old laptop ^(needs internet, takes a while^)...
python -m pip install --upgrade pip
python -m pip install --no-deps -r requirements-lock.txt
if errorlevel 1 (
  echo Package install failed - see the messages above.
  pause
  exit /b 1
)
echo.
echo [2/4] Installing the browser JARVIS uses for web tasks...
python -m playwright install chromium
echo.
echo [3/4] Installing Freefall ^(the desktop agent for "initialize my free fall"^)...
powershell -NoProfile -ExecutionPolicy Bypass -File tools\install_freefall.ps1
echo.
echo [4/4] Checking everything...
python tools\new_laptop_check.py
echo.
pause
