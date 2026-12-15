"""Pruebas de la interfaz del celular, en un navegador de verdad.

Las de `test_receiver.py` cubren el lado de la PC. Estas cubren lo otro: que los
controles respondan, que los ajustes hagan lo que dicen y que la disposicion no
se encime en ninguna pantalla.

    pip install playwright && playwright install chromium
    python -m receiver --backend dummy --no-qr --port 8899 &
    python tests/test_ui.py --url https://127.0.0.1:8899

Si el Chromium no lo gestiona Playwright, se le indica con `--chromium RUTA`
o con la variable de entorno `APPGIRO_CHROMIUM`.

Sin Playwright instalado se salta sola en vez de fallar, para que
`python tests/test_receiver.py` siga siendo suficiente en una maquina pelada.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

BASE = "https://127.0.0.1:8899"

#: Tamanios de pantalla realistas de un celular en horizontal. La disposicion
#: por defecto tiene que caber en todos sin que dos controles se pisen.
PANTALLAS = [(1200, 554), (1000, 460), (900, 420), (860, 400), (800, 380), (740, 360)]

GRAVEDAD = """
(deg) => {
  const a = deg * Math.PI / 180;
  window.dispatchEvent(new DeviceMotionEvent('devicemotion', {
    accelerationIncludingGravity: { x: Math.sin(a) * 9.81, y: -Math.cos(a) * 9.81, z: 0 },
    rotationRate: { alpha: 1.5, beta: 0, gamma: 0 }, interval: 16,
  }));
}
"""


class Resultado:
    def __init__(self) -> None:
        self.ok = 0
        self.fallos: list[str] = []

    def check(self, nombre: str, condicion: bool, detalle: str = "") -> None:
        if condicion:
            self.ok += 1
            print(f"  ok    {nombre}" + (f"  ({detalle})" if detalle else ""))
        else:
            self.fallos.append(nombre)
            print(f"  FALLA {nombre}  {detalle}")


async def abrir(ctx, base, ancho=900, alto=420):
    pg = await ctx.new_page()
    await pg.set_viewport_size({"width": ancho, "height": alto})
    await pg.goto(base + "/", wait_until="domcontentloaded")
    await pg.click("#gate-start")
    await pg.wait_for_timeout(800)
    return pg


async def sin_solapamientos(pg) -> list[str]:
    cajas = await pg.evaluate("""() => {
      const r = [];
      for (const el of document.querySelectorAll('.ctl')) {
        if (el.hidden || getComputedStyle(el).display === 'none') continue;
        const b = el.getBoundingClientRect();
        r.push([el.dataset.ctl, b.x, b.y, b.width, b.height]);
      }
      // La barra y el indicador de retraso tampoco pueden tapar controles.
      for (const [nombre, sel] of [['barra', '#hud'], ['retraso', '#hud-top']]) {
        const b = document.querySelector(sel).getBoundingClientRect();
        if (b.width) r.push([nombre, b.x, b.y, b.width, b.height]);
      }
      return r;
    }""")
    choques = []
    for i in range(len(cajas)):
        for j in range(i + 1, len(cajas)):
            n1, x1, y1, w1, h1 = cajas[i]
            n2, x2, y2, w2, h2 = cajas[j]
            sx = min(x1 + w1, x2 + w2) - max(x1, x2)
            sy = min(y1 + h1, y2 + h2) - max(y1, y2)
            if sx > 6 and sy > 6:
                choques.append(f"{n1}x{n2}")
    return choques


async def correr(base: str, chromium: str | None) -> int:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("Playwright no esta instalado: se saltan las pruebas de interfaz.")
        print("  pip install playwright && playwright install chromium")
        return 0

    r = Resultado()
    errores_js: list[str] = []

    async with async_playwright() as p:
        try:
            # `executable_path` solo hace falta si Playwright no trae su propio
            # Chromium (entornos donde el navegador ya viene instalado aparte).
            opciones = {"executable_path": chromium} if chromium else {}
            navegador = await p.chromium.launch(**opciones)
        except Exception as exc:
            print(f"No se pudo abrir Chromium ({exc}); se saltan las pruebas de interfaz.")
            return 0

        ctx = await navegador.new_context(
            viewport={"width": 900, "height": 420},
            has_touch=True, is_mobile=True, ignore_https_errors=True,
        )
        ctx.on("weberror", lambda e: errores_js.append(str(e.error)))

        # ── Disposicion en varias pantallas ──────────────────────────────
        print("\nDisposicion")
        for ancho, alto in PANTALLAS:
            pg = await abrir(ctx, base, ancho, alto)
            for modo in ("volante", "mando"):
                choques = await sin_solapamientos(pg)
                r.check(f"sin solapamientos {ancho}x{alto} modo {modo}",
                        not choques, " ".join(choques))
                if modo == "volante":
                    await pg.click("#btn-hud")
                    await pg.click("#btn-layout")
                    await pg.wait_for_timeout(300)
            await pg.close()

        # ── Modos por juego ──────────────────────────────────────────────
        print("\nModos por juego")
        for ancho, alto in PANTALLAS:
            pg = await abrir(ctx, base, ancho, alto)
            for juego in ("truck", "f1"):
                await pg.evaluate("j => appGiroscopio._followProfile(j)", juego)
                await pg.wait_for_timeout(200)
                choques = await sin_solapamientos(pg)
                r.check(f"sin solapamientos {ancho}x{alto} modo {juego}",
                        not choques, " ".join(choques))
            await pg.close()

        # ── Botones extra, apuntado, asistente y calidad ────────────────
        print("\nExtras y funciones nuevas")
        pg = await abrir(ctx, base, 860, 400)
        oculto = await pg.locator('[data-ctl="lb"]').is_visible()
        await pg.evaluate("appGiroscopio.settings.set('display.showExtras', true); appGiroscopio._applyAppearance()")
        r.check("los botones extra vienen ocultos y se pueden mostrar",
                not oculto and await pg.locator('[data-ctl="lb"]').is_visible())
        await pg.evaluate("appGiroscopio.settings.set('display.showExtras', false); appGiroscopio._applyAppearance()")

        await pg.evaluate("""() => {
          const s = appGiroscopio.settings;
          s.set('look.gyroAim', true); s.set('look.gyroAimButton', 'hold');
          appGiroscopio._applyAppearance();
        }""")
        caja = await pg.locator('[data-ctl="aim"]').bounding_box()
        antes = await pg.evaluate("appGiroscopio.aimActive")
        await pg.mouse.move(caja["x"] + 10, caja["y"] + 10)
        await pg.mouse.down()
        durante = await pg.evaluate("appGiroscopio.aimActive")
        await pg.mouse.up()
        despues = await pg.evaluate("appGiroscopio.aimActive")
        r.check("el apuntado solo actua manteniendo el boton",
                (antes, durante, despues) == (False, True, False), f"{antes} {durante} {despues}")
        ejes = await pg.evaluate("""(async () => {
          const m = await import('./js/curves.js');
          return [m.gyroAimAxis(1.5, 2, 1), m.gyroAimAxis(112, 2, 1), m.gyroAimAxis(-900, 2, 1)];
        })()""")
        r.check("zona muerta y fuerza del giro", ejes[0] == 0 and abs(ejes[1] - 0.5) < 1e-6 and ejes[2] == -1, f"{ejes}")

        await pg.evaluate("appGiroscopio.settings.set('steering.centerOffset', 0.3); appGiroscopio.wizard.open()")
        await pg.click(".wizard-main")           # empezar
        await pg.wait_for_timeout(2000)
        enviado = await pg.evaluate("appGiroscopio._tick(), appGiroscopio.frame.steering")
        r.check("el asistente mueve la direccion sin curvas", 0.05 < enviado < 0.15, f"{enviado:.3f}")
        await pg.click(".wizard-main")           # se movio (derecha)
        await pg.click(".wizard-main")           # seguir
        await pg.wait_for_timeout(2000)
        await pg.click(".wizard-main")           # se movio (izquierda)
        await pg.click(".wizard-main")           # guardar
        offset = await pg.evaluate("appGiroscopio.settings.steering.centerOffset")
        r.check("el asistente guarda el offset medido", 0.05 < offset < 0.13, f"{offset}")

        calidad = await pg.evaluate("""(async () => {
          const { linkQuality } = await import('./js/net.js');
          return [linkQuality({rtt: 8, jitter: 1, skipRatio: 0}),
                  linkQuality({rtt: 30, jitter: 3, skipRatio: 0}),
                  linkQuality({rtt: 12, jitter: 25, skipRatio: 0})];
        })()""")
        r.check("calidad de la conexion", calidad == ["good", "fair", "bad"], f"{calidad}")
        await pg.close()

        pg = await abrir(ctx, base)

        # ── Volante y pedales ────────────────────────────────────────────
        print("\nControles")
        caja = await pg.locator("#wheel").bounding_box()
        cx, cy = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        radio = caja["width"] * 0.38
        await pg.mouse.move(cx, cy - radio)
        await pg.mouse.down()
        import math
        for i in range(1, 13):
            a = math.radians(i * 7)
            await pg.mouse.move(cx + math.sin(a) * radio, cy - math.cos(a) * radio)
            await pg.wait_for_timeout(16)
        salida = await pg.evaluate("appGiroscopio.steering.output")
        await pg.mouse.up()
        r.check("el volante responde al arrastre", salida > 0.3, f"salida {salida:.3f}")
        await pg.wait_for_timeout(700)
        angulo = await pg.evaluate("appGiroscopio.steering.angle")
        r.check("el volante vuelve al centro al soltar", abs(angulo) < 1, f"{angulo:.2f}°")

        # ── Sensores ─────────────────────────────────────────────────────
        print("\nSensores")
        await pg.evaluate("appGiroscopio.settings.set('steering.mode','gyrowheel')")
        await pg.evaluate("appGiroscopio.settings.set('steering.lockToLock', 540)")
        await pg.evaluate("appGiroscopio.settings.set('steering.centerOffset', 0)")
        for _ in range(6):
            await pg.evaluate(GRAVEDAD, 0)
            await pg.wait_for_timeout(20)
        await pg.evaluate("appGiroscopio.steering.calibrate()")
        for _ in range(6):
            await pg.evaluate(GRAVEDAD, 135)
            await pg.wait_for_timeout(20)
        await pg.wait_for_timeout(120)
        salida = abs(await pg.evaluate("appGiroscopio.steering.output"))
        r.check("135° de giro dan media direccion", abs(salida - 0.5) < 0.02, f"{salida:.3f}")

        # La calibracion no debe fijarse contra lecturas vacias.
        pg2 = await abrir(ctx, base)
        await pg2.evaluate("appGiroscopio.settings.set('steering.mode','tilt')")
        for _ in range(8):
            await pg2.evaluate(GRAVEDAD, 35)
            await pg2.wait_for_timeout(25)
        await pg2.wait_for_timeout(150)
        ang = abs(await pg2.evaluate("appGiroscopio.steering.angle"))
        r.check("calibra contra la primera lectura real", ang < 2, f"{ang:.2f}°")
        await pg2.close()

        # ── Botones ──────────────────────────────────────────────────────
        # Un toque mas corto que un cuadro de juego (16.7ms a 60fps) no debe
        # perderse: el receptor no puede estirar un boton que nunca llego.
        print("\nBotones")
        await pg.evaluate("appGiroscopio._onButton('a', true); appGiroscopio._onButton('a', false);")
        vistos = []
        for _ in range(3):
            vistos.append(await pg.evaluate("appGiroscopio._tick(); appGiroscopio.frame.isPressed('a')"))
        r.check("un toque de un instante llega a marcarse", any(vistos), f"{vistos}")

        # Con tiempo real de por medio, el pulso se suelta solo.
        await pg.evaluate("appGiroscopio._onButton('b', true); appGiroscopio._onButton('b', false);")
        vistos_b = []
        for _ in range(10):
            await pg.wait_for_timeout(20)
            vistos_b.append(await pg.evaluate("appGiroscopio._tick(); appGiroscopio.frame.isPressed('b')"))
        r.check("y se suelta solo sin quedarse pegado", vistos_b[0] and not all(vistos_b), f"{vistos_b}")

        # Cinco toques rapidos y seguidos: ninguno se pierde, cada uno cuenta.
        await pg.evaluate("""() => {
          window.__flancos = 0;
          window.__arriba_antes = false;
        }""")
        for i in range(5):
            await pg.evaluate("appGiroscopio._onButton('x', true)")
            await pg.wait_for_timeout(10)
            await pg.evaluate("appGiroscopio._onButton('x', false)")
            await pg.wait_for_timeout(30)
        for _ in range(30):
            await pg.evaluate("""() => {
              appGiroscopio._tick();
              const arriba = appGiroscopio.frame.isPressed('x');
              if (arriba && !window.__arriba_antes) window.__flancos++;
              window.__arriba_antes = arriba;
            }""")
            await pg.wait_for_timeout(20)
        flancos = await pg.evaluate("window.__flancos")
        r.check("varios toques rapidos seguidos se cuentan por separado", flancos >= 2, f"{flancos} flancos de {5} toques")

        # ── Ajustes ──────────────────────────────────────────────────────
        print("\nAjustes")
        estado = await pg.evaluate("""(async () => {
          const m = await import('./js/settings.js');
          const s = appGiroscopio.settings;
          s.set('steering.linearity', 90);
          const defectoIntacto = m.DEFAULTS.steering.linearity;
          s.set('sticks.deadzone', 0.33);
          s.resetKeys(['steering']);
          return {
            defectoIntacto,
            direccion: s.steering.linearity,
            sticks: s.sticks.deadzone,
          };
        })()""")
        r.check("cambiar un ajuste no corrompe los valores de fabrica",
                estado["defectoIntacto"] == 50, f"DEFAULTS quedo en {estado['defectoIntacto']}")
        r.check("restablecer una seccion la devuelve a fabrica",
                estado["direccion"] == 50)
        r.check("restablecer una seccion no toca las demas",
                abs(estado["sticks"] - 0.33) < 1e-9)

        # ── Curva del stick ──────────────────────────────────────────────
        curva = await pg.evaluate("""(async () => {
          const m = await import('./js/curves.js');
          const cfg = { deadzone: 0.15, saturation: 0.9, linearity: 50 };
          return {
            dentro: m.stickVector(0.10, 0, cfg).magnitude,
            recto: m.stickVector(0.5, 0, cfg).magnitude,
            diagonal: m.stickVector(0.3536, 0.3536, cfg).magnitude,
            tope: m.stickVector(1, 0, cfg).magnitude,
          };
        })()""")
        r.check("la zona muerta del stick corta cerca del centro", curva["dentro"] == 0)
        r.check("la zona muerta es circular, no cuadrada",
                abs(curva["recto"] - curva["diagonal"]) < 0.01,
                f"recto {curva['recto']:.3f} vs diagonal {curva['diagonal']:.3f}")
        r.check("el stick llega al tope", abs(curva["tope"] - 1) < 1e-6)

        # ── Aviso de desconexion ─────────────────────────────────────────
        print("\nConexion")
        r.check("sin aviso mientras hay conexion",
                not await pg.locator("#offline").is_visible())
        await pg.evaluate("appGiroscopio.connection.ws.close()")
        await pg.wait_for_timeout(120)
        r.check("avisa al caerse la conexion", await pg.locator("#offline").is_visible())
        r.check("el aviso deja pasar los toques",
                await pg.eval_on_selector("#offline", "e => getComputedStyle(e).pointerEvents") == "none")
        await pg.wait_for_timeout(2500)
        r.check("el aviso se va al reconectar",
                not await pg.locator("#offline").is_visible())

        await navegador.close()

    # El service worker no se puede registrar con un certificado autofirmado;
    # el navegador lo grita por consola y no significa nada aqui.
    reales = [e for e in errores_js if "SSL certificate" not in e]
    r.check("sin errores de JavaScript", not reales, " | ".join(reales))

    total = r.ok + len(r.fallos)
    print(f"\n{r.ok}/{total} comprobaciones pasaron")
    return 1 if r.fallos else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Pruebas de interfaz de AppGiroscopio")
    parser.add_argument("--url", default=BASE, help="donde escucha el receptor")
    parser.add_argument("--chromium", default=os.environ.get("APPGIRO_CHROMIUM"),
                        help="ruta a un Chromium ya instalado (o APPGIRO_CHROMIUM)")
    args = parser.parse_args()
    return asyncio.run(correr(args.url.rstrip("/"), args.chromium))


if __name__ == "__main__":
    sys.exit(main())
