@echo off
title Immobilien-Manager
cd /d "%~dp0"

if not exist ".venv" (
  echo Erste Einrichtung: Python-Umgebung wird angelegt ...
  python -m venv .venv
  ".venv\Scripts\pip" install -r requirements.txt
)

echo Starte Immobilien-Manager ...
start "" http://127.0.0.1:8000
".venv\Scripts\python" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
