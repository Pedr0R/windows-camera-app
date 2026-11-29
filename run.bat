@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo Python nao encontrado no PATH.
    echo Instale o Python 3.12 com: winget install Python.Python.3.12
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo Falha ao criar o ambiente virtual.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import cv2, PIL" >nul 2>nul
if %errorlevel% neq 0 (
    echo Instalando dependencias...
    ".venv\Scripts\pip.exe" install -q -r requirements.txt
    if %errorlevel% neq 0 (
        echo Falha ao instalar dependencias.
        pause
        exit /b 1
    )
)

start "" ".venv\Scripts\pythonw.exe" camera_app.py
