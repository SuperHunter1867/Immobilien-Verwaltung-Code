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

if not exist ".venv" (
  echo Erste Einrichtung: Python-Umgebung wird angelegt, bitte warten ...
  python -m venv .venv
  if errorlevel 1 (
    echo Fehler beim Anlegen der Umgebung. Bitte Screenshot machen.
    pause
    exit /b 1
  )
  ".venv\Scripts\pip" install -r requirements.txt
  if errorlevel 1 (
    echo Fehler beim Installieren der Pakete. Bitte Internetverbindung pruefen.
    pause
    exit /b 1
  )
)

echo Starte Immobilien-Manager ...
".venv\Scripts\python" desktop.py
if errorlevel 1 (
  echo.
  echo Es gab einen Fehler beim Start. Bitte dieses Fenster nicht schliessen
  echo und einen Screenshot an den Chat senden.
  pause
)
