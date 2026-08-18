"""Pruebas del receptor.

Se corren con:

    python -m pytest tests -q

o sin pytest instalado:

    python tests/test_receiver.py
"""

from __future__ import annotations

import contextlib
import json
import re
import struct
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receiver import protocol  # noqa: E402
from receiver.buttons import ButtonStretcher  # noqa: E402
from receiver.gamepad import DummyPad  # noqa: E402
from receiver.profiles import Profile, ProfileError, ProfileStore  # noqa: E402


def test_state_roundtrip():
    original = protocol.PadState(
        seq=42,
        t_client=123456,
        steering=-0.5,
        throttle=1.0,
        brake=0.25,
        stick_x=0.75,
        stick_y=-0.75,
        look_x=0.1,
        look_y=-0.1,
        air=1.0,
        buttons=(1 << protocol.BUTTON_BITS["handbrake"]) | (1 << protocol.BUTTON_BITS["custom6"]),
    )
    raw = protocol.encode_state(original)
    assert len(raw) == protocol.STATE_SIZE == 26

    decoded = protocol.decode_state(raw)
    assert decoded.seq == 42
    assert decoded.t_client == 123456
    assert abs(decoded.steering - (-0.5)) < 1e-4
    assert abs(decoded.throttle - 1.0) < 1e-4
    assert abs(decoded.brake - 0.25) < 1e-4
    assert decoded.pressed("handbrake")
    assert decoded.pressed("custom6")
    assert not decoded.pressed("horn")


def test_state_rejects_bad_size():
    try:
        protocol.decode_state(b"\x01\x02")
    except protocol.ProtocolError:
        pass
    else:
        raise AssertionError("deberia rechazar un paquete corto")


def test_button_bits_are_stable():
    # El orden de BUTTONS es parte del protocolo: si cambia, los clientes
    # viejos empiezan a apretar botones equivocados.
    assert protocol.BUTTONS[0] == "handbrake"
    assert protocol.BUTTONS[7] == "a"
    assert protocol.BUTTON_BITS["custom1"] == 22
    assert len(protocol.BUTTONS) <= 32


def test_profile_maps_axes_and_buttons():
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {
            "steering": {"target": "LX"},
            "throttle": {"target": "RT", "mode": "trigger"},
            "brake": {"target": "LT", "mode": "trigger"},
        },
        "buttons": {"handbrake": "A", "horn": "LS"},
    })
    pad = DummyPad()
    state = protocol.PadState(
        steering=-0.5,
        throttle=0.8,
        brake=0.2,
        buttons=1 << protocol.BUTTON_BITS["handbrake"],
    )
    profile.apply(state, pad)
    pad.flush()

    snapshot = pad.snapshot()
    assert abs(snapshot["axes"]["LX"] - (-0.5)) < 1e-6
    assert abs(snapshot["axes"]["RT"] - 0.8) < 1e-6
    assert abs(snapshot["axes"]["LT"] - 0.2) < 1e-6
    assert "A" in snapshot["buttons"]
    assert "LS" not in snapshot["buttons"]


def test_profile_invert_and_scale():
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {"steering": {"target": "LX", "invert": True, "scale": 0.5}},
    })
    pad = DummyPad()
    profile.apply(protocol.PadState(steering=1.0), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["LX"] - (-0.5)) < 1e-6


def test_profile_split_axis():
    # Un eje -1..1 repartido en dos gatillos: subir = RT, bajar = LT.
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {"air": {"target": "RT", "negative": "LT", "mode": "split"}},
    })
    pad = DummyPad()

    profile.apply(protocol.PadState(air=1.0), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["RT"] - 1.0) < 1e-6
    assert abs(pad.snapshot()["axes"]["LT"]) < 1e-6

    profile.apply(protocol.PadState(air=-1.0), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["LT"] - 1.0) < 1e-6
    assert abs(pad.snapshot()["axes"]["RT"]) < 1e-6


def test_profile_deadzone_rescales():
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {"steering": {"target": "LX", "deadzone": 0.5}},
    })
    pad = DummyPad()

    profile.apply(protocol.PadState(steering=0.4), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["LX"]) < 1e-6, "dentro de la zona muerta debe dar 0"

    profile.apply(protocol.PadState(steering=1.0), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["LX"] - 1.0) < 1e-6, "el tope debe seguir llegando a 1"


