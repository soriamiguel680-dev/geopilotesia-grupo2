@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title GeoPilotesIA - Navegador
where python >nul 2>&1
if errorlevel 1 (
  echo ERROR: Instala Python 3.10 o superior y activa la opcion Add Python to PATH.
  pause
  exit /b 1
)
python -c "import numpy, pandas, sklearn, joblib, matplotlib, plotly, docx" >nul 2>&1
if errorlevel 1 (
  echo Instalando librerias de la aplicacion...
  python -m pip install -r requirements_navegador.txt
  if errorlevel 1 (
    echo ERROR: No se pudieron instalar las dependencias.
    pause
    exit /b 1
  )
)
echo Iniciando GeoPilotesIA en el navegador...
echo Si la pagina no se abre automaticamente, entra en http://127.0.0.1:8766
echo No cierres esta ventana mientras uses la aplicacion.
python main.py --web --port 8766
if errorlevel 1 (
  echo ERROR: No fue posible iniciar la simulacion.
  pause
)
endlocal
