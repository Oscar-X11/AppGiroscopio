"""Punto de entrada de escritorio: AppGiroscopio como programa normal.

Diferencias con `python -m receiver`, que es la version de terminal:

* Comprueba el driver del mando virtual al arrancar y ofrece instalarlo.
* Abre su propio panel en una ventana **sin barra de navegador**, usando el
  modo aplicacion de Chrome o Edge. Se ve y se cierra como cualquier programa.
* No hace falta consola: se sale desde el boton del panel.

Sobre lo de usar el navegador como ventana
------------------------------------------
La alternativa era una interfaz nativa con Tkinter. El navegador gana aqui
porque el panel comparte estilo y codigo con lo que ya sirve el receptor (la
pagina de perfiles, el diagnostico), no agrega dependencias al empaquetado y se
ve igual en cualquier Windows. Con `--app=URL` el navegador abre una ventana sin
pestanias ni barra de direcciones: por fuera es una aplicacion mas.
"""

from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import platform
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from aiohttp import web

from . import __version__, driver
from .certs import build_ssl_context, ensure_certificate
from .netinfo import local_ips, primary_ip, start_discovery
from .server import Receiver, ReceiverConfig

log = logging.getLogger(__name__)

DEFAULT_USER_DIR = Path.home() / ".appgiroscopio"
TITULO = "AppGiroscopio"

#: Marca que deja el programa mientras corre. El instalador la busca (AppMutex
#: en instalador.iss) para saber que hay una copia abierta.
MUTEX = "AppGiroscopioInstancia"

#: Donde suelen estar Chrome y Edge. Se busca en este orden.
NAVEGADORES = [
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
]

# Constantes de MessageBoxW
_MB_YESNO = 0x04
_MB_ICONWARNING = 0x30
_MB_ICONINFO = 0x40
_MB_ICONERROR = 0x10
_IDYES = 6


# ── Dialogos ────────────────────────────────────────────────────────────
def _mensaje(texto: str, icono: int = _MB_ICONINFO) -> None:
    """Aviso al usuario, con o sin consola."""
    if platform.system() == "Windows":
        ctypes.windll.user32.MessageBoxW(0, texto, TITULO, icono)
    else:
        print(f"\n[{TITULO}] {texto}\n")


def _preguntar(texto: str) -> bool:
    if platform.system() == "Windows":
        respuesta = ctypes.windll.user32.MessageBoxW(0, texto, TITULO, _MB_YESNO | _MB_ICONWARNING)
        return respuesta == _IDYES
    return input(f"\n[{TITULO}] {texto}\n¿Continuar? [s/N] ").strip().lower().startswith("s")


def marcar_instancia() -> None:
    """Deja una marca visible para el instalador mientras el programa corre.

    Sin esto, el instalador solo puede recurrir al Administrador de reinicio de
    Windows, que cierra programas pidiendoselo a sus ventanas. Esta aplicacion
    no tiene ventana propia, asi que ese mecanismo falla y el usuario se queda
    mirando un error que no explica nada ni le dice que hacer.

    Se ponen las dos marcas a proposito: la de la sesion, que es la que ve el
    instalador aunque este elevado por UAC (la elevacion no cambia de sesion),
    y la global, que hace falta si hay varias sesiones abiertas y que un usuario
    normal no siempre tiene permiso de crear. Que falle la segunda no importa.
    """
    if platform.system() != "Windows":
        return
    for nombre in (MUTEX, f"Global\\{MUTEX}"):
        try:
            # El identificador no se cierra a proposito: la marca vive mientras
            # viva el proceso, que es justo lo que se quiere decir.
            ctypes.windll.kernel32.CreateMutexW(None, False, nombre)
        except Exception as exc:                                    # noqa: BLE001
            log.debug("no se pudo crear la marca %s: %s", nombre, exc)


