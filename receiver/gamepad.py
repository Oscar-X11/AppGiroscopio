"""Gamepad virtual: una interfaz comun sobre ViGEm (Windows) y uinput (Linux).

Todos los backends exponen los mismos nombres de salida, que son los de un mando
de Xbox 360 porque es lo que entienden practicamente todos los juegos de PC:

    ejes:    LX LY RX RY LT RT
    botones: A B X Y LB RB LS RS START BACK GUIDE DPAD_UP DPAD_DOWN
             DPAD_LEFT DPAD_RIGHT

Convenciones internas (independientes del sistema operativo):

    * los ejes de stick van de -1.0 a 1.0 y **+1.0 en LY/RY es hacia arriba**
    * los gatillos LT/RT van de 0.0 a 1.0

Cada backend traduce eso a lo que espera su driver. Los valores se acumulan en
memoria y solo se envian al driver al llamar a `flush()`, para que una
actualizacion completa viaje al juego como un solo reporte HID.
"""

from __future__ import annotations

import logging
import platform
import threading
from typing import Callable

log = logging.getLogger(__name__)

STICK_AXES = ("LX", "LY", "RX", "RY")
TRIGGER_AXES = ("LT", "RT")
AXIS_NAMES = STICK_AXES + TRIGGER_AXES

BUTTON_NAMES = (
    "A", "B", "X", "Y",
    "LB", "RB",
    "LS", "RS",
    "START", "BACK", "GUIDE",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT",
)

#: Callback de vibracion: recibe (motor_grande, motor_chico), ambos 0..255.
RumbleCallback = Callable[[int, int], None]


class VirtualPadError(RuntimeError):
    """No se pudo crear el mando virtual."""


class VirtualPad:
    """Clase base. No usar directamente, usar `create_pad()`."""

    backend = "base"

    def __init__(self) -> None:
        self._axes = {name: 0.0 for name in AXIS_NAMES}
        self._buttons = {name: False for name in BUTTON_NAMES}
        self._dirty = True
        self._rumble_cb: RumbleCallback | None = None

    # -- API publica ------------------------------------------------------
    def set_axis(self, name: str, value: float) -> None:
        if name not in self._axes:
            return
        if name in TRIGGER_AXES:
            value = 0.0 if value < 0.0 else (1.0 if value > 1.0 else value)
        else:
            value = -1.0 if value < -1.0 else (1.0 if value > 1.0 else value)
        if self._axes[name] != value:
            self._axes[name] = value
            self._dirty = True

    def set_button(self, name: str, pressed: bool) -> None:
        if name not in self._buttons:
            return
        pressed = bool(pressed)
        if self._buttons[name] != pressed:
            self._buttons[name] = pressed
            self._dirty = True

    def reset(self) -> None:
        for name in self._axes:
            self._axes[name] = 0.0
        for name in self._buttons:
            self._buttons[name] = False
        self._dirty = True
        self.flush()

    def on_rumble(self, callback: RumbleCallback | None) -> None:
        self._rumble_cb = callback

    def flush(self) -> None:
        """Manda al driver el estado acumulado, si cambio algo."""
        if not self._dirty:
            return
        self._dirty = False
        self._commit()

    def close(self) -> None:
        pass

    # -- Para los backends ------------------------------------------------
    def _commit(self) -> None:
        raise NotImplementedError

    def _emit_rumble(self, large: int, small: int) -> None:
        cb = self._rumble_cb
        if cb is not None:
            try:
                cb(large, small)
            except Exception:  # el rumble nunca debe tumbar el receptor
                log.exception("fallo el callback de vibracion")


