@echo off
title Immobilien-Manager - Sicherung auf USB-Stick
cd /d "%~dp0"

set "src=%USERPROFILE%\Immobilien-Manager-Daten"

echo ============================================================
echo  Immobilien-Manager - Sicherung auf USB-Stick
echo ============================================================
echo.
echo Gesichert werden: Datenbank und alle Belege aus
echo   %src%
echo.

set /p drive=Laufwerksbuchstabe des USB-Sticks eingeben (nur der Buchstabe, z. B. D): 
set drive=%drive:~0,1%

if "%drive%"=="" goto :error
if not exist "%drive%:\" goto :error

set target=%drive%:\Immobilien-Backup\%date:~-4%-%date:~3,2%-%date:~0,2%
mkdir "%target%" >nul 2>nul

if exist "%src%\immobilien.db" (
  copy /y "%src%\immobilien.db" "%target%\" >nul
  echo [OK] Datenbank gesichert nach %target%\immobilien.db
) else (
  echo [!] Keine Datenbank gefunden unter: %src%\immobilien.db
  echo     Bitte zuerst einmal die App starten und schliessen.
)

if exist "%src%\inbox" (
  xcopy /e /i /y "%src%\inbox" "%target%\inbox" >nul
  echo [OK] Belege aus dem KI-Eingang gesichert.
)

echo.
echo Fertig! Die Sicherung liegt auf Laufwerk %drive%: im Ordner Immobilien-Backup
echo (Unterordner mit Datum, z. B. fuer taegliche Sicherung geeignet.)
echo.
pause
exit /b 0

:error
echo Ungueltige Eingabe. Bitte nur den Buchstaben eines vorhandenen Laufwerks angeben (z. B. D).
echo Pruefen: Ist der Stick eingesteckt? Wurde er unter Windows erkannt?
pause
exit /b 1
