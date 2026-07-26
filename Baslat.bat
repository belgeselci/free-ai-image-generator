@echo off
cd /d "%~dp0"
rem RankiTube Pro - Render Modulu (masaustu uygulamasi, konsolsuz acilir)
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw render_app.py
    goto :eof
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw render_app.py
    goto :eof
)
rem yedek: normal python (konsollu)
where python >nul 2>nul && (python render_app.py) || (py render_app.py)
pause
