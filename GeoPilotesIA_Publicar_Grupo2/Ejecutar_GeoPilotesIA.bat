@echo off
title GeoPilotesIA - Escritorio
cd /d "%~dp0"
python -c "import webview, sklearn, plotly, pandas, matplotlib" 2>nul
if errorlevel 1 (
    echo Instalando dependencias requeridas por primera vez...
    python -m pip install -q -r requirements.txt
    if errorlevel 1 (
        echo Error instalando librerias. Verifica Python 3.10+ y conexion a Internet.
        pause
        exit /b 1
    )
)
python main.py
if errorlevel 1 pause
