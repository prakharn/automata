@echo off
setlocal
cd /d "%~dp0"
title Automata

if exist ".venv\Scripts\python.exe" goto deps
echo Setting up Automata for the first time...
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 -m venv .venv
) else (
  python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo Couldn't create a Python environment. Install Python 3.10 or newer from python.org, then run this again.
  pause
  exit /b 1
)

:deps
".venv\Scripts\python.exe" -c "import anthropic, fsrs, vosk, playwright.sync_api, piper_tts" >nul 2>nul
if %errorlevel%==0 goto run
echo Installing Automata dependencies (one time)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if not %errorlevel%==0 (
  echo.
  echo Couldn't install it. Claude routes won't work until it is installed;
  echo Ollama and OpenAI-compatible routes work without it.
  echo.
)

:run
".venv\Scripts\python.exe" automata.py %*
if not %errorlevel%==0 pause
