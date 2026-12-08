@echo off
setlocal
cd /d "%~dp0"

echo === corsair-fan-control : Windows build ===
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo Python 3.10 or newer is required: https://www.python.org/downloads/
    echo IMPORTANT: tick "Add python.exe to PATH" during installation.
    exit /b 1
)

echo [1/3] Installing dependencies (liquidctl, pyinstaller)...
python -m pip install --upgrade pip >nul
python -m pip install "liquidctl>=1.14" pyinstaller
if errorlevel 1 goto :fail

echo [2/3] Building CorsairFanControl.exe (GUI)...
python -m PyInstaller --clean --noconfirm packaging\corsair-fan-control.spec
if errorlevel 1 goto :fail

echo [3/3] Building corsair-fanctl-cli.exe (console tools)...
python -m PyInstaller --clean --noconfirm packaging\corsair-fanctl-cli.spec
if errorlevel 1 goto :fail

echo.
echo === Build complete ===
echo   dist\CorsairFanControl.exe   - the app (double-click to run)
echo   dist\corsair-fanctl-cli.exe  - console tools: status, apply, template, fan, ...
echo.
echo First run: make sure Corsair iCUE is NOT running at the same time.
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - see the messages above.
pause
exit /b 1
