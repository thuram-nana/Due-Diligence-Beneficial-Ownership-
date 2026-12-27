@echo off
rem Starts SIGIL Due Diligence for long lists: up to 20,000 people and 20,000 companies in one run. Needs Python 3.10 or newer.
rem Without Python it opens SIGIL-Due-Diligence.html, which needs nothing and takes up to 5,000 of each.
title SIGIL Due Diligence
cd /d "%~dp0"
set "SDD="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "SDD=py -3"
if not defined SDD python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "SDD=python"
if defined SDD goto run
if exist "SIGIL-Due-Diligence.html" goto page
echo SIGIL-Due-Diligence.html is not in this folder, and Python 3.10 or newer is not on this computer.
echo Please unpack the whole ZIP first: right-click it and choose Extract All.
echo.
echo SIGIL-Due-Diligence.html n'est pas dans ce dossier, et Python 3.10 ou plus recent n'est pas sur cet ordinateur.
echo Decompressez d'abord tout le fichier ZIP : clic droit, puis Extraire tout.
pause
exit /b 1
:page
echo Python is not on this computer. The app opens in your browser and works without it.
echo Python n'est pas sur cet ordinateur. L'application s'ouvre dans votre navigateur et marche sans lui.
start "" "SIGIL-Due-Diligence.html"
exit /b 0
:run
%SDD% -m sigil_dd %*
if errorlevel 1 pause
