@echo off
rem Windows launcher: creates .venv on first run, generates certs if missing, starts the server.
rem Run from an Administrator command prompt to bind ports 53/80/443, and allow it through Windows Firewall.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || exit /b 1
  .venv\Scripts\python -m pip install -r requirements.txt || exit /b 1
)
if not exist certs\server.crt .venv\Scripts\python scripts\gen_certs.py certs
.venv\Scripts\python -m pspstore %*
