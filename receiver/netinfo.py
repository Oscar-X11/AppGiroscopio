"""Utilidades de red: averiguar las IPs locales y anunciarse en la LAN."""

from __future__ import annotations

import asyncio
import json
import logging
import socket

log = logging.getLogger(__name__)

DISCOVERY_PORT = 45990
DISCOVERY_MAGIC = b"APPGIRO?"


def primary_ip() -> str:
    """IP de la interfaz que usaria la PC para salir a la red.

    Se abre un socket UDP hacia una direccion externa; como UDP no establece
    conexion, no se manda ni un byte, pero el sistema elige la interfaz y con
    eso sabemos la IP buena (la del WiFi/Ethernet, no 127.0.0.1).
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def local_ips() -> list[str]:
    """Todas las IPv4 locales, con la principal al frente."""
    ips: list[str] = []
    main = primary_ip()
    if main:
        ips.append(main)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except socket.gaierror:
        pass
    if "127.0.0.1" not in ips:
        ips.append("127.0.0.1")
    return ips


class DiscoveryResponder(asyncio.DatagramProtocol):
    """Responde a los sondeos UDP de la LAN con los datos del receptor.

    El cliente web no puede mandar UDP, asi que esto no lo usa la PWA; existe
    para que un cliente nativo (o un script) pueda encontrar la PC sin que el
    usuario escriba la IP a mano.
    """

    def __init__(self, pc_name: str, url: str) -> None:
        self._payload = json.dumps({"name": pc_name, "url": url}).encode("utf-8")
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self._transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if data.startswith(DISCOVERY_MAGIC) and self._transport is not None:
            self._transport.sendto(self._payload, addr)

    def error_received(self, exc: Exception) -> None:
        log.debug("error en el socket de descubrimiento: %s", exc)


async def start_discovery(pc_name: str, url: str) -> asyncio.DatagramTransport | None:
    loop = asyncio.get_running_loop()
    try:
        transport, _ = await loop.create_datagram_endpoint(
            lambda: DiscoveryResponder(pc_name, url),
            local_addr=("0.0.0.0", DISCOVERY_PORT),
            allow_broadcast=True,
        )
        return transport
    except OSError as exc:
        log.warning("no se pudo iniciar el descubrimiento en LAN: %s", exc)
        return None


def render_qr_svg(text: str, size: int = 220) -> str | None:
    """QR como SVG, para el panel de la PC.

    Se dibuja a mano en vez de usar el generador de imagenes de la libreria
    para no arrastrar Pillow: un QR son cuadrados negros, y en SVG eso es un
    solo `path`.
    """
    try:
        import qrcode
    except ImportError:
        return None

    qr = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    n = len(matrix)

    partes = []
    for y, fila in enumerate(matrix):
        x = 0
        while x < n:
            if fila[x]:
                ancho = 1
                while x + ancho < n and fila[x + ancho]:
                    ancho += 1
                partes.append(f"M{x} {y}h{ancho}v1h-{ancho}z")
                x += ancho
            else:
                x += 1

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" '
        f'width="{size}" height="{size}" shape-rendering="crispEdges">'
        f'<rect width="{n}" height="{n}" fill="#fff"/>'
        f'<path d="{"".join(partes)}" fill="#000"/></svg>'
    )


def render_qr(text: str) -> str | None:
    """QR en caracteres para escanear la URL desde el celular."""
    try:
        import qrcode
    except ImportError:
        return None

    qr = qrcode.QRCode(border=1, error_correction=qrcode.constants.ERROR_CORRECT_L)
    qr.add_data(text)
    qr.make(fit=True)
    matrix = qr.get_matrix()

    # Dos filas por linea usando medios bloques, para que el QR quepa en la
    # terminal con proporcion cuadrada.
    lines: list[str] = []
    for row in range(0, len(matrix), 2):
        top = matrix[row]
        bottom = matrix[row + 1] if row + 1 < len(matrix) else [False] * len(top)
        line = []
        for x in range(len(top)):
            t, b = top[x], bottom[x]
            if t and b:
                line.append(" ")
            elif t:
                line.append("▄")
            elif b:
                line.append("▀")
            else:
                line.append("█")
        lines.append("".join(line))
    return "\n".join(lines)