def test_profile_rejects_unknown_names():
    for bad in (
        {"id": "t", "axes": {"volante": "LX"}},
        {"id": "t", "axes": {"steering": "LZ"}},
        {"id": "t", "buttons": {"handbrake": "TURBO"}},
        {"id": "t", "buttons": {"nitro": "A"}},
    ):
        try:
            Profile.from_dict(bad)
        except ProfileError:
            continue
        raise AssertionError(f"deberia rechazar {bad}")


def test_builtin_profiles_load():
    with tempfile.TemporaryDirectory() as tmp:
        store = ProfileStore(Path(tmp))
        ids = {p.id for p in store.list()}
        assert {"forza", "gta", "gamepad", "simwheel", "roblox"} <= ids
        assert store.default().id == "forza"


def test_user_profile_overrides_builtin():
    with tempfile.TemporaryDirectory() as tmp:
        store = ProfileStore(Path(tmp))
        store.save({
            "id": "forza",
            "name": "Mi Forza",
            "axes": {"steering": {"target": "RX"}},
            "buttons": {},
        })
        reloaded = ProfileStore(Path(tmp))
        assert reloaded.get("forza").name == "Mi Forza"
        assert reloaded.get("forza").axes["steering"].target == "RX"
        assert not reloaded.get("forza").builtin


def test_pad_only_commits_on_change():
    pad = DummyPad()
    pad.set_axis("LX", 0.5)
    pad.flush()
    first = pad.snapshot()["commits"]
    pad.flush()  # sin cambios
    assert pad.snapshot()["commits"] == first
    pad.set_axis("LX", 0.6)
    pad.flush()
    assert pad.snapshot()["commits"] == first + 1


def test_pad_clamps_ranges():
    pad = DummyPad()
    pad.set_axis("LX", 5.0)
    pad.set_axis("RT", -3.0)
    pad.flush()
    snapshot = pad.snapshot()
    assert snapshot["axes"]["LX"] == 1.0
    assert snapshot["axes"]["RT"] == 0.0


def test_protocol_js_matches_python():
    """El cliente y el receptor tienen que estar de acuerdo en los bits."""
    js = (Path(__file__).resolve().parent.parent / "web" / "js" / "protocol.js").read_text()
    start = js.index("export const BUTTONS = [")
    end = js.index("];", start)
    names = [chunk.strip().strip("',\"") for chunk in js[start:end].split("\n")[1:]]
    names = [n for part in names for n in part.split("', '")]
    names = [n.strip().strip("',\"") for n in names if n.strip().strip("',\"")]
    assert names == protocol.BUTTONS, (
        "web/js/protocol.js y receiver/protocol.py tienen listas de botones distintas"
    )
    assert "export const STATE_SIZE = 26;" in js


def test_profile_pedal_mode_rests_at_end_not_center():
    """Un pedal suelto debe descansar en el extremo del eje, no en el centro.

    Es el arreglo para los juegos que leen el mando por DirectInput: ahi los
    gatillos se fusionan en un eje centrado y el juego cree que tienes el
    acelerador medio pisado todo el tiempo.
    """
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {
            "throttle": {"target": "RY", "mode": "pedal"},
            "brake": {"target": "LY", "mode": "pedal"},
        },
    })
    pad = DummyPad()

    # En reposo los dos deben estar en el extremo negativo, no en 0.
    profile.apply(protocol.PadState(), pad)
    pad.flush()
    axes = pad.snapshot()["axes"]
    assert axes["RY"] == -1.0, "el acelerador suelto debe descansar en el extremo"
    assert axes["LY"] == -1.0, "el freno suelto debe descansar en el extremo"

    # A fondo, en el otro extremo.
    profile.apply(protocol.PadState(throttle=1.0, brake=1.0), pad)
    pad.flush()
    axes = pad.snapshot()["axes"]
    assert axes["RY"] == 1.0
    assert axes["LY"] == 1.0

    # A la mitad, en el centro del eje.
    profile.apply(protocol.PadState(throttle=0.5), pad)
    pad.flush()
    assert abs(pad.snapshot()["axes"]["RY"]) < 1e-6


