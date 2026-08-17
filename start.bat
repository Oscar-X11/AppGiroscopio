@echo off
REM Arranque del receptor de AppGiroscopio en Windows.
setlocal
cd /d "%~dp0"

REM ---------------------------------------------------------------- Python --
python --version >nul 2>&1
if errorlevel 1 goto :sin_python

REM -------------------------------------------------------- Entorno virtual --
if not exist ".venv\Scripts\python.exe" (
  echo   Creando entorno virtual...
  python -m venv .venv
  if errorlevel 1 goto :error_venv
)

set "PY=.venv\Scripts\python.exe"

REM El marcador solo se escribe cuando la instalacion termino bien. Sin el se
REM vuelve a intentar: un entorno a medias es peor que ninguno, porque el
REM arranque falla despues con un error mucho menos claro.
if not exist ".venv\.instalado" (
  echo   Instalando dependencias...
  echo.

  REM --no-cache-dir evita el fallo mas comun en Windows: la cache de pip en
  REM %%LOCALAPPDATA%%\pip\cache queda con permisos rotos o bloqueada por otro
  REM proceso, y la instalacion muere con "Permission denied" aunque Python y
  REM la red esten perfectos.
  "%PY%" -m pip install --upgrade pip --no-cache-dir --quiet
  "%PY%" -m pip install --no-cache-dir -r requirements.txt
  if errorlevel 1 goto :error_pip

  echo ok> ".venv\.instalado"
  echo.
)

"%PY%" -m receiver %*
if errorlevel 1 pause
exit /b 0


:sin_python
echo.
echo   [X] No se encontro Python.
echo.
echo       Instalalo desde https://python.org (3.10 o mas nuevo) y marca
echo       la casilla "Add Python to PATH" durante la instalacion.
echo.
pause
exit /b 1


:error_venv
echo.
echo   [X] No se pudo crear el entorno virtual.
echo.
echo       Suele pasar si la carpeta esta dentro de OneDrive o de una
echo       ruta protegida. Prueba a mover el proyecto a C:\AppGiroscopio.
echo.
pause
exit /b 1


:error_pip
echo.
echo   [X] Fallo la instalacion de dependencias.
echo.
echo       Si el error dice "Permission denied" y menciona
echo       %%LOCALAPPDATA%%\pip\cache, la cache de pip quedo con permisos
echo       rotos. Borrala y vuelve a ejecutar este script:
echo.
echo           rmdir /s /q "%LOCALAPPDATA%\pip\cache"
echo.
echo       Si el error es de red, revisa el antivirus o el proxy.
echo       Si persiste, borra la carpeta .venv y empieza de cero.
echo.
pause
exit /b 1
