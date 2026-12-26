@echo off
cd /d "%~dp0"
python pentatonic_trainer.py
if errorlevel 1 (
    echo.
    echo [ERROR] The program did not start.
    echo Make sure Python 3 is installed from python.org and that
    echo "Add python.exe to PATH" was checked during setup.
    echo.
    pause
)