def test_pedal_mode_does_not_accumulate():
    """Un eje en modo pedal se asigna, no se suma a otra entrada.

    Sumar tendria sentido con ejes que descansan en cero, pero el reposo de un
    pedal es -1: sumarlo a otra cosa daria un valor sin significado.
    """
    profile = Profile.from_dict({
        "id": "t",
        "name": "Test",
        "axes": {
            "throttle": {"target": "LY", "mode": "pedal"},
            "stick_y": {"target": "LY"},
        },
    })
    pad = DummyPad()
    profile.apply(protocol.PadState(throttle=1.0, stick_y=1.0), pad)
    pad.flush()
    assert pad.snapshot()["axes"]["LY"] == 1.0, "el pedal manda, sin sumar el stick"


def test_all_builtin_profiles_rest_at_zero():
    """Ningun perfil de fabrica debe mandar aceleracion o freno en reposo.

    Si un perfil enviara algo distinto de cero con nadie tocando nada, el auto
    arrancaria solo. Esta prueba lo impide para siempre.
    """
    import tempfile as _tempfile
    with _tempfile.TemporaryDirectory() as tmp:
        store = ProfileStore(Path(tmp))
        for profile in store.list():
            pad = DummyPad()
            profile.apply(protocol.PadState(), pad)
            pad.flush()
            axes = pad.snapshot()["axes"]
            assert axes["LT"] == 0.0, f"{profile.id}: freno pisado en reposo"
            assert axes["RT"] == 0.0, f"{profile.id}: acelerador pisado en reposo"


# ── Duracion minima de pulsacion ──────────────────────────────────────────
#
# A 60 fps el juego lee el mando cada 16.7 ms. Un toque en pantalla puede durar
# menos que eso, y entonces el juego no lo ve nunca. Estas pruebas fijan el
# comportamiento que lo evita.

A = 1 << protocol.BUTTON_BITS["a"]
B = 1 << protocol.BUTTON_BITS["b"]


def test_stretcher_extends_a_tap_shorter_than_a_frame():
    st = ButtonStretcher(min_press=0.060)

    efectivo, _ = st.filter(A, now=0.000)          # dedo abajo
    assert efectivo & A, "la pulsacion debe pasar de inmediato"

    # El dedo se levanta a los 8 ms, media lectura del juego.
    efectivo, next_check = st.filter(0, now=0.008)
    assert efectivo & A, "debe seguir pulsado: el juego no alcanzo a leerlo"
    assert next_check == 0.060

    efectivo, next_check = st.filter(0, now=0.059)
    assert efectivo & A, "todavia dentro del minimo"

    efectivo, next_check = st.filter(0, now=0.061)
    assert not (efectivo & A), "pasado el minimo, se suelta"
    assert next_check is None


def test_stretcher_does_not_cut_a_long_press():
    """Mantener el dedo debe seguir mandando pulsado, sin soltarlo a los 60 ms."""
    st = ButtonStretcher(min_press=0.060)
    st.filter(A, now=0.0)
    for t in (0.05, 0.1, 0.5, 2.0):
        efectivo, next_check = st.filter(A, now=t)
        assert efectivo & A, f"se solto solo en t={t}"
        assert next_check is None, "no hay nada que estirar mientras el dedo siga"
    efectivo, _ = st.filter(0, now=2.061)
    assert not (efectivo & A)


def test_stretcher_handles_several_buttons_independently():
    st = ButtonStretcher(min_press=0.060)
    st.filter(A, now=0.000)
    st.filter(A | B, now=0.020)          # segundo boton un poco despues
    efectivo, next_check = st.filter(0, now=0.030)   # se sueltan los dos
    assert efectivo & A and efectivo & B
    assert next_check == 0.060, "toca revisar cuando expira el mas viejo"

    efectivo, next_check = st.filter(0, now=0.061)
    assert not (efectivo & A), "A ya cumplio su minimo"
    assert efectivo & B, "B se pulso despues, todavia le queda"
    assert next_check == 0.080


