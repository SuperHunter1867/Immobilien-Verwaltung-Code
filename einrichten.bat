@echo off
chcp 65001 >nul
title Immobilien-Manager - Einrichtung
cd /d "%~dp0"

echo ============================================================
echo  Einrichtung des Immobilien-Managers (nur 1x noetig)
echo ============================================================
echo.

echo [1/3] Sicherheitswarnungen fuer diesen Ordner werden entfernt ...
powershell -NoProfile -Command "Get-ChildItem -Path '%~dp0' -Recurse | Unblock-File" >nul 2>&1
echo       erledigt.

echo [2/3] Desktop-Verknuepfung wird erstellt ...
powershell -NoProfile -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Immobilien-Manager.lnk');" ^
  "$s.TargetPath = '%~dp0Immobilien-Manager Starten.bat';" ^
  "$s.WorkingDirectory = '%~dp0';" ^
  "$s.IconLocation = '%~dp0app\icon.ico';" ^
  "$s.Description = 'Immobilien-Manager - lokale Immobilienverwaltung';" ^
  "$s.Save()"
if errorlevel 1 (
  echo       Konnte nicht erstellt werden - bitte Screenshot an den Chat.
) else (
  echo       erledigt: Verknuepfung "Immobilien-Manager" auf dem Desktop.
)

echo [3/3] Starte Einrichtungs-Start (erstmalige Installation) ...
call "%~dp0Immobilien-Manager Starten.bat"

pause
