@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -B "Iniciar.pyw" --interface-qml
) else (
    echo Ambiente Python ausente. Consulte o README para instalar as dependencias.
    pause
)
