@echo off
echo ================================================
echo  Building Pentatonic Trainer .exe
echo ================================================
echo.
echo This script must be in the SAME folder as
echo pentatonic_trainer.py and the "pentatonic" folder.
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH.
    echo Install Python from python.org and make sure to
    echo check "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)

if not exist "pentatonic_trainer.py" (
    echo [ERROR] pentatonic_trainer.py not found next to this script.
    pause
    exit /b 1
)

if not exist "pentatonic\app.py" (
    echo [ERROR] Folder "pentatonic" not found next to this script.
    pause
    exit /b 1
)

echo Installing/upgrading PyInstaller...
python -m pip install --upgrade pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller.
    pause
    exit /b 1
)

echo.
echo Building the exe, this may take a minute...
python -m PyInstaller --onefile --windowed --name PentatonicTrainer pentatonic_trainer.py

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed, see messages above.
    pause
    exit /b 1
)

echo.
echo ================================================
echo  Done!
echo  File: dist\PentatonicTrainer.exe
echo ================================================
pause