# ── Driver del mando virtual ────────────────────────────────────────────
def asegurar_driver() -> bool:
    """Comprueba el driver y, si falta, ofrece instalarlo.

    Devuelve si quedo listo. Que devuelva False no es motivo para no arrancar:
    la app sirve igual para conectar el celular y ajustar todo; simplemente los
    juegos no veran un mando hasta que el driver este.
    """
    if platform.system() != "Windows":
        return True
    if driver.esta_instalado():
        return True

    quiere = _preguntar(
        "Falta el driver ViGEmBus.\n\n"
        "Es lo que crea el mando virtual que ven los juegos. Sin el, la app "
        "funciona pero ningun juego detectara un mando.\n\n"
        "¿Descargarlo e instalarlo ahora?\n"
        "Se baja del repositorio oficial del driver y Windows pedira permiso "
        "de administrador."
    )
    if not quiere:
        return False

    try:
        lanzamiento = driver.buscar_lanzamiento()
    except driver.DriverError as exc:
        _mensaje(
            f"No se pudo consultar la ultima version del driver.\n\n{exc}\n\n"
            f"Puedes instalarlo a mano desde:\n{driver.RELEASES_PAGE}",
            _MB_ICONERROR,
        )
        return False

    confirma = _preguntar(
        f"Se va a descargar e instalar:\n\n"
        f"    {lanzamiento.nombre}\n"
        f"    version {lanzamiento.version}  ({lanzamiento.tamanio_legible})\n\n"
        f"Desde:\n{lanzamiento.url}\n\n¿Continuar?"
    )
    if not confirma:
        return False

    try:
        instalador = driver.descargar(lanzamiento)
        driver.instalar(instalador)
    except driver.DriverError as exc:
        _mensaje(
            f"No se pudo instalar el driver.\n\n{exc}\n\n"
            f"Puedes hacerlo a mano desde:\n{driver.RELEASES_PAGE}",
            _MB_ICONERROR,
        )
        return False

    if driver.esta_instalado():
        return True

    _mensaje(
        "El driver se instalo pero Windows todavia no lo ve.\n\n"
        "Suele bastar con reiniciar la PC. Despues vuelve a abrir AppGiroscopio."
    )
    return False


# ── Ventana ─────────────────────────────────────────────────────────────
def buscar_navegador(candidatos: list[str] | None = None) -> str | None:
    """Primer Chrome o Edge que exista, para abrir la ventana sin barras."""
    for plantilla in candidatos if candidatos is not None else NAVEGADORES:
        ruta = Path(os.path.expandvars(plantilla))
        # Si la variable de entorno no existe, expandvars la deja tal cual y la
        # ruta seguiria teniendo un '%': eso no es un archivo real.
        if "%" in str(ruta):
            continue
        if ruta.is_file():
            return str(ruta)

    for nombre in ("chrome", "msedge", "chromium", "google-chrome"):
        encontrado = shutil.which(nombre)
        if encontrado:
            return encontrado
    return None


