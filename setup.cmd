@echo off
title CHI-GPT-Live-Clipper
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -X utf8 prepare_model.py
if errorlevel 1 goto failed
echo Ready. Run start.cmd
pause
exit /b 0
:failed
echo Setup failed. Check the error above and README.md.
pause
exit /b 1