# ---------------------------------------------------------------------------
# Windows / ViGEmBus
# ---------------------------------------------------------------------------
class ViGEmPad(VirtualPad):
    backend = "vigem-x360"

    def __init__(self) -> None:
        super().__init__()
        try:
            import vgamepad as vg
        except ImportError as exc:  # pragma: no cover - depende de la plataforma
            raise VirtualPadError(
                "falta el paquete 'vgamepad'. Instala ViGEmBus y luego "
                "'pip install vgamepad'."
            ) from exc
        except Exception as exc:  # pragma: no cover
            raise VirtualPadError(f"no se pudo cargar vgamepad: {exc}") from exc

        self._vg = vg
        try:
            self._pad = vg.VX360Gamepad()
        except Exception as exc:  # pragma: no cover
            raise VirtualPadError(
                "no se pudo crear el mando virtual. Revisa que el driver "
                f"ViGEmBus este instalado y el servicio activo: {exc}"
            ) from exc

        self._btn_map = {
            "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
            "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
            "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
            "LB": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
            "RB": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
            "LS": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
            "RS": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
            "START": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
            "BACK": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
            "GUIDE": vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
            "DPAD_UP": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
            "DPAD_DOWN": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
            "DPAD_LEFT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
            "DPAD_RIGHT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
        }

        try:
            self._pad.register_notification(callback_function=self._on_notification)
        except Exception:  # pragma: no cover
            log.warning("este build de vgamepad no soporta vibracion de vuelta")

    def _on_notification(self, client, target, large_motor, small_motor, led_number, user_data):
        self._emit_rumble(int(large_motor), int(small_motor))

    def _commit(self) -> None:
        pad = self._pad
        pad.left_joystick(
            x_value=_to_i16(self._axes["LX"]),
            y_value=_to_i16(self._axes["LY"]),
        )
        pad.right_joystick(
            x_value=_to_i16(self._axes["RX"]),
            y_value=_to_i16(self._axes["RY"]),
        )
        pad.left_trigger(value=_to_u8(self._axes["LT"]))
        pad.right_trigger(value=_to_u8(self._axes["RT"]))
        for name, pressed in self._buttons.items():
            btn = self._btn_map[name]
            if pressed:
                pad.press_button(button=btn)
            else:
                pad.release_button(button=btn)
        pad.update()

    def close(self) -> None:
        try:
            self._pad.reset()
            self._pad.update()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Linux / uinput
# ---------------------------------------------------------------------------
class UInputPad(VirtualPad):
    """Mando virtual en Linux que se presenta como un Xbox 360 ante SDL."""

    backend = "uinput-x360"

    def __init__(self) -> None:
        super().__init__()
        try:
            from evdev import AbsInfo, UInput
            from evdev import ecodes as e
        except ImportError as exc:  # pragma: no cover
            raise VirtualPadError(
                "falta el paquete 'evdev'. Instala con 'pip install evdev'."
            ) from exc

        self._e = e
        stick = AbsInfo(value=0, min=-32768, max=32767, fuzz=0, flat=0, resolution=0)
        trigger = AbsInfo(value=0, min=0, max=255, fuzz=0, flat=0, resolution=0)
        hat = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)

        self._axis_codes = {
            "LX": e.ABS_X,
            "LY": e.ABS_Y,
            "RX": e.ABS_RX,
            "RY": e.ABS_RY,
            "LT": e.ABS_Z,
            "RT": e.ABS_RZ,
        }
        self._btn_codes = {
            "A": e.BTN_SOUTH,
            "B": e.BTN_EAST,
            "X": e.BTN_NORTH,
            "Y": e.BTN_WEST,
            "LB": e.BTN_TL,
            "RB": e.BTN_TR,
            "LS": e.BTN_THUMBL,
            "RS": e.BTN_THUMBR,
            "START": e.BTN_START,
            "BACK": e.BTN_SELECT,
            "GUIDE": e.BTN_MODE,
        }

        caps = {
            e.EV_ABS: [
                (e.ABS_X, stick), (e.ABS_Y, stick),
                (e.ABS_RX, stick), (e.ABS_RY, stick),
                (e.ABS_Z, trigger), (e.ABS_RZ, trigger),
                (e.ABS_HAT0X, hat), (e.ABS_HAT0Y, hat),
            ],
            e.EV_KEY: list(self._btn_codes.values()),
        }
        try:
            self._ui = UInput(
                caps,
                name="AppGiroscopio Virtual Gamepad",
                vendor=0x045E,
                product=0x028E,
                version=0x0110,
            )
        except Exception as exc:  # pragma: no cover
            raise VirtualPadError(
                "no se pudo abrir /dev/uinput. Corre como root o agrega una "
                f"regla udev que te de acceso: {exc}"
            ) from exc

        self._last_abs: dict[int, int] = {}
        self._last_key: dict[int, int] = {}

    def _write_abs(self, code: int, value: int) -> bool:
        if self._last_abs.get(code) == value:
            return False
        self._last_abs[code] = value
        self._ui.write(self._e.EV_ABS, code, value)
        return True

    def _write_key(self, code: int, value: int) -> bool:
        if self._last_key.get(code) == value:
            return False
        self._last_key[code] = value
        self._ui.write(self._e.EV_KEY, code, value)
        return True

    def _commit(self) -> None:
        e = self._e
        changed = False
        for name, code in self._axis_codes.items():
            value = self._axes[name]
            if name in TRIGGER_AXES:
                raw = _to_u8(value)
            elif name in ("LY", "RY"):
                # en evdev el eje Y crece hacia abajo, al reves que en XInput
                raw = _to_i16(-value)
            else:
                raw = _to_i16(value)
            changed |= self._write_abs(code, raw)

        for name, code in self._btn_codes.items():
            changed |= self._write_key(code, 1 if self._buttons[name] else 0)

        hat_x = (1 if self._buttons["DPAD_RIGHT"] else 0) - (1 if self._buttons["DPAD_LEFT"] else 0)
        hat_y = (1 if self._buttons["DPAD_DOWN"] else 0) - (1 if self._buttons["DPAD_UP"] else 0)
        changed |= self._write_abs(e.ABS_HAT0X, hat_x)
        changed |= self._write_abs(e.ABS_HAT0Y, hat_y)

        if changed:
            self._ui.syn()

    def close(self) -> None:
        try:
            self.reset()
            self._ui.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Backend de prueba (sin driver)
