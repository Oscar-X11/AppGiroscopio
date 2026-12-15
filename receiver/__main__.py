"""Arranque del receptor de AppGiroscopio.

    python -m receiver                  arranca con la configuracion guardada
    python -m receiver --port 8443      cambia el puerto
    python -m receiver --backend dummy  prueba sin driver de mando virtual
    python -m receiver --no-tls         HTTP plano (sin sensores en el celular)
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import platform
import socket
import sys
from pathlib import Path

from aiohttp import web

from .certs import build_ssl_context, ensure_certificate
from .netinfo import local_ips, primary_ip, render_qr, start_discovery
from .server import Receiver, ReceiverConfig

DEFAULT_USER_DIR = Path.home() / ".appgiroscopio"

BANNER = r"""
   _              ___ _                            _
  /_\  _ __  _ __/ __(_)_ __ ___  ___  ___ ___ _ __(_) ___
 //_\\| '_ \| '_ \ |  _| | '__/ _ \/ __|/ __/ _ \ '_ \ |/ _ \
/  _  \ |_) | |_) | |_| | | | (_) \__ \ (_| (_) | |_) | | (_) |
\_/ \_/ .__/| .__/\____|_|  \___/|___/\___\___/| .__/|_|\___/
      |_|   |_|         tu celular es el mando |_|
"""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="receiver", description="Receptor de AppGiroscopio")
    parser.add_argument("--port", type=int, help="puerto TCP (por defecto 8443)")
    parser.add_argument("--host", help="interfaz de escucha (por defecto 0.0.0.0)")
    parser.add_argument("--name", dest="pc_name", help="nombre que ve el celular")
    parser.add_argument(
        "--backend",
        choices=["auto", "vigem", "uinput", "dummy"],
        help="backend del mando virtual",
    )
    parser.add_argument("--profile", dest="profile_id", help="id del perfil de juego inicial")
    parser.add_argument(
        "--multi",
        dest="multi_controller",
        action="store_true",
        default=None,
        help="cada celular conectado es un mando distinto",
    )
    parser.add_argument(
        "--min-press",
        dest="min_press_ms",
        type=int,
        help="duracion minima de una pulsacion en ms (por defecto 60; 0 la desactiva)",
    )
    parser.add_argument("--no-tls", action="store_true", help="servir por HTTP (sin sensores)")
    parser.add_argument("--no-qr", action="store_true", help="no dibujar el codigo QR")
    parser.add_argument("--user-dir", type=Path, default=DEFAULT_USER_DIR)
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def _default_pc_name() -> str:
    with contextlib.suppress(Exception):
        name = socket.gethostname()
        if name:
            return name
    return "Mi PC"


async def run(args: argparse.Namespace) -> int:
    config = ReceiverConfig.load(
        args.user_dir,
        port=args.port,
        host=args.host,
        pc_name=args.pc_name,
        backend=args.backend,
        profile_id=args.profile_id,
        multi_controller=args.multi_controller,
        min_press_ms=args.min_press_ms,
    )
    if config.pc_name == "Mi PC":
        config.pc_name = _default_pc_name()
    config.save()

    receiver = Receiver(config)
    try:
        receiver.start_pad()
    except Exception as exc:
        print(f"\n  [X] No se pudo crear el mando virtual: {exc}\n")
        return 1

    scheme = "http" if args.no_tls else "https"
    ssl_context = None
    if not args.no_tls:
        cert_path = args.user_dir / "cert.pem"
        key_path = args.user_dir / "key.pem"
        hostnames = local_ips() + ["localhost"]
        try:
            ensure_certificate(cert_path, key_path, hostnames)
            ssl_context = build_ssl_context(cert_path, key_path)
        except Exception as exc:
            print(f"\n  [X] No se pudo preparar el certificado HTTPS: {exc}")
            print("      Puedes arrancar con --no-tls, pero el celular no")
            print("      te dara acceso al giroscopio en ese modo.\n")
            return 1

    app = receiver.build_app()
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, config.host, config.port, ssl_context=ssl_context)
    try:
        await site.start()
    except OSError as exc:
        print(f"\n  [X] No se pudo escuchar en {config.host}:{config.port}: {exc}")
        print("      Probablemente el puerto esta ocupado. Usa --port 8444.\n")
        await runner.cleanup()
        receiver.stop_pad()
        return 1

    ip = primary_ip()
    url = f"{scheme}://{ip}:{config.port}/"
    receiver.public_url = url
    receiver.all_urls = [f"{scheme}://{h}:{config.port}/" for h in local_ips()]

    discovery = None
    if config.discovery:
        discovery = await start_discovery(config.pc_name, url)

    _print_startup(config, receiver, receiver.pairing_url, show_qr=not args.no_qr, tls=not args.no_tls)

    stop = asyncio.Event()
    try:
        await stop.wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        print("\n  Cerrando receptor...")
        if discovery is not None:
            discovery.close()
        await runner.cleanup()
        receiver.stop_pad()
    return 0


def _print_startup(config: ReceiverConfig, receiver: Receiver, url: str, *, show_qr: bool, tls: bool) -> None:
    pad_backend = receiver.pad.backend if receiver.pad else "?"
    print(BANNER)
    print(f"  PC            {config.pc_name}")
    print(f"  Mando virtual {pad_backend}")
    print(f"  Perfil        {receiver.profile.name}")
    print(f"  Modo multi    {'si' if config.multi_controller else 'no'}")
    print(f"  Pulsacion min {config.min_press_ms} ms")
    print()
    print("  Abre esta direccion en el navegador de tu celular:")
    print(f"      {url}")
    other = [f"{'https' if tls else 'http'}://{h}:{config.port}/" for h in local_ips()[1:]]
    other = [f"{u}?t={receiver.token}" for u in other]
    if other:
        print("  Otras interfaces: " + ", ".join(other))
    print()

    if tls:
        print("  El certificado es autofirmado: el navegador va a decir")
        print("  \"conexion no privada\". Toca Avanzado -> Continuar. Es tu")
        print("  propia PC y hace falta para que el giroscopio funcione.")
        print()
    else:
        print("  [!] Modo --no-tls: el navegador NO dara acceso al giroscopio.")
        print()

    if show_qr:
        qr = render_qr(url)
        if qr:
            print(qr)
            print()
        else:
            print("  (instala 'qrcode' para ver el QR desde aqui)\n")

    if pad_backend == "dummy":
        print("  [!] Backend 'dummy': los juegos NO van a ver un mando.")
        if platform.system() == "Windows":
            print("      Instala ViGEmBus y 'pip install vgamepad'.")
        elif platform.system() == "Linux":
            print("      Necesitas acceso a /dev/uinput y 'pip install evdev'.")
        print()

    print("  Ctrl+C para salir.")
    print("  " + "-" * 60)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="  [%(levelname)s] %(message)s",
    )
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
