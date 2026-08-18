"""Donde viven los archivos que la app necesita leer: `web/` y los perfiles.

Cambian de sitio segun como se arranque:

* Desde el codigo fuente, cuelgan de la carpeta del proyecto.
* Dentro del `.exe`, PyInstaller los descomprime en una carpeta temporal y
  deja la ruta en `sys._MEIPASS`.

Calcularlo con `__file__` funcionaria por casualidad en los dos casos, pero
depende de un detalle interno de PyInstaller (que fija un `__file__` falso
dentro del paquete). Preguntar por `sys._MEIPASS` es lo que esta documentado
y ademas deja claro en el codigo que este programa se empaqueta.
"""

from __future__ import annotations

import sys
from pathlib import Path


def raiz() -> Path:
    """Carpeta base desde la que colgar `web/` y `receiver/profiles/`."""
    empaquetado = getattr(sys, "_MEIPASS", None)
    if empaquetado:
        return Path(empaquetado)
    return Path(__file__).resolve().parent.parent


def recurso(*partes: str) -> Path:
    return raiz().joinpath(*partes)
