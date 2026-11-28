@echo off
title Immobilien-Manager
cd /d "%~dp0"
set LOG=start-log.txt

where python >nul 2>nul
if errorlevel 1 (
  echo ============================================================
  echo  Python wurde nicht gefunden.
  echo  Bitte Python installieren: https://www.python.org/downloads/
  echo  WICHTIG: Beim Installer den Haken setzen bei
  echo  "Add python.exe to PATH"
  echo ============================================================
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

echo(%date% %time% === Start ===>>"%LOG%"

".venv\Scripts\python" -c "import uvicorn, fastapi, pydantic, pypdf, httpx, PIL, pypdfium2, rapidocr_onnxruntime" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Pakete werden installiert / ergaenzt - bitte warten.
  echo Dies kann beim ersten Mal einige Minuten dauern. Fenster offen lassen!
  echo.
  ".venv\Scripts\python" -m pip install -r requirements.txt >>"%LOG%" 2>&1
  if errorlevel 1 (
    echo Eine Paketinstallation schlug fehl - Einzelsuche, um das Problem zu finden:
    for %%P in (fastapi "uvicorn[standard]" pydantic "pywebview>=5.0" pypdf httpx python-multipart "pillow>=10.0" pypdfium2 "rapidocr-onnxruntime>=1.3" "opencv-python-headless>=4.9") do (
      ".venv\Scripts\python" -m pip install %%P >>"%LOG%" 2>&1
      if errorlevel 1 (
        echo FEHLER bei Paket: %%P
        echo FEHLER %%P>>"%LOG%"
      ) else (
        echo OK: %%P
      )
    )
  )
  ".venv\Scripts\python" -c "import uvicorn, fastapi, pydantic, pypdf, httpx, PIL, pypdfium2, rapidocr_onnxruntime" >nul 2>nul
  if errorlevel 1 (
    echo.
    echo ============================================================
    echo  Es fehlen weiterhin Pakete. Das konnte nicht behoben werden.
    echo  Alle Details stehen in der Datei start-log.txt
    echo  ^(im Programmordner, neben start.bat^)
    echo  Bitte dieses Fenster fotografieren und an den Chat senden.
    echo ============================================================
    echo.
    pause
    exit /b 1
  )
)

echo Starte Immobilien-Manager ...
".venv\Scripts\python" desktop.py 2>&1
if errorlevel 1 (
  echo.
  echo ============================================================
  echo  Es gab einen Fehler beim Start der App.
  echo  Alle Details stehen in der Datei start-log.txt
  echo  ^(im Programmordner, neben start.bat^)
  echo  Bitte dieses Fenster fotografieren und an den Chat senden.
  echo ============================================================
  echo.
  pause
  exit /b 1
)