def test_stretcher_retap_restarts_the_window():
    """Volver a tocar reinicia el minimo, no lo deja pegado del toque anterior."""
    st = ButtonStretcher(min_press=0.060)
    st.filter(A, now=0.000)
    st.filter(0, now=0.010)
    st.filter(A, now=0.100)                       # segundo toque
    efectivo, next_check = st.filter(0, now=0.110)
    assert efectivo & A
    assert next_check == 0.160


def test_stretcher_can_be_disabled():
    st = ButtonStretcher(min_press=0)
    st.filter(A, now=0.0)
    efectivo, next_check = st.filter(0, now=0.001)
    assert efectivo == 0
    assert next_check is None


def test_stretched_press_reaches_the_gamepad():
    """De punta a punta: un toque de 5 ms llega al mando y sigue pulsado."""
    profile = Profile.from_dict({
        "id": "t", "name": "Test", "buttons": {"a": "A"},
    })
    pad = DummyPad()
    st = ButtonStretcher(min_press=0.060)
    import dataclasses

    def aplicar(buttons, now):
        efectivo, siguiente = st.filter(buttons, now)
        profile.apply(dataclasses.replace(protocol.PadState(), buttons=efectivo), pad)
        pad.flush()
        return siguiente

    aplicar(A, 0.000)
    assert "A" in pad.snapshot()["buttons"]

    aplicar(0, 0.005)                    # dedo levantado a los 5 ms
    assert "A" in pad.snapshot()["buttons"], "el juego todavia debe verlo pulsado"

    aplicar(0, 0.070)
    assert "A" not in pad.snapshot()["buttons"]


def test_every_builtin_profile_maps_both_sticks():
    """Ningun perfil puede dejar el stick izquierdo sin mapear.

    Forza y Sim Wheel lo tenian en null porque se pensaron como perfiles solo
    de carreras, olvidando que el usuario puede cambiar a modo mando sin
    cambiar de perfil. El resultado era un stick izquierdo completamente
    muerto, con el derecho funcionando: desconcertante y dificil de adivinar.
    """
    import tempfile as _tempfile
    with _tempfile.TemporaryDirectory() as tmp:
        store = ProfileStore(Path(tmp))
        for profile in store.list():
            pad = DummyPad()
            profile.apply(protocol.PadState(stick_x=-1.0, stick_y=1.0), pad)
            pad.flush()
            axes = pad.snapshot()["axes"]
            # Se comprueba signo y que no sea cero, no el valor exacto: un
            # perfil puede reducir el recorrido a proposito (Roblox lo hace con
            # la camara). Lo que no puede es dejar el stick sin salida.
            assert axes["LX"] < 0, f"{profile.id}: el stick izquierdo no llega a ningun eje X"
            assert axes["LY"] > 0, f"{profile.id}: el stick izquierdo no llega a ningun eje Y"


def test_every_builtin_profile_maps_the_right_stick():
    import tempfile as _tempfile
    with _tempfile.TemporaryDirectory() as tmp:
        for profile in ProfileStore(Path(tmp)).list():
            pad = DummyPad()
            profile.apply(protocol.PadState(look_x=1.0, look_y=-1.0), pad)
            pad.flush()
            axes = pad.snapshot()["axes"]
            assert axes["RX"] > 0, f"{profile.id}: el stick derecho no llega"
            assert axes["RY"] < 0, f"{profile.id}: el stick derecho no llega"


def test_player_slots_are_reused():
    """El numero de jugador libre mas bajo, reutilizando huecos.

    Si el jugador 1 se desconecta y vuelve, tiene que volver a ser el 1. Con un
    contador que solo sube, en una tarde de partidas acabarias siendo el
    jugador 9 estando solo tu.
    """
    from receiver.server import Receiver, ReceiverConfig
    import tempfile as _tempfile

    class SesionFalsa:
        def __init__(self, player):
            self.player = player

    with _tempfile.TemporaryDirectory() as tmp:
        receptor = Receiver(ReceiverConfig.load(Path(tmp)))

        primeros = []
        for _ in range(3):
            numero = receptor._assign_player()
            receptor.sessions.add(SesionFalsa(numero))
            primeros.append(numero)
        assert primeros == [1, 2, 3], primeros

        # Se va el jugador 2
        for sesion in list(receptor.sessions):
            if sesion.player == 2:
                receptor.sessions.discard(sesion)
        assert receptor._assign_player() == 2, "deberia reutilizar el hueco del 2"


