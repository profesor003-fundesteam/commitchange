@echo off
setlocal
cd /d "%~dp0"
set "RUTA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%RUTA_PYTHON%" if exist "%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe" set "RUTA_PYTHON=%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe"
if not exist "%RUTA_PYTHON%" (
  echo No se encontro el entorno de Python. Abre primero Instalar_WattWise_Web.bat.
  pause
  exit /b 1
)
"%RUTA_PYTHON%" -c "import streamlit" >nul 2>&1
if errorlevel 1 (
  echo Falta instalar Streamlit. Abre primero Instalar_WattWise_Web.bat.
  pause
  exit /b 1
)
echo Abriendo WattWise en tu navegador. Manten esta ventana abierta.
"%RUTA_PYTHON%" -m streamlit run "%~dp0app.py" --server.address 127.0.0.1
if errorlevel 1 pause
