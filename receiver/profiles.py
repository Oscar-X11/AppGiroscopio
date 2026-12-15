"""Perfiles de juego: como se traducen las entradas logicas del celular a las
salidas del mando virtual.

Un perfil es un JSON con esta forma:

    {
      "id": "forza",
      "name": "Forza Horizon 4 / 5",
      "axes": {
        "steering": {"target": "LX"},
        "throttle": {"target": "RT"},
        "brake":    {"target": "LT"},
        "look_x":   {"target": "RX"},
        "look_y":   {"target": "RY"}
      },
      "buttons": {
        "handbrake": "A",
        "horn": "LS"
      }
    }

Detalles de `axes`:

    target    nombre de salida (LX LY RX RY LT RT) o null para desactivar
    invert    true para invertir el signo
    scale     factor 0..1 sobre la salida (util si el juego satura antes)
    deadzone  zona muerta aplicada del lado del receptor (0..1)
    mode      "full"    -> el rango completo del eje (por defecto en sticks)
              "trigger" -> mapea 0..1 a un gatillo
              "split"   -> un eje -1..1 hacia dos salidas (ver `negative`)
              "pedal"   -> mapea 0..1 al rango completo de un eje de stick,
                           de modo que el pedal suelto descansa en el extremo
                           (-1) y a fondo llega a +1
    negative  con mode="split", salida que recibe la parte negativa

Sobre `mode: "pedal"`: un stick descansa en el centro de su recorrido, asi que
un juego que lea el acelerador desde un eje de stick va a ver 50% con el pedal
suelto y va a creer que lo tienes medio pisado. Un pedal de verdad no funciona
asi: descansa en un extremo. Este modo reproduce ese comportamiento y es la
salida para los juegos que leen el mando por DirectInput, donde los dos
gatillos se fusionan en un solo eje centrado.

`buttons` mapea nombre logico -> nombre de boton del mando, o null.
"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .gamepad import AXIS_NAMES, BUTTON_NAMES, TRIGGER_AXES, VirtualPad
from .protocol import AXES, BUTTONS, PadState
from .recursos import recurso

log = logging.getLogger(__name__)

#: El id es tambien el nombre del archivo: nada de rutas.
ID_VALIDO = re.compile(r"[A-Za-z0-9_-]{1,64}")

BUILTIN_DIR = recurso("receiver", "profiles")


class ProfileError(ValueError):
    pass


@dataclass
class AxisMap:
    target: str | None = None
    invert: bool = False
    scale: float = 1.0
    deadzone: float = 0.0
    mode: str = "full"
    negative: str | None = None

    @classmethod
    def parse(cls, source: str | dict | None, logical: str) -> "AxisMap":
        if source is None:
            return cls()
        if isinstance(source, str):
            source = {"target": source}
        if not isinstance(source, dict):
            raise ProfileError(f"mapeo de eje invalido para '{logical}': {source!r}")

        target = source.get("target")
        if target is not None:
            target = str(target).upper()
            if target not in AXIS_NAMES:
                raise ProfileError(
                    f"'{logical}' apunta a '{target}', que no es una salida valida "
                    f"({', '.join(AXIS_NAMES)})"
                )

        negative = source.get("negative")
        if negative is not None:
            negative = str(negative).upper()
            if negative not in AXIS_NAMES:
                raise ProfileError(f"salida negativa invalida para '{logical}': {negative}")

        mode = str(source.get("mode") or "").lower()
        if not mode:
            if negative:
                mode = "split"
            elif target in TRIGGER_AXES:
                mode = "trigger"
            else:
                mode = "full"
        if mode not in ("full", "trigger", "split", "pedal"):
            raise ProfileError(f"modo de eje desconocido para '{logical}': {mode}")

        return cls(
            target=target,
            invert=bool(source.get("invert", False)),
            scale=_clamp(_number(source, "scale", 1.0, logical), 0.0, 1.0),
            deadzone=_clamp(_number(source, "deadzone", 0.0, logical), 0.0, 0.95),
            mode=mode,
            negative=negative,
        )

    def to_dict(self) -> dict:
        return {
            "target": self.target,
            "invert": self.invert,
            "scale": self.scale,
            "deadzone": self.deadzone,
            "mode": self.mode,
            "negative": self.negative,
        }


@dataclass
class Profile:
    id: str
    name: str
    axes: dict[str, AxisMap] = field(default_factory=dict)
    buttons: dict[str, str | None] = field(default_factory=dict)
    builtin: bool = False
    path: Path | None = None

    @classmethod
    def from_dict(cls, data: dict, *, path: Path | None = None, builtin: bool = False) -> "Profile":
        if not isinstance(data, dict):
            raise ProfileError("el perfil debe ser un objeto JSON")
        pid = str(data.get("id") or (path.stem if path else "")).strip()
        if not pid:
            raise ProfileError("el perfil no tiene 'id'")
        if not ID_VALIDO.fullmatch(pid):
            raise ProfileError("id de perfil invalido: usa letras, numeros, '-' o '_'")

        axes: dict[str, AxisMap] = {}
        raw_axes = data.get("axes") or {}
        if not isinstance(raw_axes, dict):
            raise ProfileError("'axes' debe ser un objeto")
        for logical, spec in raw_axes.items():
            if logical not in AXES:
                raise ProfileError(
                    f"entrada analogica desconocida '{logical}' ({', '.join(AXES)})"
                )
            axes[logical] = AxisMap.parse(spec, logical)

        buttons: dict[str, str | None] = {}
        raw_buttons = data.get("buttons") or {}
        if not isinstance(raw_buttons, dict):
            raise ProfileError("'buttons' debe ser un objeto")
        for logical, target in raw_buttons.items():
            if logical not in BUTTONS:
                raise ProfileError(
                    f"boton logico desconocido '{logical}' ({', '.join(BUTTONS)})"
                )
            if target is None:
                buttons[logical] = None
                continue
            target = str(target).upper()
            if target not in BUTTON_NAMES:
                raise ProfileError(
                    f"'{logical}' apunta a '{target}', que no es un boton valido "
                    f"({', '.join(BUTTON_NAMES)})"
                )
            buttons[logical] = target

        return cls(
            id=pid,
            name=str(data.get("name") or pid),
            axes=axes,
            buttons=buttons,
            builtin=builtin,
            path=path,
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "builtin": self.builtin,
            "axes": {k: v.to_dict() for k, v in self.axes.items()},
            "buttons": dict(self.buttons),
        }

    # -- aplicacion -------------------------------------------------------
    def apply(self, state: PadState, pad: VirtualPad) -> None:
        """Traduce un estado del celular al mando virtual (sin hacer flush)."""
        # Los ejes se acumulan primero porque dos entradas logicas pueden
        # compartir la misma salida (p. ej. acelerador y freno en un solo eje).
        out: dict[str, float] = {}
        # Los pedales en modo "pedal" no se acumulan: su reposo no es cero, asi
        # que sumarlos a otra entrada daria un valor sin sentido. Se asignan.
        absolute: dict[str, float] = {}

        for logical, amap in self.axes.items():
            if amap.target is None and amap.negative is None:
                continue
            value = state.axis(logical)
            if amap.invert:
                value = -value
            value = _apply_deadzone(value, amap.deadzone)
            value *= amap.scale

            if amap.mode == "split" and amap.negative:
                pos = max(0.0, value)
                neg = max(0.0, -value)
                if amap.target:
                    out[amap.target] = out.get(amap.target, 0.0) + pos
                out[amap.negative] = out.get(amap.negative, 0.0) + neg
            elif amap.mode == "pedal" and amap.target:
                # 0..1 estirado sobre -1..+1: suelto descansa en el extremo.
                absolute[amap.target] = _clamp(value, 0.0, 1.0) * 2.0 - 1.0
            elif amap.target:
                if amap.mode == "trigger":
                    value = abs(value) if logical in ("throttle", "brake") else max(0.0, value)
                out[amap.target] = out.get(amap.target, 0.0) + value

        for name in AXIS_NAMES:
            if name in absolute:
                pad.set_axis(name, absolute[name])
            else:
                pad.set_axis(name, out.get(name, 0.0))

        pressed: dict[str, bool] = {name: False for name in BUTTON_NAMES}
        for logical, target in self.buttons.items():
            if target and state.pressed(logical):
                pressed[target] = True
        for name, value in pressed.items():
            pad.set_button(name, value)


def _number(source: dict, key: str, default: float, logical: str) -> float:
    try:
        value = float(source.get(key, default))
    except (TypeError, ValueError, OverflowError):
        value = math.nan
    if not math.isfinite(value):
        raise ProfileError(f"'{key}' de '{logical}' debe ser un numero")
    return value


def _clamp(value: float, low: float, high: float) -> float:
    return low if value < low else (high if value > high else value)


def _apply_deadzone(value: float, deadzone: float) -> float:
    if deadzone <= 0.0:
        return value
    magnitude = abs(value)
    if magnitude <= deadzone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (magnitude - deadzone) / (1.0 - deadzone)


class ProfileStore:
    """Carga los perfiles de fabrica y los del usuario, y guarda los cambios.

    Los perfiles de fabrica viven junto al codigo y nunca se sobrescriben: si
    editas uno, se guarda una copia en el directorio del usuario que tapa al
    original.
    """

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = user_dir
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self._profiles: dict[str, Profile] = {}
        self.reload()

    def reload(self) -> None:
        profiles: dict[str, Profile] = {}
        for directory, builtin in ((BUILTIN_DIR, True), (self.user_dir, False)):
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    profile = Profile.from_dict(data, path=path, builtin=builtin)
                except (OSError, json.JSONDecodeError, ProfileError) as exc:
                    log.error("no se pudo cargar el perfil %s: %s", path.name, exc)
                    continue
                profiles[profile.id] = profile
        self._profiles = profiles
        log.info("cargados %d perfiles", len(profiles))

    def list(self) -> list[Profile]:
        return sorted(self._profiles.values(), key=lambda p: p.name.lower())

    def get(self, profile_id: str) -> Profile | None:
        return self._profiles.get(profile_id)

    def default(self) -> Profile:
        if not self._profiles:
            # Nunca deberia pasar, pero un receptor sin perfiles es inservible.
            fallback = Profile.from_dict(_FALLBACK_PROFILE, builtin=True)
            self._profiles[fallback.id] = fallback
            return fallback
        return self._profiles.get("forza") or self.list()[0]

    def save(self, data: dict) -> Profile:
        profile = Profile.from_dict(data)
        path = self.user_dir / f"{profile.id}.json"
        payload = profile.to_dict()
        payload.pop("builtin", None)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        profile.path = path
        profile.builtin = False
        self._profiles[profile.id] = profile
        return profile

    def delete(self, profile_id: str) -> bool:
        profile = self._profiles.get(profile_id)
        if profile is None or profile.builtin:
            return False
        if profile.path and profile.path.exists():
            profile.path.unlink()
        self.reload()
        return True


_FALLBACK_PROFILE = {
    "id": "generic",
    "name": "Generico (Xbox 360)",
    "axes": {
        "steering": {"target": "LX"},
        "throttle": {"target": "RT"},
        "brake": {"target": "LT"},
        "look_x": {"target": "RX"},
        "look_y": {"target": "RY"},
    },
    "buttons": {name: None for name in BUTTONS},
}