# ---------------------------------------------------------------------------
class DummyPad(VirtualPad):
    """Backend sin driver: solo guarda el estado. Sirve para probar la app,
    medir latencia y desarrollar en maquinas sin ViGEm ni uinput."""

    backend = "dummy"

    def __init__(self) -> None:
        super().__init__()
        self.commits = 0
        self._lock = threading.Lock()

    def _commit(self) -> None:
        with self._lock:
            self.commits += 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "axes": dict(self._axes),
                "buttons": {k: v for k, v in self._buttons.items() if v},
                "commits": self.commits,
            }


# ---------------------------------------------------------------------------
def _to_i16(value: float) -> int:
    raw = int(round(value * 32767))
    return -32768 if raw < -32768 else (32767 if raw > 32767 else raw)


def _to_u8(value: float) -> int:
    raw = int(round(value * 255))
    return 0 if raw < 0 else (255 if raw > 255 else raw)


def create_pad(preferred: str = "auto") -> VirtualPad:
    """Crea el mejor mando virtual disponible.

    `preferred` puede ser "auto", "vigem", "uinput" o "dummy". Con "auto" se
    elige segun el sistema operativo y, si el driver no esta disponible, se cae
    a `DummyPad` para que el receptor siga arrancando y puedas ver el problema.
    """
    order: list[str]
    if preferred != "auto":
        order = [preferred]
    elif platform.system() == "Windows":
        order = ["vigem", "dummy"]
    elif platform.system() == "Linux":
        order = ["uinput", "dummy"]
    else:
        order = ["dummy"]

    last_error: Exception | None = None
    for name in order:
        try:
            if name == "vigem":
                return ViGEmPad()
            if name == "uinput":
                return UInputPad()
            if name == "dummy":
                return DummyPad()
            raise VirtualPadError(f"backend desconocido: {name}")
        except VirtualPadError as exc:
            last_error = exc
            log.warning("backend '%s' no disponible: %s", name, exc)

    raise VirtualPadError(f"ningun backend de gamepad disponible: {last_error}")
