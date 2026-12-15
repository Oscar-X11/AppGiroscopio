"""Servidor del receptor: sirve la app al celular y traduce sus paquetes al
mando virtual.

Todo el camino critico esta pensado para no meter retraso:

* WebSocket **sin compresion** (permessage-deflate agrega copias y CPU).
* `TCP_NODELAY` en el socket, para que un paquete de 26 bytes salga solito en
  vez de esperar al algoritmo de Nagle.
* Nada de colas: cada paquete se decodifica, se aplica y se manda al driver en
  el mismo `await`. Si llegan dos paquetes juntos, gana el ultimo.
* El eco (`pong`) se manda de vuelta al momento para que el celular pueda medir
  el RTT real y mostrarlo en pantalla.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import socket
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from aiohttp import WSMsgType, web

from . import protocol
from . import __version__
from . import autogame
from .auth import COOKIE, is_allowed, is_local, load_token, same_origin
from .buttons import DEFAULT_MIN_PRESS, ButtonStretcher
from .gamepad import AXIS_NAMES, BUTTON_NAMES, VirtualPad, VirtualPadError, create_pad
from .netinfo import local_ips, render_qr_svg
from .profiles import ProfileError, ProfileStore
from .recursos import recurso

log = logging.getLogger(__name__)

WEB_DIR = recurso("web")

#: Si no llega ningun paquete en este tiempo, damos por muerta la conexion y
#: soltamos todos los controles. Sin esto, un celular que se desconecta a fondo
#: dejaria el acelerador pegado.
INPUT_TIMEOUT = 0.5

#: Sin --multi hay un solo mando. Una sesion callada este tiempo se da por
#: muerta y deja pasar a la siguiente (p. ej. el mismo celular que reconecta).
STALE_SESSION = 2.0

#: Cada cuanto se mira que juego esta en primer plano.
GAME_POLL = 2.0

#: Codigos de cierre del WebSocket. `web/js/net.js` los conoce.
WS_UNAUTHORIZED = 4001
WS_BUSY = 4002


@dataclass
class SessionStats:
    packets: int = 0
    dropped: int = 0
    out_of_order: int = 0
    last_seq: int = -1
    last_packet_at: float = 0.0
    connected_at: float = field(default_factory=time.monotonic)
    rate: float = 0.0
    _window_start: float = field(default_factory=time.monotonic)
    _window_packets: int = 0

    def record(self, seq: int) -> None:
        now = time.monotonic()
        self.packets += 1
        self.last_packet_at = now

        if self.last_seq >= 0:
            gap = (seq - self.last_seq) & 0xFF
            if gap == 0:
                self.out_of_order += 1
            elif gap > 1:
                # gap-1 paquetes se perdieron; arriba de 32 asumimos que fue una
                # reconexion o un salto raro, no perdida real.
                if gap < 32:
                    self.dropped += gap - 1
        self.last_seq = seq

        self._window_packets += 1
        elapsed = now - self._window_start
        if elapsed >= 1.0:
            self.rate = self._window_packets / elapsed
            self._window_packets = 0
            self._window_start = now

    def to_dict(self) -> dict:
        return {
            "packets": self.packets,
            "dropped": self.dropped,
            "outOfOrder": self.out_of_order,
            "rate": round(self.rate, 1),
            "uptime": round(time.monotonic() - self.connected_at, 1),
        }


class Session:
    """Un celular conectado, con su mando virtual asociado."""

    def __init__(self, ws: web.WebSocketResponse, pad: VirtualPad, owns_pad: bool,
                 remote: str, min_press: float = DEFAULT_MIN_PRESS) -> None:
        self.ws = ws
        self.pad = pad
        self.owns_pad = owns_pad
        self.remote = remote
        self.stats = SessionStats()
        self.state = protocol.PadState()
        self.device_name = "?"
        self.stretcher = ButtonStretcher(min_press)
        self.release_timer = None
        #: Ultima vez que llego un paquete binario (o que se conecto).
        self.last_seen = time.monotonic()
        #: True cuando otra sesion le quito el mando: ya no debe tocarlo.
        self.evicted = False
        #: Numero de jugador, empezando en 1. Con varios celulares conectados
        #: es lo primero que hace falta saber: cual de los mandos eres.
        self.player = 0
        #: Mascara ya estirada, que es la que de verdad ve el juego.
        self.effective_buttons = 0


class Receiver:
    def __init__(self, config: "ReceiverConfig") -> None:
        self.config = config
        self.profiles = ProfileStore(config.user_dir / "profiles")
        profile = self.profiles.get(config.profile_id) if config.profile_id else None
        self.profile = profile or self.profiles.default()

        self.pad: VirtualPad | None = None
        self.sessions: set[Session] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._watchdog: asyncio.Task | None = None
        #: Direccion que se le muestra al usuario. La rellena quien arranca el
        #: servidor, que es quien sabe si hay TLS y por que interfaz se sirve.
        self.public_url = ""
        self.all_urls: list[str] = []
        #: Callback para cerrar la aplicacion desde el panel.
        self.on_quit = None
        self.token = load_token(config.user_dir)

        #: Lee el ejecutable en primer plano. Las pruebas ponen otro.
        self.detect_game = autogame.foreground_exe
        #: Ultimo programa visto que podria ser un juego (para el panel).
        self.seen_exe = ""
        #: Ultimo juego conocido que cambio el perfil. Mientras no aparezca
        #: otro, un cambio de perfil hecho a mano se respeta.
        self._last_game = ""
        self._game_watch: asyncio.Task | None = None

    @property
    def pairing_url(self) -> str:
        """La direccion con token: la del QR. No se anuncia por la red."""
        return f"{self.public_url}?t={self.token}" if self.public_url else ""

    # -- ciclo de vida ----------------------------------------------------
    def start_pad(self) -> None:
        self.pad = create_pad(self.config.backend)
        log.info("mando virtual listo (backend: %s)", self.pad.backend)

    def stop_pad(self) -> None:
        if self.pad is not None:
            self.pad.close()
            self.pad = None

    def build_app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard])
        app.router.add_get("/ws", self.ws_handler)
        app.router.add_get("/api/status", self.api_status)
        app.router.add_get("/api/qr", self.api_qr)
        app.router.add_post("/api/quit", self.api_quit)
        app.router.add_post("/api/games", self.api_games)
        app.router.add_get("/api/profiles", self.api_profiles)
        app.router.add_post("/api/profiles", self.api_save_profile)
        app.router.add_post("/api/profiles/select", self.api_select_profile)
        app.router.add_delete("/api/profiles/{pid}", self.api_delete_profile)
        app.router.add_get("/", self._index)
        app.router.add_static("/", WEB_DIR, show_index=False)
        app.on_startup.append(self._on_startup)
        app.on_cleanup.append(self._on_cleanup)
        return app

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        if request.path.startswith("/api/") and not is_allowed(request, self.token):
            raise web.HTTPForbidden(text="sin permiso: abre la app escaneando el QR de la PC")
        response = await handler(request)
        given = request.query.get("t")
        if given == self.token and not response.prepared:
            response.set_cookie(
                COOKIE, self.token, max_age=365 * 24 * 3600,
                httponly=True, samesite="Strict", secure=request.secure,
            )
        return response

    async def _on_startup(self, app: web.Application) -> None:
        self._loop = asyncio.get_running_loop()
        self._watchdog = asyncio.create_task(self._watchdog_loop())
        self._game_watch = asyncio.create_task(self._game_loop())

    async def _on_cleanup(self, app: web.Application) -> None:
        for task in (self._watchdog, self._game_watch):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    async def _index(self, request: web.Request) -> web.StreamResponse:
        return web.FileResponse(
            WEB_DIR / "index.html",
            headers={"Cache-Control": "no-cache"},
        )

    # -- WebSocket --------------------------------------------------------
    async def ws_handler(self, request: web.Request) -> web.StreamResponse:
        ws = web.WebSocketResponse(max_msg_size=8192, compress=False, heartbeat=None)
        await ws.prepare(request)

        sock = request.transport.get_extra_info("socket") if request.transport else None
        if sock is not None:
            with contextlib.suppress(OSError):
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        remote = request.remote or "?"
        if not is_allowed(request, self.token):
            log.warning("conexion rechazada desde %s: sin token u origen ajeno", remote)
            return await self._reject(
                ws, WS_UNAUTHORIZED, "Escanea el codigo QR de la PC para conectar")
        if not self.config.multi_controller and not self._evict_stale():
            return await self._reject(
                ws, WS_BUSY, "Ya hay otro celular conectado (para varios usa --multi)")

        pad, owns_pad = self._acquire_pad()
        if pad is None:
            await ws.send_json({"type": "error", "message": "no hay mando virtual disponible"})
            await ws.close()
            return ws

        session = Session(ws, pad, owns_pad, remote, self.config.min_press_ms / 1000.0)
        session.player = self._assign_player()
        self.sessions.add(session)
        pad.on_rumble(lambda large, small: self._forward_rumble(session, large, small))
        log.info("celular conectado desde %s (%d en total)", remote, len(self.sessions))

        await ws.send_json({
            "type": "hello",
            "protocol": protocol.PROTOCOL_VERSION,
            "pcName": self.config.pc_name,
            "backend": pad.backend,
            "profile": self.profile.to_dict(),
            "profiles": [{"id": p.id, "name": p.name} for p in self.profiles.list()],
            "buttons": protocol.BUTTONS,
            "axes": protocol.AXES,
            "multiController": self.config.multi_controller,
            "player": session.player,
        })

        try:
            async for msg in ws:
                if session.evicted:
                    break
                if msg.type == WSMsgType.BINARY:
                    self._handle_binary(session, msg.data)
                elif msg.type == WSMsgType.TEXT:
                    await self._handle_text(session, msg.data)
                elif msg.type == WSMsgType.ERROR:
                    log.warning("error en el WebSocket de %s: %s", remote, ws.exception())
        finally:
            if session.release_timer is not None:
                session.release_timer.cancel()
            self.sessions.discard(session)
            # A una sesion desalojada el mando ya no le pertenece.
            if not session.evicted:
                pad.on_rumble(None)
                pad.reset()
            if owns_pad:
                pad.close()
            log.info("celular desconectado de %s (%d en total)", remote, len(self.sessions))

        return ws

    async def _reject(self, ws: web.WebSocketResponse, code: int, message: str):
        await ws.send_json({"type": "error", "message": message})
        await ws.close(code=code, message=message.encode())
        return ws

    def _evict_stale(self) -> bool:
        """True si el mando unico queda libre, sacando sesiones muertas."""
        now = time.monotonic()
        if any(now - s.last_seen < STALE_SESSION for s in self.sessions):
            return False
        for old in list(self.sessions):
            old.evicted = True
            self.sessions.discard(old)
            if old.release_timer is not None:
                old.release_timer.cancel()
                old.release_timer = None
            old.pad.reset()
            task = asyncio.ensure_future(old.ws.close(code=WS_BUSY))
            task.add_done_callback(_swallow)
        return True

    def _handle_binary(self, session: Session, data: bytes) -> None:
        if session.evicted or not data:
            return
        session.last_seen = time.monotonic()
        kind = data[0]

        if kind == protocol.MSG_STATE:
            try:
                state = protocol.decode_state(data)
            except protocol.ProtocolError as exc:
                log.debug("paquete de estado invalido: %s", exc)
                return
            session.state = state
            session.stats.record(state.seq)
            self._apply(session, state)
            # El eco viaja en el mismo turno del event loop: es lo que el
            # celular usa para medir el retraso de ida y vuelta.
            self._send_nowait(session, protocol.encode_pong(state.seq, state.t_client))

        elif kind == protocol.MSG_PING:
            try:
                seq, t_client = protocol.decode_ping(data)
            except protocol.ProtocolError:
                return
            self._send_nowait(session, protocol.encode_pong(seq, t_client))

    def _apply(self, session: Session, state: protocol.PadState) -> None:
        """Traduce el estado al mando virtual, estirando las pulsaciones cortas."""
        loop = self._loop
        now = loop.time() if loop is not None else time.monotonic()

        effective, next_check = session.stretcher.filter(state.buttons, now)
        session.effective_buttons = effective
        # `apply` lee los botones del estado, asi que se le pasa una copia con
        # la mascara ya estirada en vez de tocar el estado original (que sigue
        # siendo lo que el celular mando de verdad, util para diagnostico).
        stretched = replace(state, buttons=effective)
        self.profile.apply(stretched, session.pad)
        session.pad.flush()

        if session.release_timer is not None:
            session.release_timer.cancel()
            session.release_timer = None

        if next_check is not None and loop is not None:
            # Nadie mas va a soltar ese boton: si el celular no manda otro
            # cambio, este temporizador es el unico que lo libera.
            session.release_timer = loop.call_at(
                next_check, self._release_stretched, session
            )

    def _release_stretched(self, session: Session) -> None:
        session.release_timer = None
        if session.ws.closed or session.evicted:
            return
        self._apply(session, session.state)

    async def _handle_text(self, session: Session, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")

        if kind == "identify":
            session.device_name = str(msg.get("device") or "?")[:64]
            log.info("dispositivo %s identificado como '%s'", session.remote, session.device_name)

        elif kind == "selectProfile":
            profile = self.profiles.get(str(msg.get("id")))
            if profile is not None:
                self._set_profile(profile)
                await self._broadcast_json({"type": "profile", "profile": profile.to_dict()})

        elif kind == "ping":
            await session.ws.send_json({"type": "pong", "t": msg.get("t")})

    def _send_nowait(self, session: Session, payload: bytes) -> None:
        """Manda sin esperar. Si el buffer de salida se acumula, mejor tirar el
        eco que dejar que crezca la cola y aparezca retraso."""
        task = asyncio.ensure_future(session.ws.send_bytes(payload))
        task.add_done_callback(_swallow)

    def _forward_rumble(self, session: Session, large: int, small: int) -> None:
        """El juego pidio vibracion al mando virtual; se la pasamos al celular.

        ViGEm llama esto desde un hilo propio, por eso hay que saltar al event
        loop con `call_soon_threadsafe`.
        """
        loop = self._loop
        if loop is None or session.ws.closed:
            return
        payload = protocol.encode_rumble(large, small)
        loop.call_soon_threadsafe(self._send_nowait, session, payload)

    # -- perfiles / API ---------------------------------------------------
    def _set_profile(self, profile) -> None:
        self.profile = profile
        self.config.profile_id = profile.id
        self.config.save()
        log.info("perfil activo: %s", profile.name)
        if self.pad is not None:
            self.pad.reset()

    # -- perfil automatico --------------------------------------------------
    def games(self) -> dict[str, str]:
        """Los juegos de fabrica mas los que haya asociado el usuario."""
        merged = {**autogame.DEFAULT_GAMES, **self.config.games}
        return {exe: pid for exe, pid in merged.items() if pid}

    async def check_game(self) -> None:
        exe = self.detect_game()
        if not exe or exe in autogame.NOT_GAMES:
            return
        self.seen_exe = exe
        pid = self.games().get(exe)
        if not self.config.auto_profile or pid is None or exe == self._last_game:
            return
        self._last_game = exe
        profile = self.profiles.get(pid)
        if profile is None or profile.id == self.profile.id:
            return
        log.info("juego detectado: %s", exe)
        self._set_profile(profile)
        await self._broadcast_json({"type": "profile", "profile": profile.to_dict()})

    async def _game_loop(self) -> None:
        while True:
            try:
                await self.check_game()
            except Exception:  # nunca debe tumbar el receptor
                log.debug("no se pudo detectar el juego", exc_info=True)
            await asyncio.sleep(GAME_POLL)

    async def api_games(self, request: web.Request) -> web.StreamResponse:
        """Activa el perfil automatico o asocia un juego. Solo desde la PC."""
        if not (is_local(request) and same_origin(request)):
            raise web.HTTPForbidden(text="solo se puede cambiar desde la PC")
        try:
            data = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="JSON invalido")
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(text="se esperaba un objeto JSON")

        if "auto" in data:
            self.config.auto_profile = data["auto"] is True
            self._last_game = ""
        if "exe" in data:
            exe = str(data["exe"]).lower()
            pid = str(data.get("profile") or "")
            if not autogame.EXE_VALIDO.fullmatch(exe):
                raise web.HTTPBadRequest(text="nombre de ejecutable invalido")
            if pid and self.profiles.get(pid) is None:
                raise web.HTTPNotFound(text="perfil no encontrado")
            self.config.games = {**self.config.games, exe: pid}
        self.config.save()
        return web.json_response({"ok": True})

    async def api_qr(self, request: web.Request) -> web.StreamResponse:
        url = self.pairing_url
        host = request.query.get("host")
        if host:
            # Solo direcciones propias: el QR lleva el token.
            match = [u for u in self.all_urls if u.split("://")[1].split(":")[0] == host]
            if not match:
                raise web.HTTPNotFound(text="esa direccion no es de esta PC")
            url = f"{match[0]}?t={self.token}"
        svg = render_qr_svg(url)
        if svg is None:
            raise web.HTTPNotFound(text="falta el paquete 'qrcode'")
        return web.Response(text=svg, content_type="image/svg+xml",
                            headers={"Cache-Control": "no-cache"})

    async def api_quit(self, request: web.Request) -> web.StreamResponse:
        """Cierra el receptor desde el panel.

        Cuando la app corre como programa de escritorio no hay una consola con
        Ctrl+C a mano, asi que tiene que haber una forma de salir desde la
        propia interfaz. Solo se acepta desde la propia PC.
        """
        if not (is_local(request) and same_origin(request)):
            raise web.HTTPForbidden(text="solo se puede cerrar desde la PC")
        log.info("cierre pedido desde el panel")
        if self.on_quit is not None:
            self.on_quit()
        return web.json_response({"ok": True})

    async def api_status(self, request: web.Request) -> web.StreamResponse:
        return web.json_response({
            # Firma para que una segunda copia sepa que quien contesta en este
            # puerto somos nosotros y no otro programa cualquiera.
            "app": "AppGiroscopio",
            "pcName": self.config.pc_name,
            "url": self.pairing_url,
            "urls": [f"{u}?t={self.token}" for u in self.all_urls],
            "version": __version__,
            "port": self.config.port,
            "minPressMs": self.config.min_press_ms,
            "backend": self.pad.backend if self.pad else None,
            "profile": self.profile.to_dict(),
            "multiController": self.config.multi_controller,
            "autoProfile": self.config.auto_profile,
            "game": self.seen_exe,
            "gameProfile": self.games().get(self.seen_exe, ""),
            "clients": [
                {
                    "player": s.player,
                    "remote": s.remote,
                    "device": s.device_name,
                    "stats": s.stats.to_dict(),
                    "steering": round(s.state.steering, 3),
                    "throttle": round(s.state.throttle, 3),
                    "brake": round(s.state.brake, 3),
                    "stick": [round(s.state.stick_x, 3), round(s.state.stick_y, 3)],
                    "look": [round(s.state.look_x, 3), round(s.state.look_y, 3)],
                    # Lo que el juego ve, ya con las pulsaciones cortas estiradas.
                    "buttons": [
                        name for bit, name in enumerate(protocol.BUTTONS)
                        if s.effective_buttons & (1 << bit)
                    ],
                }
                for s in self.sessions
            ],
        })

    async def api_profiles(self, request: web.Request) -> web.StreamResponse:
        return web.json_response({
            "active": self.profile.id,
            "profiles": [p.to_dict() for p in self.profiles.list()],
            "outputs": {"axes": list(AXIS_NAMES), "buttons": list(BUTTON_NAMES)},
            "inputs": {"axes": protocol.AXES, "buttons": protocol.BUTTONS},
        })

    async def api_save_profile(self, request: web.Request) -> web.StreamResponse:
        try:
            data = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="JSON invalido")
        try:
            profile = self.profiles.save(data)
        except ProfileError as exc:
            raise web.HTTPBadRequest(text=str(exc))
        if profile.id == self.profile.id:
            self.profile = profile
        await self._broadcast_json({"type": "profile", "profile": self.profile.to_dict()})
        return web.json_response(profile.to_dict())

    async def api_select_profile(self, request: web.Request) -> web.StreamResponse:
        try:
            data = await request.json()
        except ValueError:
            raise web.HTTPBadRequest(text="JSON invalido")
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(text="se esperaba un objeto JSON")
        profile = self.profiles.get(str(data.get("id")))
        if profile is None:
            raise web.HTTPNotFound(text="perfil no encontrado")
        self._set_profile(profile)
        await self._broadcast_json({"type": "profile", "profile": profile.to_dict()})
        return web.json_response(profile.to_dict())

    async def api_delete_profile(self, request: web.Request) -> web.StreamResponse:
        pid = request.match_info["pid"]
        if not self.profiles.delete(pid):
            raise web.HTTPBadRequest(text="no se puede borrar (no existe o es de fabrica)")
        if self.profile.id == pid:
            self._set_profile(self.profiles.default())
        return web.json_response({"ok": True})

    async def _broadcast_json(self, payload: dict) -> None:
        for session in list(self.sessions):
            if not session.ws.closed:
                with contextlib.suppress(Exception):
                    await session.ws.send_json(payload)

    # -- seguridad --------------------------------------------------------
    def _assign_player(self) -> int:
        """El numero de jugador libre mas bajo.

        Se reutiliza el hueco del que se fue en vez de seguir contando: si el
        jugador 1 se desconecta y vuelve, tiene que volver a ser el 1, no el 3.
        """
        usados = {s.player for s in self.sessions}
        numero = 1
        while numero in usados:
            numero += 1
        return numero

    def _acquire_pad(self) -> tuple[VirtualPad | None, bool]:
        """Devuelve el mando para una sesion nueva y si es exclusivo de ella."""
        if not self.config.multi_controller:
            return self.pad, False
        try:
            return create_pad(self.config.backend), True
        except VirtualPadError as exc:
            log.error("no se pudo crear un mando extra: %s", exc)
            return self.pad, False

    async def _watchdog_loop(self) -> None:
        """Suelta los controles de las sesiones que dejaron de mandar datos."""
        while True:
            await asyncio.sleep(INPUT_TIMEOUT / 2)
            now = time.monotonic()
            for session in list(self.sessions):
                last = session.stats.last_packet_at
                if last and now - last > INPUT_TIMEOUT:
                    session.stats.last_packet_at = 0.0
                    session.stretcher.reset()
                    session.pad.reset()
                    log.warning("sin datos de %s, controles liberados", session.remote)


def _swallow(task: asyncio.Future) -> None:
    with contextlib.suppress(Exception):
        task.result()


@dataclass
class ReceiverConfig:
    user_dir: Path
    pc_name: str = "Mi PC"
    port: int = 8443
    host: str = "0.0.0.0"
    backend: str = "auto"
    profile_id: str = "forza"
    multi_controller: bool = False
    discovery: bool = True
    #: Duracion minima de una pulsacion, en ms. Ver receiver/buttons.py.
    min_press_ms: int = 60
    #: Cargar solo el perfil del juego abierto (Windows).
    auto_profile: bool = True
    #: Ejecutable -> id de perfil, encima de los de fabrica. "" lo desactiva.
    games: dict = field(default_factory=dict)

    @property
    def config_path(self) -> Path:
        return self.user_dir / "config.json"

    @classmethod
    def load(cls, user_dir: Path, **overrides) -> "ReceiverConfig":
        user_dir.mkdir(parents=True, exist_ok=True)
        data: dict = {}
        path = user_dir / "config.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                log.warning("no se pudo leer %s: %s", path, exc)
        data.update({k: v for k, v in overrides.items() if v is not None})
        known = {f for f in cls.__dataclass_fields__ if f != "user_dir"}
        if not isinstance(data.get("games", {}), dict):
            del data["games"]
        return cls(user_dir=user_dir, **{k: v for k, v in data.items() if k in known})

    def save(self) -> None:
        payload = {
            "pc_name": self.pc_name,
            "port": self.port,
            "host": self.host,
            "backend": self.backend,
            "profile_id": self.profile_id,
            "multi_controller": self.multi_controller,
            "discovery": self.discovery,
            "min_press_ms": self.min_press_ms,
            "auto_profile": self.auto_profile,
            "games": self.games,
        }
        with contextlib.suppress(OSError):
            self.config_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