# ── Empaquetado ─────────────────────────────────────────────────────────
# El .exe se compila en Windows y aqui no se puede probar, pero si se puede
# comprobar todo lo que hace que ese .exe funcione: que las rutas de los
# recursos sean las que el paquete va a tener, que la receta de PyInstaller
# copie justo esas, y que el icono este bien formado.

def test_recursos_apunta_al_proyecto_sin_empaquetar():
    from receiver.recursos import raiz, recurso

    assert (raiz() / "receiver" / "__init__.py").is_file()
    assert recurso("web", "index.html").is_file()
    assert recurso("receiver", "profiles", "gamepad.json").is_file()


def test_recursos_sigue_a_pyinstaller_al_empaquetar():
    from receiver import recursos

    # PyInstaller descomprime en una carpeta temporal y deja la ruta aqui.
    with tempfile.TemporaryDirectory() as tmp:
        anterior = getattr(sys, "_MEIPASS", None)
        sys._MEIPASS = tmp
        try:
            assert recursos.raiz() == Path(tmp)
            assert recursos.recurso("web") == Path(tmp) / "web"
        finally:
            if anterior is None:
                del sys._MEIPASS
            else:
                sys._MEIPASS = anterior

    # Y al salir del modo empaquetado vuelve a mirar el proyecto.
    assert (recursos.raiz() / "web").is_dir()


def test_el_spec_copia_lo_que_recursos_busca():
    """La receta de PyInstaller y `recursos.py` tienen que estar de acuerdo.

    Si alguien mueve `web/` o cambia el destino en el spec, el .exe compila
    igual de bien y luego no encuentra ni una pagina. Eso solo se ve al
    ejecutarlo, y solo en Windows: mejor cazarlo aqui.
    """
    from receiver.recursos import raiz

    spec = (raiz() / "build" / "AppGiroscopio.spec").read_text(encoding="utf-8")
    destinos = re.findall(r'\(str\(RAIZ[^)]*\),\s*"([^"]+)"\)', spec)
    assert destinos, "no encontre la lista de datos en el spec"

    # Cada destino del spec es la ruta que `recurso()` construira dentro del .exe.
    esperados = {"web", "receiver/profiles"}
    assert esperados <= set(destinos), f"al spec le faltan {esperados - set(destinos)}"

    for destino in esperados:
        assert raiz().joinpath(*destino.split("/")).is_dir()


def test_el_icono_de_windows_esta_completo():
    """Un .ico mal armado no rompe la compilacion: sale un icono en blanco."""
    from receiver.recursos import raiz

    datos = (raiz() / "build" / "AppGiroscopio.ico").read_bytes()
    reservado, tipo, cuantos = struct.unpack("<HHH", datos[:6])
    assert (reservado, tipo) == (0, 1), "no es un archivo de iconos"
    assert cuantos >= 4, f"solo trae {cuantos} tamanios"

    lados, fin = [], 6 + 16 * cuantos
    for i in range(cuantos):
        ancho, alto, _, _, planos, bits, tamanio, donde = struct.unpack(
            "<BBBBHHII", datos[6 + 16 * i:22 + 16 * i]
        )
        lado = ancho or 256                      # el 256 se escribe como 0
        assert donde + tamanio <= len(datos), f"la imagen de {lado}px se sale del archivo"
        assert (planos, bits) == (1, 32), f"{lado}px no es de 32 bits"
        lados.append(lado)
        fin = max(fin, donde + tamanio)

    assert fin == len(datos), "hay bytes sueltos al final del icono"
    # Windows pide estos de verdad: 16 en las listas, 32 en la barra de tareas,
    # 48 en el escritorio, 256 en la vista de iconos grandes.
    assert {16, 32, 48, 256} <= set(lados), f"faltan tamanios: {sorted(lados)}"


