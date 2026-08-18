# -*- mode: python ; coding: utf-8 -*-
"""Receta de PyInstaller: del codigo fuente a `dist/AppGiroscopio/`.

    pyinstaller build/AppGiroscopio.spec --noconfirm

Se compila en carpeta (`onedir`) y no en un unico `.exe` (`onefile`) porque un
onefile se descomprime entero en la carpeta temporal cada vez que se abre: son
uno o dos segundos de espera en cada arranque y, peor, muchos antivirus miran
con lupa a un ejecutable que se copia solo en %TEMP%. La carpeta la esconde el
instalador de todas formas, y para repartir a mano esta el ZIP que arma
`build.ps1`.

Este archivo lo ejecuta PyInstaller como codigo Python, asi que se puede
calcular lo que haga falta antes de declarar el paquete.
"""

import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

RAIZ = Path(SPECPATH).parent          # SPECPATH lo define PyInstaller
ICONO = RAIZ / "build" / "AppGiroscopio.ico"

# La version sale de un solo sitio, `receiver/__init__.py`. Se lee con una
# expresion regular en vez de importando el paquete: importar arrastraria
# aiohttp y todo lo demas dentro del proceso que esta compilando.
VERSION = re.search(
    r'__version__\s*=\s*"([^"]+)"',
    (RAIZ / "receiver" / "__init__.py").read_text(encoding="utf-8"),
).group(1)

# ── Lo que hay que llevarse dentro ──────────────────────────────────────
# Las rutas de destino tienen que coincidir con lo que espera
# `receiver/recursos.py`, que las cuelga de la carpeta donde PyInstaller
# descomprime todo.
datos = [
    (str(RAIZ / "web"), "web"),
    (str(RAIZ / "receiver" / "profiles"), "receiver/profiles"),
]
binarios = []
ocultos = ["receiver.app", "receiver.driver"]

# vgamepad carga un DLL propio (ViGEmClient.dll) al importarse, y ese DLL no
# aparece en ningun `import`: sin recogerlo a mano el .exe compila bien y luego
# falla al arrancar. En Linux el paquete no existe y no pasa nada.
try:
    vg_datos, vg_binarios, vg_ocultos = collect_all("vgamepad")
    datos += vg_datos
    binarios += vg_binarios
    ocultos += vg_ocultos
except Exception as exc:                                    # noqa: BLE001
    print(f"[spec] sin vgamepad ({exc}); el .exe no traera el mando virtual")

# Peso muerto: nada de esto se usa y todo junto son decenas de megas.
sobra = [
    "tkinter", "unittest", "pydoc", "doctest", "test",
    "numpy", "matplotlib", "PIL", "pytest", "setuptools", "pip",
    "evdev",                                    # solo Linux
]

# ── Datos que Windows enseña en Propiedades del archivo ─────────────────
# Un ejecutable sin esto sale como "programa desconocido" en el aviso de
# SmartScreen y con las propiedades en blanco.
partes = (VERSION.split(".") + ["0", "0", "0", "0"])[:4]
numero = ", ".join(str(int(p) if p.isdigit() else 0) for p in partes)
version_txt = Path(workpath) / "version_info.txt"
version_txt.parent.mkdir(parents=True, exist_ok=True)
version_txt.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({numero}), prodvers=({numero}),
                    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040a04b0', [
        StringStruct('CompanyName', 'AppGiroscopio'),
        StringStruct('FileDescription', 'Convierte tu celular en un mando para PC'),
        StringStruct('FileVersion', '{VERSION}'),
        StringStruct('InternalName', 'AppGiroscopio'),
        StringStruct('LegalCopyright', 'Licencia MIT'),
        StringStruct('OriginalFilename', 'AppGiroscopio.exe'),
        StringStruct('ProductName', 'AppGiroscopio'),
        StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1034, 1200])]),
  ]
)
""", encoding="utf-8")

# ── Paquete ─────────────────────────────────────────────────────────────
a = Analysis(
    [str(RAIZ / "appgiroscopio.py")],
    pathex=[str(RAIZ)],
    binaries=binarios,
    datas=datos,
    hiddenimports=ocultos,
    excludes=sobra,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="AppGiroscopio",
    icon=str(ICONO) if ICONO.exists() else None,
    version=str(version_txt),
    # Sin consola: es una aplicacion de ventana. Por eso `receiver/app.py` avisa
    # de los errores con cuadros de dialogo y escribe un registro en disco, en
    # vez de imprimir en una terminal que no existe.
    console=False,
    debug=False,
    strip=False,
    upx=False,                # comprimir con UPX dispara falsos positivos
)

COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False,
    name="AppGiroscopio",
)
