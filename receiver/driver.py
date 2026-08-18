"""Deteccion e instalacion guiada del driver ViGEmBus (solo Windows).

ViGEmBus es lo que crea el mando virtual: sin el, la conexion con el celular
funciona pero ningun juego ve nada. Es el escalon que mas gente pierde al
instalar, asi que la aplicacion lo comprueba al arrancar y ofrece instalarlo.

Sobre bajar y ejecutar un instalador
------------------------------------
Es una accion delicada y aqui se hace con cuidado:

* Solo se mira el repositorio oficial `nefarius/ViGEmBus`, escrito a mano en el
  codigo. No se acepta una URL de ninguna otra parte.
* La descarga tiene que venir de un dominio de GitHub por HTTPS.
* Se comprueba que lo descargado sea de verdad un ejecutable de Windows antes
  de lanzarlo.
* **Nunca se ejecuta sin que el usuario diga que si**, con la version y la
  direccion exacta a la vista.
* Siempre se puede decir que no e instalarlo a mano.
"""

from __future__ import annotations

import json
import logging
import platform
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

REPO = "nefarius/ViGEmBus"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"

#: De donde se acepta una descarga. GitHub sirve los adjuntos desde varios
#: dominios propios, y cualquier otro es motivo para no continuar.
DOMINIOS_OK = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")

#: Firma de un ejecutable de Windows. Si lo descargado no empieza asi, no es
#: un instalador y no se ejecuta.
FIRMA_PE = b"MZ"


@dataclass
class Lanzamiento:
    version: str
    nombre: str
    url: str
    tamanio: int

    @property
    def tamanio_legible(self) -> str:
        return f"{self.tamanio / 1_048_576:.1f} MB"


class DriverError(RuntimeError):
    pass


def esta_instalado() -> bool:
    """¿Esta el driver ViGEmBus presente en este Windows?"""
    if platform.system() != "Windows":
        return False

    # `sc query` es lo mas directo y no tiene efectos secundarios. El driver se
    # registra como servicio de kernel con este nombre.
    try:
        resultado = subprocess.run(
            ["sc", "query", "ViGEmBus"],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if resultado.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass

    # Respaldo: que el archivo del driver este donde deberia.
    import os
    raiz = os.environ.get("SystemRoot", r"C:\Windows")
    return (Path(raiz) / "System32" / "drivers" / "ViGEmBus.sys").exists()


def funciona() -> bool:
    """Comprobacion de verdad: ¿se puede crear un mando virtual?

    Mas lenta que `esta_instalado()` pero concluyente. El driver puede estar
    instalado y aun asi fallar (version incompatible, servicio detenido).
    """
    try:
        import vgamepad as vg
        pad = vg.VX360Gamepad()
        del pad
        return True
    except Exception as exc:
        log.debug("el mando virtual no se pudo crear: %s", exc)
        return False


def buscar_lanzamiento(timeout: float = 20) -> Lanzamiento:
    """Ultima version publicada del instalador, desde la API de GitHub."""
    peticion = urllib.request.Request(
        RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "AppGiroscopio"},
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            datos = json.load(respuesta)
    except Exception as exc:
        raise DriverError(f"no se pudo consultar la ultima version: {exc}") from exc

    version = str(datos.get("tag_name") or "?")
    for adjunto in datos.get("assets", []):
        nombre = str(adjunto.get("name", ""))
        url = str(adjunto.get("browser_download_url", ""))
        if not nombre.lower().endswith(".exe"):
            continue
        _validar_url(url)
        return Lanzamiento(version, nombre, url, int(adjunto.get("size", 0)))

    raise DriverError("la ultima version no trae un instalador .exe")


def _validar_url(url: str) -> None:
    from urllib.parse import urlparse
    partes = urlparse(url)
    if partes.scheme != "https":
        raise DriverError(f"la descarga no es HTTPS: {url}")
    if partes.hostname not in DOMINIOS_OK:
        raise DriverError(f"la descarga no viene de GitHub: {partes.hostname}")


def descargar(lanzamiento: Lanzamiento, destino: Path | None = None, timeout: float = 300) -> Path:
    """Baja el instalador y comprueba que sea un ejecutable de Windows."""
    _validar_url(lanzamiento.url)
    destino = destino or Path(tempfile.gettempdir()) / lanzamiento.nombre

    log.info("descargando %s (%s)", lanzamiento.nombre, lanzamiento.tamanio_legible)
    peticion = urllib.request.Request(
        lanzamiento.url, headers={"User-Agent": "AppGiroscopio"}
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            # La redireccion tambien tiene que quedarse dentro de GitHub.
            _validar_url(respuesta.url)
            datos = respuesta.read()
    except DriverError:
        raise
    except Exception as exc:
        raise DriverError(f"fallo la descarga: {exc}") from exc

    if not datos.startswith(FIRMA_PE):
        raise DriverError("lo descargado no es un ejecutable de Windows")
    if lanzamiento.tamanio and abs(len(datos) - lanzamiento.tamanio) > 1024:
        raise DriverError(
            f"el tamanio no coincide: {len(datos)} bytes en vez de {lanzamiento.tamanio}"
        )

    destino.write_bytes(datos)
    return destino


def instalar(instalador: Path, silencioso: bool = False) -> int:
    """Ejecuta el instalador. Windows va a pedir permiso de administrador.

    Se espera a que termine porque el siguiente paso (crear el mando virtual)
    depende de que el driver ya este puesto.
    """
    if platform.system() != "Windows":
        raise DriverError("el driver solo se instala en Windows")

    orden = [str(instalador)]
    if silencioso:
        # El instalador de ViGEmBus usa el estandar de Inno Setup.
        orden += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]

    log.info("ejecutando %s", instalador.name)
    try:
        return subprocess.run(orden, timeout=900).returncode
    except (OSError, subprocess.SubprocessError) as exc:
        raise DriverError(f"no se pudo ejecutar el instalador: {exc}") from exc