def test_arranca_con_la_carpeta_de_usuario_sin_crear():
    """El primer doble clic, en una PC donde `~/.appgiroscopio` aun no existe.

    Esto fallaba de verdad: `logging.basicConfig` abria el archivo de registro
    antes de que nadie creara la carpeta, el programa moria de un
    FileNotFoundError y, al no tener consola, no se veia absolutamente nada.

    Para que la prueba comprueba algo hacen falta dos cosas, y sin ellas pasa
    sin mirar nada: fingir que estamos dentro del .exe (si no, no se escribe
    ningun archivo) y vaciar los manejadores del logger raiz (si no,
    `basicConfig` se va de vacio en cuanto ve uno puesto).
    """
    from receiver import app

    with tempfile.TemporaryDirectory() as tmp, _registro_limpio():
        destino = Path(tmp) / "todavia" / "no" / "existe"
        llamadas = []

        async def correr_falso(user_dir, abrir_ventana=True):
            llamadas.append((user_dir, abrir_ventana))
            return 0

        original = app.correr
        app.correr = correr_falso
        try:
            codigo = app.main(["--user-dir", str(destino), "--sin-ventana", "--saltar-driver"])
        finally:
            app.correr = original

        assert codigo == 0, "el arranque devolvio error"
        assert destino.is_dir(), "no se creo la carpeta de configuracion"
        assert (destino / "appgiroscopio.log").is_file(), "no se escribio el registro"
        assert llamadas and llamadas[0][1] is False


def test_el_registro_no_impide_arrancar():
    """Sin poder escribir el registro se sigue igual: es un fastidio, no un fin."""
    import logging
    from receiver import app

    with tempfile.TemporaryDirectory() as tmp, _registro_limpio():
        # Un archivo donde deberia ir la carpeta: crearla es imposible.
        estorbo = Path(tmp) / "estorbo"
        estorbo.write_text("no soy una carpeta")
        app._configurar_registro(estorbo / "dentro")
        assert logging.getLogger().handlers, "se quedo sin ningun manejador"


@contextlib.contextmanager
def _registro_limpio():
    """Finge el modo empaquetado y deja el logger raiz como estaba al salir.

    Cierra los manejadores que se hayan puesto dentro. Es imprescindible, y no
    por limpieza: en Windows no se puede borrar un archivo que sigue abierto,
    asi que la carpeta temporal de la prueba tiene que ser el contexto de fuera
    para que esto corra antes que su borrado.
    """
    import logging

    raiz = logging.getLogger()
    previos, nivel = raiz.handlers[:], raiz.level
    congelado = getattr(sys, "frozen", None)
    raiz.handlers.clear()
    sys.frozen = True
    try:
        yield
    finally:
        for h in raiz.handlers:
            if h not in previos:
                h.close()
        raiz.handlers[:] = previos
        raiz.setLevel(nivel)
        if congelado is None:
            del sys.frozen
        else:
            sys.frozen = congelado



def test_cerrar_la_ventana_cierra_la_aplicacion():
    """Cerrar la ventana del panel tiene que cerrar el programa entero.

    Sin esto el proceso seguia vivo, invisible y sin icono en ninguna parte:
    solo se podia matar desde el Administrador de tareas, y el instalador no
    podia actualizar porque Windows cierra programas pidiendoselo a sus
    ventanas y este no tenia ninguna.
    """
    import asyncio
    from receiver import app

    cerrado = []
    ventana = _VentanaFalsa(vive_segundos=0.3)

    original = app.GRACIA_VENTANA
    app.GRACIA_VENTANA = 0.1          # sin esto la prueba tardaria 10 segundos
    try:
        asyncio.run(_con_limite(app.vigilar_ventana(ventana, lambda: cerrado.append(True))))
    finally:
        app.GRACIA_VENTANA = original

    assert cerrado, "cerrar la ventana no cerro la aplicacion"


