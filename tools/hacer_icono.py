"""Convierte `web/icons/icon.svg` en `build/AppGiroscopio.ico`.

Windows quiere un `.ico`, y un `.ico` no es mas que varias imagenes del mismo
dibujo a distintos tamanios metidas en un solo archivo: el explorador usa la de
16 px en la lista de detalles, la de 48 en el escritorio y la de 256 en la
vista de iconos grandes. Si falta un tamanio, Windows escala el mas cercano y
se ve borroso.

Como se hace aqui:

1. Se rasteriza el SVG con Chrome/Chromium en modo headless. Es el unico
   rasterizador que se puede dar por hecho: ya hace falta un navegador para
   abrir el panel de la aplicacion.
2. Los PNG resultantes se empaquetan a mano. Los tamanios chicos van como BMP
   (el formato clasico, que entiende cualquier version de Windows y cualquier
   version de PyInstaller) y los grandes como PNG, que es lo que hacen los
   iconos de verdad para no ocupar un cuarto de mega.

Se ejecuta solo cuando se cambia el dibujo; el `.ico` va versionado en el
repositorio para que compilar no dependa de tener un navegador.

    python tools/hacer_icono.py
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

#: Tamanios que Windows pide de verdad. Por debajo de 128 en BMP, arriba en PNG.
TAMANIOS_BMP = (16, 24, 32, 48, 64)
TAMANIOS_PNG = (128, 256)

#: Pixeles de mas que se le piden a la ventana del navegador para que su
#: barra no se coma la pagina. Ver `rasterizar()`.
HOLGURA = 300

NAVEGADORES = (
    "chromium", "chromium-browser", "google-chrome", "google-chrome-stable",
    "chrome", "msedge",
)


def buscar_navegador() -> str:
    """Chrome o Chromium, mirando primero donde lo deja Playwright."""
    explicito = os.environ.get("APPGIRO_CHROMIUM")
    if explicito and Path(explicito).exists():
        return explicito

    base = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/opt/pw-browsers"))
    if base.is_dir():
        for patron in ("chromium-*/chrome-linux/chrome", "chromium-*/chrome-win/chrome.exe"):
            for ruta in sorted(base.glob(patron), reverse=True):
                return str(ruta)

    for nombre in NAVEGADORES:
        encontrado = shutil.which(nombre)
        if encontrado:
            return encontrado
    raise SystemExit(
        "No encontre Chrome ni Chromium para rasterizar el SVG.\n"
        "Instala uno, o pasa la ruta en la variable APPGIRO_CHROMIUM."
    )


def rasterizar(navegador: str, svg: Path, lado: int, carpeta: Path) -> tuple[int, int, bytes]:
    """Dibuja el SVG a `lado`x`lado` px y devuelve (ancho, alto, pixeles RGBA).

    El dibujo se hace de cero a cada tamanio en vez de reducir una imagen
    grande: son formas vectoriales, y trazarlas directamente a 16 px sale mucho
    mas nitido que encoger una de 256.

    El detalle feo: `--window-size` mide la **ventana**, no la pagina, y el
    navegador se queda con unas decenas de pixeles para su propia barra. Si se
    pide una ventana de 32x32 la pagina acaba midiendo 32x1 y el icono sale
    cortado (esto paso de verdad al escribir el programa). La solucion es pedir
    una ventana con holgura de sobra y quedarse con la esquina de arriba a la
    izquierda, que es donde queda el dibujo.
    """
    ventana = lado + HOLGURA
    captura = carpeta / f"raster{lado}.png"
    pagina = carpeta / f"raster{lado}.html"
    pagina.write_text(
        "<!DOCTYPE html><meta charset=utf-8>"
        "<style>html,body{margin:0;padding:0;background:transparent}"
        f"svg{{display:block;width:{lado}px;height:{lado}px}}</style>"
        + svg.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    orden = [
        navegador, "--headless", "--disable-gpu", "--no-sandbox",
        "--force-device-scale-factor=1",
        "--default-background-color=00000000",
        f"--window-size={ventana},{ventana}",
        f"--screenshot={captura}",
        pagina.as_uri(),
    ]
    hecho = subprocess.run(orden, capture_output=True, text=True, timeout=120)
    if not captura.exists():
        raise SystemExit(f"la captura de {lado}px fallo:\n{hecho.stderr[-800:]}")

    ancho, alto, rgba = leer_png(captura.read_bytes())
    if ancho < lado or alto < lado:
        raise SystemExit(f"la captura salio de {ancho}x{alto}, mas chica que {lado}px")

    recorte = recortar(ancho, rgba, lado)
    # Si la ultima fila del recorte esta vacia es que el navegador volvio a
    # comerse la pagina y estariamos guardando un icono a medias.
    ultima = recorte[(lado - 1) * lado * 4:]
    if not any(ultima[i] > 8 for i in range(3, len(ultima), 4)):
        raise SystemExit(
            f"el dibujo de {lado}px sale cortado por abajo: sube HOLGURA "
            f"(ahora {HOLGURA})"
        )
    return lado, lado, recorte


def recortar(ancho_origen: int, rgba: bytes, lado: int) -> bytes:
    """Se queda con el cuadrado de `lado` px de la esquina superior izquierda."""
    salida = bytearray()
    for y in range(lado):
        inicio = y * ancho_origen * 4
        salida += rgba[inicio:inicio + lado * 4]
    return bytes(salida)


# ── Lectura de PNG ──────────────────────────────────────────────────────
def leer_png(datos: bytes) -> tuple[int, int, bytes]:
    """PNG RGBA de 8 bits -> (ancho, alto, pixeles RGBA sin filtros).

    Es un decodificador minimo a proposito: solo tiene que entender lo que
    produce Chrome, que siempre es RGBA de 8 bits sin entrelazar.
    """
    if datos[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("no es un PNG")

    pos, ancho, alto, comprimido = 8, 0, 0, bytearray()
    while pos < len(datos):
        largo = struct.unpack(">I", datos[pos:pos + 4])[0]
        tipo = datos[pos + 4:pos + 8]
        cuerpo = datos[pos + 8:pos + 8 + largo]
        pos += 12 + largo                      # 4 largo + 4 tipo + cuerpo + 4 crc
        if tipo == b"IHDR":
            ancho, alto, prof, color, _, _, entrelazado = struct.unpack(">IIBBBBB", cuerpo)
            if (prof, color, entrelazado) != (8, 6, 0):
                raise ValueError(f"PNG no soportado: profundidad {prof}, color {color}")
        elif tipo == b"IDAT":
            comprimido += cuerpo
        elif tipo == b"IEND":
            break

    crudo = zlib.decompress(bytes(comprimido))
    return ancho, alto, desfiltrar(crudo, ancho, alto)


def desfiltrar(crudo: bytes, ancho: int, alto: int) -> bytes:
    """Deshace los filtros por fila del PNG (cada fila lleva su tipo delante)."""
    bpp, paso = 4, ancho * 4
    salida = bytearray(alto * paso)
    pos = 0
    for y in range(alto):
        filtro = crudo[pos]
        pos += 1
        fila = bytearray(crudo[pos:pos + paso])
        pos += paso
        arriba = salida[(y - 1) * paso:y * paso] if y else bytes(paso)

        for x in range(paso):
            izq = fila[x - bpp] if x >= bpp else 0
            arr = arriba[x]
            diag = arriba[x - bpp] if x >= bpp else 0
            if filtro == 1:                     # Sub
                fila[x] = (fila[x] + izq) & 0xFF
            elif filtro == 2:                   # Up
                fila[x] = (fila[x] + arr) & 0xFF
            elif filtro == 3:                   # Average
                fila[x] = (fila[x] + (izq + arr) // 2) & 0xFF
            elif filtro == 4:                   # Paeth
                p = izq + arr - diag
                pa, pb, pc = abs(p - izq), abs(p - arr), abs(p - diag)
                mejor = izq if (pa <= pb and pa <= pc) else (arr if pb <= pc else diag)
                fila[x] = (fila[x] + mejor) & 0xFF
            elif filtro != 0:
                raise ValueError(f"filtro PNG desconocido: {filtro}")
        salida[y * paso:(y + 1) * paso] = fila
    return bytes(salida)


def escribir_png(ancho: int, alto: int, rgba: bytes) -> bytes:
    """RGBA -> PNG. Solo hace falta para volver a guardar el recorte."""
    crudo = bytearray()
    for y in range(alto):
        crudo.append(0)                       # filtro 0: la fila va tal cual
        crudo += rgba[y * ancho * 4:(y + 1) * ancho * 4]

    def trozo(tipo: bytes, cuerpo: bytes) -> bytes:
        return (struct.pack(">I", len(cuerpo)) + tipo + cuerpo
                + struct.pack(">I", zlib.crc32(tipo + cuerpo)))

    return (
        b"\x89PNG\r\n\x1a\n"
        + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0))
        + trozo(b"IDAT", zlib.compress(bytes(crudo), 9))
        + trozo(b"IEND", b"")
    )


# ── Escritura del ICO ───────────────────────────────────────────────────
def a_bmp(ancho: int, alto: int, rgba: bytes) -> bytes:
    """Imagen dentro de un ICO al estilo clasico: cabecera DIB + BGRA + mascara.

    Dos rarezas del formato, las dos historicas: las filas van de abajo hacia
    arriba, y la cabecera miente sobre el alto (dice el doble) porque cuenta
    tambien la mascara de transparencia en blanco y negro que va detras. Esa
    mascara ya no la usa nadie —el canal alfa hace el trabajo— pero tiene que
    estar, aunque sea toda a cero.
    """
    pixeles = bytearray()
    for y in range(alto - 1, -1, -1):
        fila = rgba[y * ancho * 4:(y + 1) * ancho * 4]
        for x in range(0, len(fila), 4):
            r, g, b, a = fila[x:x + 4]
            pixeles += bytes((b, g, r, a))

    # La mascara se rellena por filas alineadas a 4 bytes, como todo en BMP.
    bytes_mascara = ((ancho + 31) // 32) * 4 * alto

    cabecera = struct.pack(
        "<IiiHHIIiiII",
        40,             # tamanio de esta cabecera
        ancho, alto * 2,
        1, 32,          # planos, bits por pixel
        0,              # sin compresion
        len(pixeles) + bytes_mascara,
        0, 0, 0, 0,     # resolucion y paleta: nada que declarar
    )
    return cabecera + bytes(pixeles) + bytes(bytes_mascara)


def escribir_ico(imagenes: list[tuple[int, bytes]], destino: Path) -> None:
    """Junta las imagenes en un .ico. `imagenes` es [(lado, datos), ...]."""
    entradas, cuerpos = bytearray(), bytearray()
    desplazamiento = 6 + 16 * len(imagenes)

    for lado, datos in imagenes:
        entradas += struct.pack(
            "<BBBBHHII",
            lado if lado < 256 else 0,   # 256 se escribe como 0: el campo es de un byte
            lado if lado < 256 else 0,
            0, 0,                        # colores de paleta, reservado
            1, 32,                       # planos, bits por pixel
            len(datos), desplazamiento,
        )
        cuerpos += datos
        desplazamiento += len(datos)

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(struct.pack("<HHH", 0, 1, len(imagenes)) + entradas + cuerpos)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera el icono de Windows desde el SVG")
    parser.add_argument("--svg", type=Path, default=RAIZ / "web/icons/icon.svg")
    parser.add_argument("--salida", type=Path, default=RAIZ / "build/AppGiroscopio.ico")
    args = parser.parse_args(argv)

    if not args.svg.is_file():
        raise SystemExit(f"no existe el dibujo: {args.svg}")

    navegador = buscar_navegador()
    print(f"  rasterizando con {navegador}")

    imagenes: list[tuple[int, bytes]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for lado in sorted(set(TAMANIOS_BMP) | set(TAMANIOS_PNG)):
            ancho, alto, rgba = rasterizar(navegador, args.svg, lado, Path(tmp))
            if lado in TAMANIOS_PNG:
                datos, clase = escribir_png(ancho, alto, rgba), "PNG"
            else:
                datos, clase = a_bmp(ancho, alto, rgba), "BMP"
            imagenes.append((lado, datos))
            opacos = sum(1 for i in range(3, len(rgba), 4) if rgba[i] > 8)
            print(f"  {lado:>3}px  {clase}  {len(datos):>7,} bytes"
                  f"  ({100 * opacos // (ancho * alto)}% pintado)")

    escribir_ico(imagenes, args.salida)
    print(f"\n  {args.salida.relative_to(RAIZ)}  ({args.salida.stat().st_size:,} bytes, "
          f"{len(imagenes)} tamanios)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
