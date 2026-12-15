# Protocolo

Para escribir otro cliente (una app nativa, un script, un mando fisico casero).

La fuente de verdad es `receiver/protocol.py`; `web/js/protocol.js` es su
espejo del lado del navegador, y hay una prueba que compara los dos.

## Transporte

WebSocket en `/ws`, sobre HTTPS (`wss://`) salvo que el receptor haya arrancado
con `--no-tls`.

- Frames **binarios** para el estado y los mensajes de vuelta.
- Frames de **texto (JSON)** para configuracion y avisos.
- **Sin compresion.** `permessage-deflate` agrega copias y CPU por paquete y no
  sirve de nada en 26 bytes.
- El receptor pone `TCP_NODELAY` en el socket.

## Paquete de estado (cliente → receptor)

26 bytes, little endian, sin padding. En Python: `struct.Struct('<BBIhHHhhhhhI')`.

| Offset | Tipo | Campo | Rango |
|--------|------|-------|-------|
| 0 | u8 | `msg_type` | `0x01` |
| 1 | u8 | `seq` | contador que da la vuelta en 256 |
| 2 | u32 | `t_client` | ms del reloj del cliente |
| 6 | i16 | `steering` | -32767..32767 |
| 8 | u16 | `throttle` | 0..65535 |
| 10 | u16 | `brake` | 0..65535 |
| 12 | i16 | `stick_x` | -32767..32767 |
| 14 | i16 | `stick_y` | -32767..32767 (+ = arriba) |
| 16 | i16 | `look_x` | -32767..32767 |
| 18 | i16 | `look_y` | -32767..32767 (+ = arriba) |
| 20 | i16 | `air` | -32767..32767 (+ = subir) |
| 22 | u32 | `buttons` | mascara de bits |

`t_client` se devuelve tal cual en el eco. El cliente lo usa para medir el RTT
sin mandar nada extra: manda su reloj, le vuelve su reloj, resta.

### Bits de `buttons`

El indice **es** el numero de bit. Solo se puede agregar al final; cambiar el
orden rompe a los clientes viejos.

```
 0 handbrake    7 a           14 r3          21 air_down
 1 horn         8 b           15 start       22 custom1
 2 camera       9 x           16 back        23 custom2
 3 dpad_up     10 y           17 guide       24 custom3
 4 dpad_down   11 lb          18 shift_up    25 custom4
 5 dpad_left   12 rb          19 shift_down  26 custom5
 6 dpad_right  13 l3          20 air_up      27 custom6
```

## Ping (cliente → receptor)

6 bytes: `<BBI` = `0x02`, `seq`, `t_client`. Solo hace falta si el cliente
quiere medir latencia sin mandar estado.

## Eco (receptor → cliente)

6 bytes: `<BBI` = `0x82`, `seq`, `t_client`. Se manda por **cada** paquete de
estado y por cada ping, en el mismo turno del event loop.

## Vibracion (receptor → cliente)

4 bytes: `<BBBB` = `0x81`, `motor_grande`, `motor_chico`, reservado.
Ambos motores van de 0 a 255. Es lo que el juego le pide al mando virtual,
reenviado tal cual.

## Mensajes JSON

### Receptor → cliente

Al conectar, `hello`:

```json
{
  "type": "hello",
  "protocol": 1,
  "pcName": "MI-PC",
  "backend": "vigem-x360",
  "profile": { "...": "perfil activo completo" },
  "profiles": [{ "id": "forza", "name": "Forza Horizon 4 / 5" }],
  "buttons": ["handbrake", "horn", "..."],
  "axes": ["steering", "throttle", "..."],
  "multiController": false
}
```

`buttons` y `axes` vienen en el orden canonico: un cliente puede construir su
mascara de bits desde ahi en vez de tener la lista quemada en el codigo.

Cuando cambia el perfil, `{"type": "profile", "profile": {...}}`.
Ante un problema, `{"type": "error", "message": "..."}`.

### Cliente → receptor

```json
{"type": "identify", "device": "nombre o user agent"}
{"type": "selectProfile", "id": "forza"}
{"type": "ping", "t": 12345}
```

## Comportamiento del receptor

**Watchdog.** Si pasan 500 ms sin recibir un paquete de estado, el receptor
suelta todos los controles de esa sesion. Sin esto, un celular que se desconecta
de golpe dejaria el acelerador pegado. **Manda al menos un paquete cada 500 ms
aunque nada haya cambiado.** El cliente web usa 40 ms de keepalive.

**Ultimo gana.** No hay colas ni interpolacion. Si llegan dos paquetes juntos,
el segundo pisa al primero. Un dato viejo no sirve de nada en un mando.

**`seq` es solo para estadistica.** El receptor no reordena ni pide
retransmisiones; usa los huecos para contar paquetes perdidos y ya.

**Un mando por sesion en modo `--multi`**, o uno compartido por todas las
sesiones en modo normal.

## Descubrimiento en LAN

El receptor escucha UDP en el puerto **45990**. Si le mandas un datagrama que
empiece con `APPGIRO?` (broadcast sirve), responde con:

```json
{"name": "MI-PC", "url": "https://192.168.1.42:8443/"}
```

El cliente web no lo usa (los navegadores no pueden mandar UDP); esta para
clientes nativos.

## API HTTP

```
GET    /api/status              estado, clientes conectados y sus valores en vivo
GET    /api/profiles            todos los perfiles + nombres validos de entradas y salidas
POST   /api/profiles            guarda un perfil (crea o actualiza)
POST   /api/profiles/select     activa un perfil: {"id": "forza"}
DELETE /api/profiles/{id}       borra un perfil del usuario (los de fabrica no)
```

Los perfiles se validan al guardar: si apuntas a un eje o boton que no existe,
responde 400 con el mensaje explicando cual y cuales son los validos.

## Ejemplo minimo

```python
import asyncio, struct, aiohttp

STATE = struct.Struct("<BBIhHHhhhhhI")

async def main():
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect("ws://127.0.0.1:8443/ws", compress=0) as ws:
            for i in range(600):                      # 5 segundos a 120 Hz
                ws_packet = STATE.pack(
                    0x01, i & 0xFF, i * 8,            # tipo, seq, reloj
                    int(20000 * (i % 100 < 50 or -1)),  # volante a un lado y al otro
                    40000, 0,                         # gas, freno
                    0, 0, 0, 0, 0,                    # sticks, camara, aire
                    1 << 0,                           # freno de mano apretado
                )
                await ws.send_bytes(ws_packet)
                await asyncio.sleep(1 / 120)

asyncio.run(main())
```

`tools/latency_test.py` es una version completa de esto, con medicion de RTT.

## Acceso

Desde otra maquina hay que presentar el token (`?t=...` en la URL o la cookie
`appgiro_token`) en `/ws` y `/api/*`. Si se manda `Origin`, debe coincidir con
`Host`. `/api/quit` solo se acepta desde la propia PC.

Cierres del WebSocket: `4001` sin permiso, `4002` mando ocupado (sin `--multi`).
