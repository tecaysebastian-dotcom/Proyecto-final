@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Falta el entorno de MotionDJ. Revisa el apartado de Windows en README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B -m windows.interfaz %*
if errorlevel 1 (
    echo No se pudo ejecutar MotionDJ. Revisa el mensaje anterior.
    pause
    exit /b 1
)
