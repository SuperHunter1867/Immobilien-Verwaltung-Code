@echo off
title Immobilien-Manager
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo ============================================================
  echo  Python wurde nicht gefunden.
  echo  Bitte Python installieren: https://www.python.org/downloads/
  echo  WICHTIG: Beim Installer den Haken setzen bei
  echo  "Add python.exe to PATH"
  echo ============================================================
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Erste Einrichtung: Python-Umgebung wird angelegt, bitte warten ...
  python -m venv .venv
  if errorlevel 1 (
    echo Fehler beim Anlegen der Umgebung. Bitte Screenshot machen.
    pause
    exit /b 1
  )
)

".venv\Scripts\python" -c "import uvicorn, fastapi, pydantic, pypdf, httpx, PIL, pypdfium2, rapidocr_onnxruntime" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Pakete werden installiert / ergaenzt - bitte warten.
  echo Dies kann beim ersten Mal einige Minuten dauern. Fenster offen lassen!
  echo.
  ".venv\Scripts\python" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo ============================================================
    echo  Fehler beim Installieren der Pakete.
    echo  1. Internetverbindung pruefen ^(nur fuer die Installation,
    echo     danach laeuft alles offline^)
    echo  2. Diese Datei ^(start.bat^) erneut doppelklicken
    echo  Falls es weiterhin fehlschlaegt: Screenshot dieses Fensters
    echo  an den Chat senden.
    echo ============================================================
    echo.
    pause
    exit /b 1
  )
  echo Pakete bereit.
)

echo Starte Immobilien-Manager ...
".venv\Scripts\python" desktop.py
if errorlevel 1 (
  echo.
  echo Es gab einen Fehler beim Start. Bitte dieses Fenster nicht schliessen
  echo und einen Screenshot an den Chat senden.
  echo.
  pause
)
