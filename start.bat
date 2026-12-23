@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 exit /b 1
.venv\Scripts\python -m pip install -r requirements.lock.txt
if errorlevel 1 exit /b 1
.venv\Scripts\python -m pip install --no-deps -e .
if errorlevel 1 exit /b 1
if not exist .env copy .env.example .env
.venv\Scripts\repofix serve
