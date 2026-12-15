@echo off
setlocal
cd /d "%~dp0"
if not exist "..\.venv\Scripts\pythonw.exe" (
    echo Ambiente PySide6 ausente. Consulte o README da pasta piloto_qml.
    pause
    exit /b 1
)
start "" "..\.venv\Scripts\pythonw.exe" -B "piloto.py"