def test_un_navegador_que_cede_el_paso_no_cierra_la_aplicacion():
    """Un navegador puede arrancar y pasarle el trabajo a otro proceso suyo.

    El que lanzamos termina enseguida, pero el usuario no ha cerrado nada: la
    ventana esta ahi. Cerrar la aplicacion en ese momento seria cerrarsela en
    la cara justo despues de abrirla.
    """
    import asyncio
    from receiver import app

    cerrado = []
    ventana = _VentanaFalsa(vive_segundos=0.1)

    original = app.GRACIA_VENTANA
    app.GRACIA_VENTANA = 5.0
    try:
        asyncio.run(_con_limite(app.vigilar_ventana(ventana, lambda: cerrado.append(True))))
    finally:
        app.GRACIA_VENTANA = original

    assert not cerrado, "cerro la aplicacion por un relevo entre procesos del navegador"


class _VentanaFalsa:
    """Un proceso de navegador de mentira que muere cuando toca.

    La cuenta atras empieza en el primer sondeo, no al construirlo. Importa: en
    la prueba de punta a punta esto se crea antes de arrancar el receptor, que
    tarda lo suyo en generar el certificado, y con la cuenta empezada al
    construirlo la ventana ya llevaba rato muerta cuando el vigilante miraba
    por primera vez. El vigilante lo tomaba por un relevo entre procesos del
    navegador y la prueba se colgaba, a veces si y a veces no.
    """

    def __init__(self, vive_segundos: float) -> None:
        self._vive = vive_segundos
        self._muere_en: float | None = None

    def poll(self):
        ahora = time.monotonic()
        if self._muere_en is None:
            self._muere_en = ahora + self._vive
        return None if ahora < self._muere_en else 0


async def _con_limite(corrutina, segundos: float = 10.0):
    import asyncio
    return await asyncio.wait_for(corrutina, timeout=segundos)


def test_el_instalador_busca_la_misma_marca_que_deja_el_programa():
    """Los dos nombres tienen que coincidir, y viven en archivos distintos.

    Si alguien renombra uno y no el otro, todo compila igual: el instalador
    simplemente deja de ver la aplicacion abierta y vuelve el error confuso de
    Windows. Un fallo silencioso que solo aparece al actualizar.
    """
    import re
    from receiver.app import MUTEX
    from receiver.recursos import raiz

    iss = (raiz() / "build" / "instalador.iss").read_text(encoding="utf-8")
    linea = re.search(r"^AppMutex=(.+)$", iss, re.M)
    assert linea, "el instalador no declara AppMutex"

    nombres = [n.strip().replace("{#Nombre}", "AppGiroscopio")
               for n in linea.group(1).split(",")]
    assert MUTEX in nombres, f"{MUTEX} no esta entre {nombres}"
    assert f"Global\\{MUTEX}" in nombres, "falta la marca global"


def test_la_aplicacion_se_cierra_sola_al_cerrarse_la_ventana():
    """De punta a punta: se levanta el receptor de verdad y se cierra la ventana.

    Comprueba el cableado, que es lo que las pruebas de `vigilar_ventana` no
    ven: que `correr` se entere del proceso del navegador y monte el vigilante.
    """
    import asyncio
    import json
    import socket
    from receiver import app

    with tempfile.TemporaryDirectory() as tmp:
        user_dir = Path(tmp)
        with socket.socket() as s_:                 # un puerto libre de verdad
            s_.bind(("127.0.0.1", 0))
            puerto = s_.getsockname()[1]
        (user_dir / "config.json").write_text(
            json.dumps({"port": puerto, "backend": "dummy", "discovery": False}),
            encoding="utf-8")

        ventana = _VentanaFalsa(vive_segundos=0.5)
        original_abrir, original_gracia = app.abrir_panel, app.GRACIA_VENTANA
        app.abrir_panel = lambda url, perfil: ventana
        app.GRACIA_VENTANA = 0.1
        try:
            codigo = asyncio.run(_con_limite(app.correr(user_dir), segundos=30))
        finally:
            app.abrir_panel, app.GRACIA_VENTANA = original_abrir, original_gracia

    assert codigo == 0, "el receptor no termino limpio al cerrarse la ventana"


