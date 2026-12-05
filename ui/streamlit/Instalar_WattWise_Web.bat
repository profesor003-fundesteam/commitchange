@echo off
setlocal
cd /d "%~dp0"
set "RUTA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%RUTA_PYTHON%" if exist "%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe" set "RUTA_PYTHON=%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe"
if not exist "%RUTA_PYTHON%" (
  echo Creando un entorno de Python para WattWise...
  py -3 -m venv .venv
  if errorlevel 1 goto :error
  set "RUTA_PYTHON=%~dp0.venv\Scripts\python.exe"
)
echo Instalando los componentes de WattWise Web...
"%RUTA_PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :error
echo.
echo Instalacion completada. Ahora abre Iniciar_WattWise_Web.bat.
pause
exit /b 0
:error
echo.
echo No se pudo completar la instalacion. Revisa el mensaje anterior y README.md.
pause
exit /b 1
