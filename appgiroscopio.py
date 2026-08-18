"""Arranque de la aplicacion de escritorio. Es lo que se convierte en el .exe.

PyInstaller necesita un archivo suelto por el que empezar, y ese archivo no
puede usar imports relativos (`from . import ...`) porque se ejecuta como
programa principal, no como parte del paquete. De ahi que exista este envoltorio
de tres lineas en vez de apuntar directamente a `receiver/app.py`.

Para usar la version de terminal:  python -m receiver
"""

from __future__ import annotations

import multiprocessing
import sys

from receiver.app import main

if __name__ == "__main__":
    # Sin esto, un ejecutable de PyInstaller que arranque un proceso hijo
    # volveria a abrir la aplicacion entera en bucle. No creamos procesos hoy,
    # pero la llamada es gratis y evita una sorpresa muy fea el dia que si.
    multiprocessing.freeze_support()
    sys.exit(main())
