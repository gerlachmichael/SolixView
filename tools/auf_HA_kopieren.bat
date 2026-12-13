@echo off
setlocal EnableExtensions
title Solix View auf Home Assistant kopieren
rem ===========================================================================
rem  Solix View (Ordner "solix_view") auf Home Assistant kopieren
rem
rem  Quelle:  der Ordner  solix_view\  neben dieser Datei
rem           (fehlt er, wird  solix_view.zip  neben dieser Datei entpackt)
rem  Ziel:    \\homeassistant\config\custom_components\solix_view
rem
rem  Ueberschreibt geaenderte Dateien, loescht auf HA nichts, __pycache__ wird
rem  nicht kopiert. Danach Home Assistant neu starten.
rem ===========================================================================

set "HIER=%~dp0"
set "QUELLE=%HIER%solix_view"
set "ZIP=%HIER%solix_view.zip"
set "SHARE=\\homeassistant\config"
set "ZIEL=%SHARE%\custom_components\solix_view"
set "TMPDIR="

rem ---- 1. Quelle bestimmen ---------------------------------------------------
if exist "%QUELLE%\manifest.json" goto quelle_ok
if not exist "%ZIP%" (
  echo FEHLER: Weder der Ordner "%QUELLE%" noch "%ZIP%" gefunden.
  pause & exit /b 1
)
echo Ordner solix_view fehlt - entpacke %ZIP% ...
set "TMPDIR=%TEMP%\solixview_deploy"
if exist "%TMPDIR%" rmdir /s /q "%TMPDIR%"
mkdir "%TMPDIR%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%ZIP%' -DestinationPath '%TMPDIR%' -Force"
if errorlevel 1 ( echo FEHLER beim Entpacken. & pause & exit /b 1 )
set "QUELLE=%TMPDIR%\solix_view"
if not exist "%QUELLE%\manifest.json" (
  echo FEHLER: Die ZIP enthaelt keinen Ordner solix_view\ mit manifest.json.
  pause & exit /b 1
)
:quelle_ok

call :version "%QUELLE%\manifest.json" NEU
echo.
echo Quelle:  %QUELLE%
echo Version: %NEU%
echo.

rem ---- 2. Verbindung zur Samba-Freigabe -------------------------------------
dir "%SHARE%\custom_components" >nul 2>&1
if not errorlevel 1 goto verbunden
echo Keine Verbindung zu %SHARE% - Anmeldung noetig.
echo Benutzername und Passwort sind die aus dem Home-Assistant-Add-on "Samba share"
echo (Einstellungen - Add-ons - Samba share - Konfiguration).
echo.
set /p "SMBUSER=Samba-Benutzername: "
net use "%SHARE%" * /user:"%SMBUSER%" /persistent:yes
if errorlevel 1 ( echo FEHLER: Anmeldung an %SHARE% fehlgeschlagen. & pause & exit /b 1 )
:verbunden

set "ALT=keine"
if exist "%ZIEL%\manifest.json" call :version "%ZIEL%\manifest.json" ALT
echo Auf Home Assistant bisher: %ALT%
echo.
choice /c JN /m "Version %NEU% jetzt nach %ZIEL% kopieren"
if errorlevel 2 ( echo Abgebrochen. & goto ende )

rem ---- 3. Kopieren -----------------------------------------------------------
echo Kopiere ...
robocopy "%QUELLE%" "%ZIEL%" /E /R:2 /W:2 /NFL /NDL /NP /NJH /XD __pycache__
rem robocopy: 0-7 = OK, ab 8 = Fehler
if errorlevel 8 ( echo FEHLER beim Kopieren. Ist %SHARE% erreichbar? & pause & exit /b 1 )

call :version "%ZIEL%\manifest.json" JETZT
echo.
echo Fertig: Auf Home Assistant liegt jetzt Version %JETZT%.
echo Jetzt Home Assistant neu starten (Einstellungen - System - Neu starten),
echo danach im Browser Strg+F5.

:ende
if defined TMPDIR if exist "%TMPDIR%" rmdir /s /q "%TMPDIR%"
echo.
pause
exit /b 0

rem ---- Version aus manifest.json lesen: call :version DATEI VARIABLE --------
:version
set "%~2=unbekannt"
for /f "usebackq delims=" %%v in (`powershell -NoProfile -Command "(Get-Content -Raw -LiteralPath '%~1' | ConvertFrom-Json).version"`) do set "%~2=%%v"
exit /b 0
