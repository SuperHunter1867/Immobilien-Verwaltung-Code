@echo off
chcp 65001 >nul
title Immobilien-Manager
cd /d "%~dp0"

rem ===== Einmalige Einrichtung: Sicherheitsblockierung loesen + Desktop-Verknuepfung =====
if not exist "%USERPROFILE%\Desktop\Immobilien-Manager.lnk" (
  echo Erste Einrichtung: Verknuepfung wird angelegt, Sicherheitshinweise werden entfernt ...
  powershell -NoProfile -Command "Get-ChildItem -Path '%~dp0' -Recurse | Unblock-File" >nul 2>&1
  powershell -NoProfile -Command ^
    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Immobilien-Manager.lnk');" ^
    "$s.TargetPath = '%~dp0Immobilien-Manager.bat';" ^
    "$s.WorkingDirectory = '%~dp0';" ^
    "$s.IconLocation = '%~dp0app\icon.ico';" ^
    "$s.Description = 'Immobilien-Manager';" ^
    "$s.Save()" >nul 2>&1
)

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

set LOG=start-log.txt
echo(%date% %time% === Start ===>>"%LOG%"

".venv\Scripts\python" -c "import uvicorn, fastapi, pydantic, pypdf, httpx, PIL, pypdfium2, rapidocr" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Pakete werden installiert / ergaenzt - bitte warten.
  echo Dies kann beim ersten Mal einige Minuten dauern. Fenster offen lassen!
  echo.
  ".venv\Scripts\python" -m pip install -r requirements.txt >>"%LOG%" 2>&1
  if errorlevel 1 (
    echo Eine Paketinstallation schlug fehl - Einzelsuche, um das Problem zu finden:
    for %%P in (fastapi "uvicorn[standard]" pydantic "pywebview>=5.0" pypdf httpx python-multipart "pillow>=10.0" pypdfium2 "rapidocr>=2.0" "opencv-python-headless>=4.9") do (
      ".venv\Scripts\python" -m pip install %%P >>"%LOG%" 2>&1
      if errorlevel 1 (
        echo FEHLER bei Paket: %%P
        echo FEHLER %%P>>"%LOG%"
      ) else (
        echo OK: %%P
      )
    )
  )
  ".venv\Scripts\python" -c "import uvicorn, fastapi, pydantic, pypdf, httpx, PIL, pypdfium2, rapidocr" >nul 2>nul
  if errorlevel 1 (
    echo.
    echo ============================================================
    echo  Es fehlen weiterhin Pakete. Das konnte nicht behoben werden.
    echo  Alle Details stehen in der Datei start-log.txt
    echo  ^(im Programmordner, neben dieser Datei^)
    echo  Bitte dieses Fenster fotografieren und an den Chat senden.
    echo ============================================================
    echo.
    pause
    exit /b 1
  )
  rem Download-Cache aufraeumen (spart mehrere hundert MB auf C:)
  ".venv\Scripts\python" -m pip cache purge >nul 2>&1
)

echo Starte Immobilien-Manager ...
".venv\Scripts\python" -m pip cache purge >nul 2>&1
".venv\Scripts\python" desktop.py 2>&1
if errorlevel 1 (
  echo.
  echo ============================================================
  echo  Es gab einen Fehler beim Start der App.
  echo  Alle Details stehen in der Datei start-log.txt
  echo  ^(im Programmordner, neben dieser Datei^)
  echo  Bitte dieses Fenster fotografieren und an den Chat senden.
  echo ============================================================
  echo.
  pause
  exit /b 1
)
