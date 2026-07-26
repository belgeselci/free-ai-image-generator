@echo off
rem Free AI Image Generator - launcher. Prefers the windowed interpreter so no console appears.
cd /d "%~dp0"

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw app.py
    goto :eof
)

rem py launcher can also run windowed
where py >nul 2>nul
if %errorlevel%==0 (
    start "" pyw app.py 2>nul || start "" py app.py
    goto :eof
)

where python >nul 2>nul
if %errorlevel%==0 (
    python app.py
    goto :eof
)

echo Python was not found on PATH.
echo Install Python 3.13 from https://www.python.org/downloads/
echo and tick "Add Python to PATH" during setup.
pause
