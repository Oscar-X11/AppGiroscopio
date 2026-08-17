#!/usr/bin/env bash
# Arranque del receptor de AppGiroscopio en Linux y macOS.
set -euo pipefail
cd "$(dirname "$0")"

PY=.venv/bin/python

if ! command -v python3 >/dev/null 2>&1; then
  echo
  echo "  [X] No se encontro python3 (hace falta 3.10 o mas nuevo)."
  echo
  exit 1
fi

if [ ! -x "$PY" ]; then
  echo "  Creando entorno virtual..."
  python3 -m venv .venv
fi

# El marcador solo se escribe cuando la instalacion termino bien. Sin el se
# vuelve a intentar: un entorno a medias falla despues con un error mucho menos
# claro que este.
if [ ! -f .venv/.instalado ]; then
  echo "  Instalando dependencias..."
  echo
  # --no-cache-dir evita los fallos por una cache de pip con permisos rotos,
  # que es el problema mas comun al instalar desde una cuenta compartida.
  "$PY" -m pip install --upgrade pip --no-cache-dir --quiet
  if ! "$PY" -m pip install --no-cache-dir -r requirements.txt; then
    echo
    echo "  [X] Fallo la instalacion de dependencias."
    echo "      Si el error habla de permisos, borra ~/.cache/pip y reintenta."
    echo "      Si persiste, borra la carpeta .venv y empieza de cero."
    echo
    exit 1
  fi
  touch .venv/.instalado
  echo
fi

exec "$PY" -m receiver "$@"
