@echo off
title Install CLI DAW
if not exist "%~dp0app\python\python.exe" goto unpack
"%~dp0app\python\python.exe" -m cli_daw.install %*
set "result=%errorlevel%"
echo.
if not "%~1"=="--quiet" pause
exit /b %result%

:unpack
echo Please unpack the whole ZIP file first:
echo right-click it, choose "Extract All...", and run this file again from the new folder.
echo.
if not "%~1"=="--quiet" pause
exit /b 1
