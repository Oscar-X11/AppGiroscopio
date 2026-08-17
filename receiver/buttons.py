"""Duracion minima de pulsacion.

El problema que resuelve este modulo:

Un toque en una pantalla tactil puede durar menos de 16 ms. El receptor aplica
esa pulsacion al mando virtual al instante, pero **el juego lee el mando una vez
por cuadro**: a 60 fps, cada 16.7 ms. Si el dedo baja y sube entre dos lecturas,
el juego no ve nada. El boton se presiono de verdad, viajo por la red, llego al
driver... y aun asi el salto no ocurre.

Desde fuera se siente como que los botones "hay que mantenerlos presionados
para que los reconozca", y no hay forma de arreglarlo tocando mas fuerte.

La solucion es estirar cada pulsacion hasta un minimo de tiempo, aunque el dedo
ya se haya levantado. Con 60 ms se cubren cuatro cuadros a 60 fps o dos a 30, y
sigue siendo lo bastante corto como para que no estorbe al pulsar rapido: el
limite queda en unas 16 pulsaciones por segundo, mas rapido de lo que nadie
toca.

Esto se hace en la PC y no en el celular a proposito. Aqui es donde sabemos
cuando se aplica el estado al driver, y funciona aunque el celular mande el
"presionado" y el "soltado" en dos paquetes separados por pocos milisegundos.
"""

from __future__ import annotations

DEFAULT_MIN_PRESS = 0.060  # segundos


class ButtonStretcher:
    """Alarga las pulsaciones cortas para que el juego alcance a verlas.

    Se le pasa la mascara de botones cruda que mando el celular y devuelve la
    mascara que hay que aplicar al mando virtual, junto con el momento en que
    conviene volver a revisar (para soltar lo que quedo estirado).
    """

    def __init__(self, min_press: float = DEFAULT_MIN_PRESS) -> None:
        self.min_press = max(0.0, min_press)
        self._last_raw = 0
        self._down_at: dict[int, float] = {}

    def filter(self, buttons: int, now: float) -> tuple[int, float | None]:
        """Devuelve `(mascara_efectiva, cuando_revisar_de_nuevo)`.

        `cuando_revisar_de_nuevo` es None si no hay nada estirado; si no, es el
        instante en que expira el estiramiento mas proximo. Quien llame debe
        programar otra pasada para entonces, porque si el celular deja de
        mandar cambios nadie mas va a soltar ese boton.
        """
        if self.min_press <= 0:
            self._last_raw = buttons
            return buttons, None

        # Flancos de subida: botones que no estaban y ahora si.
        for bit in _bits(buttons & ~self._last_raw):
            self._down_at[bit] = now
        self._last_raw = buttons

        effective = buttons
        next_check: float | None = None

        for bit, pressed_at in list(self._down_at.items()):
            if buttons & (1 << bit):
                continue  # el dedo sigue encima, no hay nada que estirar
            expires = pressed_at + self.min_press
            if now < expires:
                effective |= 1 << bit
                next_check = expires if next_check is None else min(next_check, expires)
            else:
                del self._down_at[bit]

        return effective, next_check

    def reset(self) -> None:
        self._last_raw = 0
        self._down_at.clear()


def _bits(mask: int):
    """Indices de los bits encendidos en la mascara."""
    while mask:
        low = mask & -mask       # aisla el bit encendido mas bajo
        yield low.bit_length() - 1
        mask ^= low
