"""Protocolo binario entre el celular (cliente web) y el receptor de PC.

El objetivo de este modulo es que cada actualizacion de estado quepa en un solo
paquete pequenio y de tamanio fijo. El cliente manda "entradas logicas"
(volante, acelerador, freno, botones) y es el receptor el que decide a que
eje/boton del gamepad virtual corresponde cada una, segun el perfil del juego.

Formato de un paquete de estado (little endian, 26 bytes, sin padding):

    offset  tipo  campo
    0       u8    msg_type  (MSG_STATE)
    1       u8    seq       (contador que da la vuelta en 256)
    2       u32   t_client  (ms del reloj del cliente, se hace eco para el RTT)
    6       i16   steering  (-32767..32767)
    8       u16   throttle  (0..65535)
    10      u16   brake     (0..65535)
    12      i16   stick_x   (-32767..32767)
    14      i16   stick_y
    16      i16   look_x
    18      i16   look_y
    20      i16   air
    22      u32   buttons   (mascara de bits, ver BUTTONS)

Si cambias este formato hay que cambiar tambien `web/js/protocol.js`, que es su
espejo exacto del lado del navegador.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

PROTOCOL_VERSION = 1

# Cliente -> receptor
MSG_STATE = 0x01
MSG_PING = 0x02

# Receptor -> cliente
MSG_RUMBLE = 0x81
MSG_PONG = 0x82

_STATE = struct.Struct("<BBIhHHhhhhhI")
STATE_SIZE = _STATE.size  # 26

_PING = struct.Struct("<BBI")
PING_SIZE = _PING.size  # 6

_RUMBLE = struct.Struct("<BBBB")
_PONG = struct.Struct("<BBI")

#: Entradas logicas digitales. El indice en esta lista **es** el numero de bit
#: dentro del campo `buttons`, asi que solo se puede agregar al final.
BUTTONS = [
    "handbrake",    # 0
    "horn",         # 1
    "camera",       # 2
    "dpad_up",      # 3
    "dpad_down",    # 4
    "dpad_left",    # 5
    "dpad_right",   # 6
    "a",            # 7
    "b",            # 8
    "x",            # 9
    "y",            # 10
    "lb",           # 11
    "rb",           # 12
    "l3",           # 13
    "r3",           # 14
    "start",        # 15
    "back",         # 16
    "guide",        # 17
    "shift_up",     # 18
    "shift_down",   # 19
    "air_up",       # 20
    "air_down",     # 21
    "custom1",      # 22
    "custom2",      # 23
    "custom3",      # 24
    "custom4",      # 25
    "custom5",      # 26
    "custom6",      # 27
]

BUTTON_BITS = {name: bit for bit, name in enumerate(BUTTONS)}

#: Entradas logicas analogicas, en el orden en que aparecen en el paquete.
AXES = [
    "steering",   # -1..1
    "throttle",   # 0..1
    "brake",      # 0..1
    "stick_x",    # -1..1
    "stick_y",    # -1..1  (+1 = arriba)
    "look_x",     # -1..1
    "look_y",     # -1..1  (+1 = arriba)
    "air",        # -1..1  (+1 = subir)
]


@dataclass
class PadState:
    """Estado decodificado de un paquete, ya en flotantes normalizados."""

    seq: int = 0
    t_client: int = 0
    steering: float = 0.0
    throttle: float = 0.0
    brake: float = 0.0
    stick_x: float = 0.0
    stick_y: float = 0.0
    look_x: float = 0.0
    look_y: float = 0.0
    air: float = 0.0
    buttons: int = 0

    def pressed(self, name: str) -> bool:
        bit = BUTTON_BITS.get(name)
        return bit is not None and bool(self.buttons & (1 << bit))

    def axis(self, name: str) -> float:
        return float(getattr(self, name, 0.0))


class ProtocolError(ValueError):
    """El paquete recibido no se puede interpretar."""


def decode_state(data: bytes) -> PadState:
    if len(data) != STATE_SIZE:
        raise ProtocolError(f"paquete de estado de {len(data)} bytes, se esperaban {STATE_SIZE}")
    (
        msg_type,
        seq,
        t_client,
        steering,
        throttle,
        brake,
        stick_x,
        stick_y,
        look_x,
        look_y,
        air,
        buttons,
    ) = _STATE.unpack(data)
    if msg_type != MSG_STATE:
        raise ProtocolError(f"tipo de mensaje inesperado 0x{msg_type:02x}")
    return PadState(
        seq=seq,
        t_client=t_client,
        steering=steering / 32767.0,
        throttle=throttle / 65535.0,
        brake=brake / 65535.0,
        stick_x=stick_x / 32767.0,
        stick_y=stick_y / 32767.0,
        look_x=look_x / 32767.0,
        look_y=look_y / 32767.0,
        air=air / 32767.0,
        buttons=buttons,
    )


def encode_state(state: PadState) -> bytes:
    """Solo se usa en pruebas y en el simulador de latencia."""

    def s16(v: float) -> int:
        return max(-32767, min(32767, int(round(v * 32767))))

    def u16(v: float) -> int:
        return max(0, min(65535, int(round(v * 65535))))

    return _STATE.pack(
        MSG_STATE,
        state.seq & 0xFF,
        state.t_client & 0xFFFFFFFF,
        s16(state.steering),
        u16(state.throttle),
        u16(state.brake),
        s16(state.stick_x),
        s16(state.stick_y),
        s16(state.look_x),
        s16(state.look_y),
        s16(state.air),
        state.buttons & 0xFFFFFFFF,
    )


def decode_ping(data: bytes) -> tuple[int, int]:
    if len(data) != PING_SIZE:
        raise ProtocolError(f"ping de {len(data)} bytes, se esperaban {PING_SIZE}")
    msg_type, seq, t_client = _PING.unpack(data)
    if msg_type != MSG_PING:
        raise ProtocolError(f"tipo de mensaje inesperado 0x{msg_type:02x}")
    return seq, t_client


def encode_pong(seq: int, t_client: int) -> bytes:
    return _PONG.pack(MSG_PONG, seq & 0xFF, t_client & 0xFFFFFFFF)


def encode_rumble(large: int, small: int) -> bytes:
    """Vibracion que el juego pide al mando virtual, reenviada al celular."""
    return _RUMBLE.pack(MSG_RUMBLE, max(0, min(255, large)), max(0, min(255, small)), 0)
