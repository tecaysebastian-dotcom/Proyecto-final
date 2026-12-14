@echo off
cd /d "%~dp0" || exit /b 1
call Abrir-MotionDJ.bat --raspi %*
if errorlevel 1 pause