def abrir_panel(url: str, perfil_dir: Path) -> subprocess.Popen | None:
    """Abre el panel en una ventana de aplicacion, o en el navegador normal.

    Devuelve el proceso del navegador cuando se pudo abrir la ventana propia,
    para que quien llama pueda enterarse de que la cerraron. Devuelve None si
    hubo que caer al navegador por defecto, porque entonces la ventana es una
    pestania mas de la sesion del usuario y cerrarla no significa nada.
    """
    navegador = buscar_navegador()
    if navegador is None:
        webbrowser.open(url)
        return None

    orden = [
        navegador,
        f"--app={url}",
        "--window-size=860,820",
        # Perfil propio para que la ventana no herede las pestanias ni las
        # extensiones del navegador del usuario, y no aparezca como una ventana
        # mas de su sesion de trabajo.
        f"--user-data-dir={perfil_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        # El certificado es autofirmado y de esta misma maquina; sin esto la
        # ventana se abriria en una pantalla de advertencia.
        "--ignore-certificate-errors",
    ]
    try:
        return subprocess.Popen(orden, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    except OSError as exc:
        log.warning("no se pudo abrir la ventana de aplicacion: %s", exc)
        webbrowser.open(url)
        return None


#: Si el navegador se cierra antes de esto, se entiende que cedio el trabajo a
#: otro proceso suyo y no que el usuario cerro la ventana.
GRACIA_VENTANA = 10.0


async def vigilar_ventana(proceso: subprocess.Popen, cerrar) -> None:
    """Cierra la aplicacion cuando el usuario cierra la ventana del panel.

    El receptor no tiene ventana propia: la ventana es el navegador. Sin esto,
    cerrarla con la X dejaba el proceso corriendo para siempre, invisible, sin
    icono en ninguna parte y sin forma de pararlo que no fuera el Administrador
    de tareas. Peor todavia: el instalador tampoco podia cerrarlo para
    actualizar, porque Windows cierra programas pidiendoselo a sus ventanas y
    este no tenia ninguna.

    Lo de la gracia inicial: un navegador puede arrancar y enseguida pasarle el
    trabajo a otro proceso suyo, terminando el que lanzamos. Eso no es que el
    usuario haya cerrado nada, asi que si muere tan pronto se deja de vigilar en
    vez de cerrar la aplicacion en la cara de quien la acaba de abrir.
    """
    arranque = time.monotonic()
    while proceso.poll() is None:
        await asyncio.sleep(1.0)

    if time.monotonic() - arranque < GRACIA_VENTANA:
        log.warning(
            "el navegador termino en %.1fs; se deja de vigilar la ventana",
            time.monotonic() - arranque,
        )
        return

    log.info("se cerro la ventana del panel: cerrando AppGiroscopio")
    cerrar()


#: Cuanto se espera a que el puerto se libere. Cubre el caso de cerrar la
#: ventana y volver a abrir enseguida: la copia anterior tarda un momento en
#: soltar el socket.
ESPERA_PUERTO = 8.0

#: Si el puerto de siempre esta ocupado por otra cosa, cuantos se prueban.
PUERTOS_ALTERNATIVOS = 4


async def instancia_abierta(puerto: int, timeout: float = 1.5) -> bool:
    """¿Hay ya un AppGiroscopio escuchando en este puerto?

    Que algo conteste no basta: podria ser cualquier otro programa. Se mira la
    firma que pone `/api/status`.
    """
    import aiohttp

    try:
        conector = aiohttp.TCPConnector(ssl=False)
        async with aiohttp.ClientSession(connector=conector) as sesion:
            async with sesion.get(
                f"https://127.0.0.1:{puerto}/api/status",
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as respuesta:
                datos = await respuesta.json()
    except Exception:                                           # noqa: BLE001
        return False
    return isinstance(datos, dict) and datos.get("app") == "AppGiroscopio"


async def escuchar(runner: web.AppRunner, host: str, puerto: int, contexto) -> tuple:
    """Levanta el servidor. Devuelve (sitio, puerto) o lanza el ultimo error.

    El puerto puede estar ocupado por tres motivos distintos y no se tratan
    igual: si es la copia anterior terminando de cerrarse, basta con esperar
    unos segundos; si es otro programa, se prueba el puerto siguiente antes de
    darse por vencido. Antes se rendia al primer intento y el usuario solo veia
    un numero de error de Windows.
    """
    limite = time.monotonic() + ESPERA_PUERTO
    ultimo: OSError | None = None
    espera = 0.4

    while True:
        sitio = web.TCPSite(runner, host, puerto, ssl_context=contexto)
        try:
            await sitio.start()
            return sitio, puerto
        except OSError as exc:
            ultimo = exc
            if time.monotonic() >= limite:
                break
            log.info("el puerto %d sigue ocupado; reintentando", puerto)
            await asyncio.sleep(espera)
            espera = min(espera * 1.5, 2.0)

    for extra in range(1, PUERTOS_ALTERNATIVOS + 1):
        sitio = web.TCPSite(runner, host, puerto + extra, ssl_context=contexto)
        try:
            await sitio.start()
            log.warning("el puerto %d esta ocupado; se usa el %d", puerto, puerto + extra)
            return sitio, puerto + extra
        except OSError as exc:
            ultimo = exc

    raise ultimo if ultimo else OSError("no se pudo escuchar en ningun puerto")


# ── Arranque ────────────────────────────────────────────────────────────
async def correr(user_dir: Path, abrir_ventana: bool = True) -> int:
    config = ReceiverConfig.load(user_dir)
    if config.pc_name == "Mi PC":
        import socket
        config.pc_name = socket.gethostname() or "Mi PC"
    config.save()

    # Abrir el programa dos veces no deberia dar un error: lo que espera
    # cualquiera es que reaparezca la ventana de la copia que ya estaba. Se
    # comprueba antes de tocar nada mas, para no crear un mando virtual ni un
    # certificado que se van a tirar en dos lineas.
    if await instancia_abierta(config.port):
        log.info("ya hay una copia abierta en el puerto %d", config.port)
        if abrir_ventana:
            abrir_panel(f"https://127.0.0.1:{config.port}/panel.html", user_dir / "ventana")
        else:
            _mensaje(f"AppGiroscopio ya esta abierto en el puerto {config.port}.")
        return 0

    receptor = Receiver(config)
    receptor.start_pad()

    cert = user_dir / "cert.pem"
    llave = user_dir / "key.pem"
    try:
        ensure_certificate(cert, llave, local_ips() + ["localhost"])
        contexto = build_ssl_context(cert, llave)
    except Exception as exc:
        _mensaje(f"No se pudo preparar el certificado HTTPS.\n\n{exc}", _MB_ICONERROR)
        return 1

    app = receptor.build_app()
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        _, puerto = await escuchar(runner, config.host, config.port, contexto)
    except OSError as exc:
        _mensaje(
            f"No se pudo escuchar en el puerto {config.port} ni en los "
            f"{PUERTOS_ALTERNATIVOS} siguientes.\n\n{exc}\n\n"
            "Otro programa los esta usando. Cambia el puerto en la "
            "configuracion, o cierra ese programa.",
            _MB_ICONERROR,
        )
        await runner.cleanup()
        receptor.stop_pad()
        return 1

    esquema = "https"
    # Puede no ser el que pedimos: `escuchar` se cambia de puerto si el de
    # siempre esta ocupado. Todo lo que se enseña (el QR, la direccion del
    # panel) tiene que salir del que de verdad quedo escuchando.
    config.port = puerto
    receptor.public_url = f"{esquema}://{primary_ip()}:{puerto}/"
    receptor.all_urls = [f"{esquema}://{h}:{puerto}/" for h in local_ips()]

    salir = asyncio.Event()
    receptor.on_quit = salir.set

    descubrimiento = None
    if config.discovery:
        descubrimiento = await start_discovery(config.pc_name, receptor.public_url)

    vigilante = None
    if abrir_ventana:
        # El panel se sirve desde la propia maquina: por localhost, que siempre
        # esta, aunque la PC cambie de red mientras tanto.
        ventana = abrir_panel(f"{esquema}://127.0.0.1:{puerto}/panel.html",
                              user_dir / "ventana")
        if ventana is not None:
            vigilante = asyncio.create_task(vigilar_ventana(ventana, salir.set))

    log.info("AppGiroscopio %s en %s", __version__, receptor.public_url)
    try:
        await salir.wait()
    finally:
        if vigilante is not None:
            vigilante.cancel()
        if descubrimiento is not None:
            descubrimiento.close()
        await runner.cleanup()
        receptor.stop_pad()
    return 0


def _configurar_registro(user_dir: Path) -> None:
    """A un archivo cuando es el .exe, a la consola cuando es el codigo.

    Quedarse sin registro es un fastidio; no abrir la aplicacion, no. Por eso
    si el archivo no se puede escribir se sigue igual, sin el.
    """
    destino = str(user_dir / "appgiroscopio.log") if getattr(sys, "frozen", False) else None
    formato = "  [%(levelname)s] %(message)s"
    try:
        logging.basicConfig(level=logging.INFO, format=formato, filename=destino)
    except OSError as exc:
        logging.basicConfig(level=logging.INFO, format=formato)
        log.warning("no se pudo escribir el registro en %s: %s", destino, exc)


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="AppGiroscopio", add_help=True)
    parser.add_argument("--user-dir", type=Path, default=DEFAULT_USER_DIR)
    parser.add_argument("--sin-ventana", action="store_true",
                        help="no abrir el panel (util para probar)")
    parser.add_argument("--saltar-driver", action="store_true",
                        help="no comprobar el driver del mando virtual")
    args = parser.parse_args(argv)

    # La carpeta va PRIMERO. `basicConfig` abre el archivo de registro al
    # vuelo, y si el directorio no existe revienta antes de que arranque nada.
    # En una PC recien instalada no existe, asi que la aplicacion se moria al
    # primer doble clic y —al no tener consola— sin decir una palabra.
    try:
        args.user_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        _mensaje(
            f"No se pudo crear la carpeta de configuracion:\n\n"
            f"{args.user_dir}\n\n{exc}",
            _MB_ICONERROR,
        )
        return 1

    _configurar_registro(args.user_dir)
    marcar_instancia()
    if not args.saltar_driver:
        asegurar_driver()

    try:
        return asyncio.run(correr(args.user_dir, abrir_ventana=not args.sin_ventana))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
