@echo off
title Wiggle and Learn TV - Test Full-Length video (not uploaded)
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
python cartoon_bot.py --format full --no-upload
if errorlevel 1 ( pause & exit /b 1 )
for /f "usebackq delims=" %%v in ("output\latest.txt") do start "" "%%v"
pause
