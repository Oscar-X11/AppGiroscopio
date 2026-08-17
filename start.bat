@echo off
REM Arranque rapido del receptor en Windows.
setlocal
cd /d "%~dp0"

if not exist ".venv" (
  echo Creando entorno virtual...
  python -m venv .venv || goto :error
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip >nul
  python -m pip install -r requirements.txt || goto :error
) else (
  call .venv\Scripts\activate.bat
)

python -m receiver %*
goto :eof

:error
echo.
echo No se pudo preparar el entorno. Revisa que Python 3.10+ este instalado.
pause
