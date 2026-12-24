@echo off
title Remove CLI DAW
cd /d "%TEMP%"
"%~dp0python\python.exe" -m cli_daw.install --remove "%~dp0." %*
if not "%errorlevel%"=="0" goto stay
rem The lines below only run when the check above found that this folder is an installed copy.
(goto) 2>nul & rmdir /s /q "%~dp0"
:stay
echo Nothing was removed.
if not "%~1"=="--quiet" pause
exit /b 1
