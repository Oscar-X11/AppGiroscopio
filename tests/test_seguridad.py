"""Pruebas de acceso, validacion y reparto del mando.

    python -m pytest tests/test_seguridad.py -q

Los clientes entran por 127.0.0.1 con un `Host` que no es local, para que el
receptor los trate como si vinieran de la red.
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receiver import protocol  # noqa: E402
from receiver.profiles import Profile, ProfileError  # noqa: E402
from receiver.server import STALE_SESSION, Receiver, ReceiverConfig  # noqa: E402

LAN = {"Host": "192.168.1.50:8443"}
AJENO = {"Origin": "https://sitio-ajeno.example"}


def con_receptor(prueba, **config):
    async def correr():
        with tempfile.TemporaryDirectory() as tmp:
            receptor = Receiver(ReceiverConfig(user_dir=Path(tmp), backend="dummy", **config))
            receptor.start_pad()
            receptor.on_quit = lambda: None
            runner = web.AppRunner(receptor.build_app())
            await runner.setup()
            sitio = web.TCPSite(runner, "127.0.0.1", 0)
            await sitio.start()
            base = f"http://127.0.0.1:{runner.addresses[0][1]}"
            try:
                async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as cliente:
                    await asyncio.wait_for(prueba(receptor, cliente, base), 20)
            finally:
                await runner.cleanup()
                receptor.stop_pad()

    asyncio.run(correr())


async def primer_mensaje(cliente, url, headers=None):
    ws = await cliente.ws_connect(url, headers=headers)
    return ws, await ws.receive_json()


def test_red_sin_token_no_entra():
    async def prueba(r, c, base):
        assert (await c.get(base + "/api/status", headers=LAN)).status == 403
        ws, msg = await primer_mensaje(c, base + "/ws", LAN)
        assert msg["type"] == "error"
        await ws.receive()
        assert ws.close_code == 4001
        assert not r.sessions
    con_receptor(prueba)


def test_el_token_del_qr_deja_cookie_y_abre_la_puerta():
    async def prueba(r, c, base):
        pagina = await c.get(f"{base}/?t={r.token}", headers=LAN)
        cookie = pagina.cookies["appgiro_token"]
        headers = {**LAN, "Cookie": f"appgiro_token={cookie.value}"}
        assert (await c.get(base + "/api/status", headers=headers)).status == 200
        ws, msg = await primer_mensaje(c, base + "/ws", headers)
        assert msg["type"] == "hello"
        await ws.close()
    con_receptor(prueba)


def test_token_equivocado_no_deja_cookie():
    async def prueba(r, c, base):
        pagina = await c.get(base + "/?t=malo", headers=LAN)
        assert "appgiro_token" not in pagina.cookies
    con_receptor(prueba)


def test_origen_ajeno_rechazado_aun_desde_la_pc():
    async def prueba(r, c, base):
        assert (await c.post(base + "/api/quit", headers=AJENO)).status == 403
        ws, msg = await primer_mensaje(c, base + "/ws", AJENO)
        assert msg["type"] == "error"
        await ws.close()
    con_receptor(prueba)


def test_salir_solo_desde_la_pc():
    async def prueba(r, c, base):
        url = f"{base}/api/quit?t={r.token}"
        assert (await c.post(url, headers=LAN)).status == 403
        assert (await c.post(base + "/api/quit")).status == 200
    con_receptor(prueba)


@pytest.mark.parametrize("pid", ["../../fuera", "../config", "a/b", "a\\b", "x" * 65])
def test_id_con_ruta_rechazado(pid):
    with pytest.raises(ProfileError):
        Profile.from_dict({"id": pid})


@pytest.mark.parametrize("cuerpo", [
    {"id": "a", "axes": {"steering": {"target": "LX", "scale": "abc"}}},
    {"id": "a", "axes": {"steering": {"target": "LX", "deadzone": "nan"}}},
    {"id": "a", "axes": [1]},
    {"id": "a", "buttons": "x"},
    [1, 2],
])
def test_perfil_mal_formado_da_400(cuerpo):
    async def prueba(r, c, base):
        assert (await c.post(base + "/api/profiles", json=cuerpo)).status == 400
    con_receptor(prueba)


def test_segundo_celular_no_pisa_al_primero():
    async def prueba(r, c, base):
        a, _ = await primer_mensaje(c, base + "/ws")
        await a.send_bytes(protocol.encode_state(protocol.PadState(seq=1, throttle=1.0)))
        await a.receive()  # eco
        b, msg = await primer_mensaje(c, base + "/ws")
        assert msg["type"] == "error"
        await b.receive()
        assert b.close_code == 4002
        assert r.pad.snapshot()["axes"]["RT"] == 1.0
        assert r.pad._rumble_cb is not None
        await a.close()
    con_receptor(prueba)


def test_una_sesion_muerta_deja_paso():
    async def prueba(r, c, base):
        a, _ = await primer_mensaje(c, base + "/ws")
        next(iter(r.sessions)).last_seen -= STALE_SESSION + 1
        b, msg = await primer_mensaje(c, base + "/ws")
        assert msg["type"] == "hello"
        assert len(r.sessions) == 1
        await a.receive()
        await asyncio.sleep(0.1)
        assert r.pad._rumble_cb is not None  # el de b sigue puesto
        await b.close()
    con_receptor(prueba)


def test_con_multi_entran_dos():
    async def prueba(r, c, base):
        a, _ = await primer_mensaje(c, base + "/ws")
        b, msg = await primer_mensaje(c, base + "/ws")
        assert msg["type"] == "hello" and msg["player"] == 2
        await a.close()
        await b.close()
    con_receptor(prueba, multi_controller=True)


# ── Perfil automatico ────────────────────────────────────────────────────
def test_el_juego_abierto_carga_su_perfil_y_respeta_el_cambio_manual():
    async def prueba(r, c, base):
        visto = ["eurotrucks2.exe"]
        r.detect_game = lambda: visto[0]
        await r.check_game()
        assert r.profile.id == "truck"
        r._set_profile(r.profiles.get("gta"))       # cambio a mano
        await r.check_game()
        assert r.profile.id == "gta"
        visto[0] = "chrome.exe"                     # alt-tab: no cuenta
        await r.check_game()
        visto[0] = "f1_24.exe"
        await r.check_game()
        assert r.profile.id == "f1" and r.seen_exe == "f1_24.exe"

    con_receptor(prueba)


def test_asociar_un_juego_nuevo_y_apagar_el_automatico():
    async def prueba(r, c, base):
        async with c.post(f"{base}/api/games", json={"exe": "MiJuego.exe", "profile": "f1"}) as resp:
            assert resp.status == 200
        r.detect_game = lambda: "mijuego.exe"
        await r.check_game()
        assert r.profile.id == "f1"
        async with c.post(f"{base}/api/games", json={"auto": False}) as resp:
            assert resp.status == 200
        r.detect_game = lambda: "amtrucks.exe"
        await r.check_game()
        assert r.profile.id == "f1"
        for cuerpo in ({"exe": "..\\x.exe", "profile": "f1"}, [1]):
            async with c.post(f"{base}/api/games", json=cuerpo) as resp:
                assert resp.status == 400
        async with c.post(f"{base}/api/games", json={"auto": True},
                          headers={"Origin": "https://otro.example"}) as resp:
            assert resp.status == 403

    con_receptor(prueba)


def test_el_qr_solo_apunta_a_direcciones_propias():
    async def prueba(r, c, base):
        r.public_url = "https://192.168.1.5:8443/"
        r.all_urls = [r.public_url, "https://192.168.42.10:8443/"]
        async with c.get(f"{base}/api/qr?host=192.168.42.10") as resp:
            assert resp.status == 200
        async with c.get(f"{base}/api/qr?host=evil.example") as resp:
            assert resp.status == 404

    con_receptor(prueba)
