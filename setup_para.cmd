@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.cmd first.
  pause
  exit /b 1
)
echo Installing optional local Paraformer model...
".venv\Scripts\python.exe" -X utf8 prepare_para.py
if errorlevel 1 (
  pause
  exit /b 1
)
echo Done.
pause
