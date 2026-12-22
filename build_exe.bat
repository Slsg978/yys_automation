@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==========================================
echo  YYS Automation - Windows EXE Builder
echo ==========================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/5] Creating Python virtual environment...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo Python 3.11 not found, trying Python 3.10...
        py -3.10 -m venv .venv
    )
    if errorlevel 1 (
        echo [ERROR] Python 3.10 or 3.11 x64 is required.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Failed to activate .venv.
    pause
    exit /b 1
)

echo [2/5] Installing dependencies...
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
python -m pip install -r requirements-build.txt
if errorlevel 1 goto :failed

echo [3/5] Cleaning old build output...
if exist "build" rmdir /s /q "build"
if exist "dist\YysAutomation" rmdir /s /q "dist\YysAutomation"

echo [4/5] Building Windows application...
python -m PyInstaller --noconfirm --clean yys_automation.spec
if errorlevel 1 goto :failed

echo [5/5] Copying editable configuration...
copy /Y "config.json" "dist\YysAutomation\config.json" >nul
if errorlevel 1 goto :failed
if not exist "dist\YysAutomation\logs" mkdir "dist\YysAutomation\logs"

echo.
echo [SUCCESS] EXE build completed:
echo %CD%\dist\YysAutomation\YysAutomation.exe
echo.
echo Copy or zip the entire dist\YysAutomation folder when distributing.
echo Keep config.json beside YysAutomation.exe. Image templates are bundled
echo in the _internal folder and should not be moved separately.
pause
exit /b 0

:failed
echo.
echo [ERROR] Build failed. Scroll up and check the error message.
pause
exit /b 1
