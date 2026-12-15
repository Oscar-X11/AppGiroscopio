"""Quien puede hablar con el receptor.

Sin esto, cualquiera en la misma WiFi (o una web abierta en el navegador) podia
mover el mando, cambiar perfiles o cerrar la aplicacion.

* La propia PC (127.0.0.1) entra sin token: es el panel.
* El resto necesita el token que va en el QR. La primera visita con `?t=...`
  lo deja en una cookie, asi que la app web no tiene que manejarlo.
* Si el navegador manda `Origin`, tiene que ser el del propio receptor.
"""

from __future__ import annotations

import ipaddress
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

COOKIE = "appgiro_token"


def load_token(user_dir: Path) -> str:
    """Se guarda para que el QR no cambie cada vez que se abre el programa."""
    path = user_dir / "token"
    try:
        token = path.read_text(encoding="ascii").strip()
        if len(token) >= 8:
            return token
    except (OSError, UnicodeDecodeError):
        pass
    token = secrets.token_urlsafe(9)
    path.write_text(token, encoding="ascii")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return token


def is_local(request: web.Request) -> bool:
    """Conexion desde la PC y dirigida a la PC por su nombre local.

    Se mira tambien el `Host` para que un dominio ajeno que resuelva a
    127.0.0.1 no herede la confianza.
    """
    try:
        if not ipaddress.ip_address(request.remote or "").is_loopback:
            return False
    except ValueError:
        return False
    return urlsplit(f"//{request.host}").hostname in ("127.0.0.1", "localhost", "::1")


def same_origin(request: web.Request) -> bool:
    origin = request.headers.get("Origin")
    if origin is None:  # clientes que no son navegadores
        return True
    return urlsplit(origin).netloc.lower() == request.host.lower()


def has_token(request: web.Request, token: str) -> bool:
    given = request.query.get("t") or request.cookies.get(COOKIE) or ""
    return secrets.compare_digest(given.encode(), token.encode())


def is_allowed(request: web.Request, token: str) -> bool:
    return same_origin(request) and (is_local(request) or has_token(request, token))