def test_abrirlo_dos_veces_no_da_error():
    """Abrir el programa estando ya abierto: la segunda copia se aparta.

    Antes la segunda intentaba escuchar en el mismo puerto, chocaba con la
    primera y mostraba un error de Windows ("solo se permite un uso de cada
    direccion de socket"). Lo que espera cualquiera es que reaparezca la
    ventana de la que ya estaba.
    """
    import asyncio
    import json
    import socket
    from receiver import app

    async def prueba():
        with tempfile.TemporaryDirectory() as tmp:
            user_dir = Path(tmp)
            with socket.socket() as s_:
                s_.bind(("127.0.0.1", 0))
                puerto = s_.getsockname()[1]
            (user_dir / "config.json").write_text(
                json.dumps({"port": puerto, "backend": "dummy", "discovery": False}),
                encoding="utf-8")

            ventana = _VentanaFalsa(vive_segundos=1e9)      # no se cierra sola
            original, gracia = app.abrir_panel, app.GRACIA_VENTANA
            app.abrir_panel = lambda url, perfil: ventana
            # Sin bajar la gracia, cerrar la ventana a los pocos segundos de
            # abrirla se toma por un relevo del navegador y no cierra nada.
            app.GRACIA_VENTANA = 0.1
            paneles = []
            try:
                primera = asyncio.create_task(app.correr(user_dir))
                for _ in range(60):                          # esperar a que escuche
                    await asyncio.sleep(0.25)
                    if await app.instancia_abierta(puerto):
                        break
                else:
                    raise AssertionError("la primera copia nunca llego a escuchar")

                # La segunda: no debe abrir servidor, solo la ventana.
                app.abrir_panel = lambda url, perfil: paneles.append(url)
                codigo = await asyncio.wait_for(app.correr(user_dir), timeout=20)

                assert codigo == 0, "la segunda copia devolvio error"
                assert paneles and str(puerto) in paneles[0], (
                    f"no reabrio el panel de la copia existente: {paneles}")

                ventana._muere_en = 0                        # cerrar la ventana
                assert await asyncio.wait_for(primera, timeout=20) == 0
            finally:
                app.abrir_panel, app.GRACIA_VENTANA = original, gracia

    asyncio.run(_con_limite(prueba(), segundos=90))


def test_si_el_puerto_esta_ocupado_usa_el_siguiente():
    """Ocupado por otro programa: se prueba el siguiente en vez de rendirse."""
    import asyncio
    import socket
    from aiohttp import web as aweb
    from receiver import app

    async def prueba():
        estorbo = socket.socket()
        estorbo.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        estorbo.bind(("127.0.0.1", 0))
        estorbo.listen(1)
        puerto = estorbo.getsockname()[1]

        runner = aweb.AppRunner(aweb.Application(), access_log=None)
        await runner.setup()
        original = app.ESPERA_PUERTO
        app.ESPERA_PUERTO = 0.5      # sin esto la prueba esperaria 8 segundos
        try:
            _, elegido = await app.escuchar(runner, "127.0.0.1", puerto, None)
            assert elegido != puerto, "se quedo con el puerto ocupado"
            assert elegido <= puerto + app.PUERTOS_ALTERNATIVOS
        finally:
            app.ESPERA_PUERTO = original
            await runner.cleanup()
            estorbo.close()

    asyncio.run(_con_limite(prueba(), segundos=60))


def test_no_confunde_otro_programa_con_una_copia_nuestra():
    """Que algo conteste en el puerto no significa que sea AppGiroscopio."""
    import asyncio
    import socket
    from aiohttp import web as aweb
    from receiver import app

    async def prueba():
        with socket.socket() as s_:
            s_.bind(("127.0.0.1", 0))
            puerto = s_.getsockname()[1]

        ajeno = aweb.Application()
        ajeno.router.add_get("/api/status", lambda r: aweb.json_response({"app": "OtraCosa"}))
        runner = aweb.AppRunner(ajeno, access_log=None)
        await runner.setup()
        sitio = aweb.TCPSite(runner, "127.0.0.1", puerto)
        await sitio.start()
        try:
            assert not await app.instancia_abierta(puerto), (
                "tomo otro programa por una copia nuestra")
        finally:
            await runner.cleanup()

    asyncio.run(_con_limite(prueba(), segundos=30))


def _run_all() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"  ok   {test.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  FALLA {test.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} pruebas pasaron")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
