@echo off
title Wiggle and Learn TV - Make AND upload one video now
cd /d "%~dp0"
if not exist venv ( echo Run 1_setup.bat first. & pause & exit /b 1 )
call venv\Scripts\activate.bat
set PYTHONIOENCODING=utf-8
echo This makes a video and UPLOADS it to YouTube.
echo Note: GitHub's posted_log.json won't know about it. The GitHub "Post a video now" button is better.
choice /c SF /m "Short or Full-length? Press S or F"
if errorlevel 2 ( python cartoon_bot.py --format full ) else ( python cartoon_bot.py --format short )
pause
