"""Cliente de prueba: mide el retraso real del receptor sin usar el celular.

Se conecta al receptor como si fuera la app, manda paquetes de estado a la
frecuencia indicada y mide cuanto tarda en volver el eco.

    python tools/latency_test.py --url http://127.0.0.1:8443 --rate 120 --seconds 5

Sirve para dos cosas: comprobar que el receptor funciona sin tener el celular a
mano, y separar el retraso de la PC del retraso de la WiFi (corriendolo desde
la propia PC obtienes el piso de latencia; lo que el celular vea de mas es red).
"""

from __future__ import annotations

import argparse
import asyncio
import math
import ssl
import statistics
import sys
import time
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from receiver import protocol  # noqa: E402


async def run(url: str, rate: float, seconds: float, insecure: bool) -> int:
    ws_url = url.rstrip("/").replace("http://", "ws://").replace("https://", "wss://") + "/ws"

    connector = None
    if insecure and ws_url.startswith("wss://"):
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        connector = aiohttp.TCPConnector(ssl=context)

    period = 1.0 / rate
    pending: dict[int, float] = {}
    samples: list[float] = []
    lost = 0

    async with aiohttp.ClientSession(connector=connector) as session:
        async with session.ws_connect(ws_url, compress=0) as ws:
            print(f"conectado a {ws_url}")

            async def reader():
                nonlocal lost
                async for msg in ws:
                    if msg.type is aiohttp.WSMsgType.BINARY:
                        data = msg.data
                        if data and data[0] == protocol.MSG_PONG:
                            _, seq, t_client = _unpack_pong(data)
                            sent_at = pending.pop(t_client, None)
                            if sent_at is not None:
                                samples.append((time.perf_counter() - sent_at) * 1000)
                    elif msg.type is aiohttp.WSMsgType.TEXT:
                        pass

            reader_task = asyncio.create_task(reader())

            state = protocol.PadState()
            start = time.perf_counter()
            next_send = start
            counter = 0

            while time.perf_counter() - start < seconds:
                now = time.perf_counter()
                if now < next_send:
                    await asyncio.sleep(min(next_send - now, 0.002))
                    continue
                next_send += period

                elapsed = now - start
                # Un barrido senoidal, para que el receptor vea valores que
                # cambian de verdad y no un paquete repetido.
                state.steering = math.sin(elapsed * 2.0)
                state.throttle = (math.sin(elapsed) + 1) / 2
                state.brake = 0.0
                state.seq = counter & 0xFF
                state.t_client = int(elapsed * 1000)
                counter += 1

                pending[state.t_client] = time.perf_counter()
                await ws.send_bytes(protocol.encode_state(state))

            await asyncio.sleep(0.25)
            lost = len(pending)
            reader_task.cancel()

    if not samples:
        print("no volvio ningun eco: revisa que el receptor este corriendo")
        return 1

    samples.sort()
    print()
    print(f"  paquetes enviados   {counter}")
    print(f"  ecos recibidos      {len(samples)}")
    print(f"  sin respuesta       {lost}")
    print(f"  minimo              {samples[0]:.2f} ms")
    print(f"  mediana             {statistics.median(samples):.2f} ms")
    print(f"  promedio            {statistics.fmean(samples):.2f} ms")
    print(f"  p95                 {samples[int(len(samples) * 0.95)]:.2f} ms")
    print(f"  maximo              {samples[-1]:.2f} ms")
    return 0


def _unpack_pong(data: bytes) -> tuple[int, int, int]:
    import struct
    return struct.unpack("<BBI", data[:6])


def main() -> int:
    parser = argparse.ArgumentParser(description="Medidor de latencia del receptor")
    parser.add_argument("--url", default="https://127.0.0.1:8443")
    parser.add_argument("--rate", type=float, default=120)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--insecure", action="store_true", default=True,
                        help="acepta el certificado autofirmado del receptor")
    args = parser.parse_args()
    return asyncio.run(run(args.url, args.rate, args.seconds, args.insecure))


if __name__ == "__main__":
    sys.exit(main())
