# AppGiroscopio

Convierte tu celular en un **mando** y en un **volante** para jugar en la PC.
Sin comprar nada, sin instalar apps de tiendas y sin retraso perceptible.

Corres un programa en la PC, abres una direccion en el navegador del celular y
Windows empieza a ver un mando de Xbox 360 conectado. Los juegos no notan la
diferencia: para ellos es un mando normal.

```
   celular (navegador)                          PC (receptor)
┌────────────────────────┐   WebSocket    ┌────────────────────────┐
│ volante / pedales      │    26 bytes    │ decodifica el paquete  │
│ giroscopio             │ ─────────────► │ aplica el perfil       │
│ botones                │ ◄───────────── │ mueve el mando virtual │
│ vibracion              │  eco + rumble  │        ↓               │
└────────────────────────┘                │  ViGEm  →  el juego    │
                                          └────────────────────────┘
```

## Que sabe hacer

**Direccion (cuatro modos)**

| Modo | Como se usa | Para que |
|------|-------------|----------|
| Volante en pantalla | Giras un volante con el dedo | Lo mas preciso sin hardware |
| Inclinacion | Inclinas el celular como un volante | Manejo relajado |
| Giroscopio | Igual, pero con el sensor fusionado | Mas fino y con menos ruido |
| **Gyro Wheel** | Montas el celular en un volante fisico (impreso o casero) y lo giras de verdad | Hasta **2000° de tope a tope** |

**Lo demas**

- Pedales analogicos de recorrido completo, con modo crucero (se quedan donde los sueltas).
- Modo mando: dos sticks, D-pad, ABXY, hombros, gatillos y apuntado por giroscopio.
- Area de camara tipo touchpad.
- Vibracion: la que el juego le manda al mando virtual llega al celular.
- Controles de aire para juegos donde el auto se controla en el aire.
- Seis botones personalizables y disposicion editable: arrastras cada control a donde te quede comodo y le cambias el tamanio.
- Perfiles por juego, editables desde el navegador (Forza, GTA/RDR2, Roblox, sim wheel y mando generico vienen incluidos).
- Curvas ajustables en todo: direccion, pedales y joysticks (linealidad, zona muerta, recorrido util, offset de centro, suavizado).
- Joysticks con modo flotante, zona muerta circular y redondeo a 8 direcciones.
- Disposiciones guardadas con nombre, una por juego.
- Copia de seguridad de toda la configuracion en texto.
- Guia dentro de la app que dice a que llega cada control con el perfil activo.
- Aviso a pantalla completa si se cae la conexion, y pagina de diagnostico de sensores y multitactil.

## Instalacion

### Windows

Baja **`AppGiroscopio-instalador.exe`** de
[Releases](https://github.com/Oscar-X11/AppGiroscopio/releases), abrelo y dale a
siguiente. Deja un acceso directo en el escritorio y en el menu Inicio, y se
desinstala desde *Aplicaciones instaladas* como cualquier programa.

No necesitas Python ni saber que es una consola.

La primera vez que lo abras te va a ofrecer instalar **ViGEmBus**, el driver que
crea el mando virtual. Di que si: sin el, el celular conecta pero los juegos no
ven ningun mando. Te muestra la version y de donde lo baja antes de hacer nada,
y no pasa nada si dices que no (puedes instalarlo despues).

> **Sin instalar nada:** el ZIP `portable` de la misma pagina se descomprime
> donde quieras y se abre `AppGiroscopio.exe`. La unica diferencia es que no
> deja accesos directos ni la regla del firewall, asi que la primera vez Windows
> te va a preguntar si permites la conexion: dile que **si**, o el celular no
> va a poder entrar.

### Windows, desde el codigo

Si prefieres correrlo desde el repositorio, necesitas
[Python 3.10 o mas nuevo](https://www.python.org/downloads/) e instalar
[ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) a mano. Despues, doble
clic en **`start.bat`**: crea el entorno, instala lo que falta y arranca.

Para armar tu propio instalador, mira [compilar.md](docs/compilar.md).

### Linux

```bash
git clone https://github.com/Oscar-X11/AppGiroscopio.git
cd AppGiroscopio
./start.sh
```

El mando virtual se crea con `uinput`, asi que tu usuario necesita permiso
sobre `/dev/uinput`:

```bash
sudo tee /etc/udev/rules.d/99-appgiroscopio.rules <<'EOF'
KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"
EOF
sudo usermod -aG input "$USER"
sudo udevadm control --reload-rules && sudo udevadm trigger
# cierra sesion y vuelve a entrar
```

## Como se usa

1. Abre AppGiroscopio. Se abre una ventana con un **codigo QR** y la direccion
   de tu PC, y ahi mismo vas viendo que celulares hay conectados.

   (Si lo arrancaste desde el codigo con `python -m receiver`, la direccion y el
   QR salen en la terminal.)

2. **Conecta el celular a la misma WiFi que la PC** y escanea el QR, o escribe
   la direccion en el navegador.

3. El navegador va a decir *"conexion no privada"*. Toca **Avanzado → Continuar**.
   Es tu propia PC; el aviso sale porque el certificado se lo firma ella misma.
   Sin HTTPS los navegadores **no dan acceso al giroscopio**, por eso hace falta.

   La direccion lleva al final un codigo (`?t=...`): sin el, ningun equipo de
   la red puede conectar. Si la escribes a mano, incluyelo completo.

4. Toca **Empezar** y acepta el permiso de sensores de movimiento.

5. Abre tu juego. Deberia ver un mando de Xbox 360 conectado.

> **Instalar en el celular como app:** desde el menu del navegador, "Agregar a
> pantalla de inicio". Se abre a pantalla completa y sin barra de direcciones.

> **Varios jugadores:** arranca con `--multi` (o marcalo en la configuracion) y
> cada celular que se conecte pasa a ser un mando distinto: J1, J2, J3... El
> panel de la PC los lista con su numero.

> **Aviso:** [ViGEmBus](https://github.com/nefarius/ViGEmBus), el driver de
> Windows que se usa aqui, esta retirado y archivado desde 2023. Puede seguir
> funcionando, pero ya no recibe actualizaciones.

## Ajustes que de verdad importan

Casi todo funciona bien de fabrica, menos estos dos:

**Offset de centro** (por defecto 0.24). Los juegos ignoran los valores
chiquitos alrededor del centro, asi que el auto no empieza a girar hasta cierto
punto. El offset arranca la salida justo en ese umbral.

- El auto tarda en reaccionar cuando ya giraste → **sube** el offset.
- El auto pega un volantazo apenas tocas → **baja** el offset.

Para calibrarlo exacto: activa **Modo calibracion** en Ajustes → Direccion, pon
el offset en 0, y gira muy despacio. El valor que veas en pantalla justo cuando
el auto empieza a moverse dentro del juego es tu offset.

**Angulo maximo.** Cuanto hay que girar para llegar al tope.
90° para arcade y drift, 180–270° para simulacion.
En Gyro Wheel se usa *lock to lock*, que es el **doble** de lo que giras hacia
un lado: si quieres 270° por lado, pon 540.

## Latencia

Medida en la maquina de desarrollo, ida y vuelta completa (paquete recibido,
decodificado, perfil aplicado, mando virtual actualizado y eco devuelto):

```
  mediana    0.59 ms
  p95        0.83 ms
  maximo     1.02 ms
```

Ese es el piso del software. Lo que agregues encima es tu WiFi: en 5 GHz lo
normal son 3–10 ms en total, que es menos de un cuadro a 60 FPS.

Como se consigue:

- Paquete binario de **26 bytes** de tamanio fijo, sin JSON en el camino critico.
- WebSocket **sin compresion** y con `TCP_NODELAY` (nada de esperar a Nagle).
- **Si la red se congestiona se descartan paquetes en vez de encolarlos.** En un
  mando, un dato viejo no vale nada: encolar solo hace que el retraso crezca y
  no baje nunca.
- El bucle de control corre a 120 Hz **independiente del refresco de la
  pantalla**, asi que un celular de 60 Hz no limita la direccion.
- Sin colas del lado de la PC: se decodifica y se aplica en el mismo turno.

Puedes medirlo tu mismo, incluso sin el celular:

```bash
python tools/latency_test.py --url https://127.0.0.1:8443 --rate 120 --seconds 5
```

## Perfiles

Abre `https://<ip-de-tu-pc>:8443/config.html` desde la PC o el celular. Ahi
decides a que eje o boton del mando virtual va cada entrada, ves el estado en
vivo y puedes duplicar cualquier perfil para adaptarlo.

Los perfiles de fabrica estan en `receiver/profiles/` y nunca se sobrescriben:
si editas uno, tu version se guarda en `~/.appgiroscopio/profiles/` y tapa a la
original.

## Opciones del receptor

```
python -m receiver --help

  --port 8443           puerto TCP
  --name "Mi PC"        nombre que ve el celular
  --backend dummy       arranca sin driver de mando (para probar)
  --profile forza       perfil inicial
  --multi               cada celular conectado es un mando distinto (J1, J2...)
  --min-press 60        duracion minima de una pulsacion, en ms
  --no-tls              HTTP plano (el celular NO tendra sensores)
  --no-qr               no dibujar el QR
```

## Estructura

```
receiver/          lado PC (Python)
  protocol.py      formato binario del paquete
  gamepad.py       mando virtual: ViGEm (Windows), uinput (Linux), dummy
  profiles.py      perfiles por juego y su aplicacion
  server.py        WebSocket + API + archivos estaticos
  certs.py         certificado HTTPS autofirmado
  buttons.py       duracion minima de pulsacion (ver el comentario del modulo)
  app.py           version de escritorio: ventana propia y driver automatico
  driver.py        deteccion e instalacion guiada de ViGEmBus
  recursos.py      donde estan web/ y los perfiles (cambia dentro del .exe)
appgiroscopio.py   por aqui empieza el .exe
build/             receta del .exe, del instalador y el icono
web/               lado celular (PWA, sin dependencias ni build)
  panel.html       panel de la PC: QR, conectados y estado
  diag.html        diagnostico de sensores y multitactil
  config.html      editor de perfiles
  js/steering.js   los cuatro modos de direccion
  js/sensors.js    lectura y fusion de sensores
  js/curves.js     linealidad, zona muerta, offset, suavizado
  js/net.js        transporte y medicion de latencia
tools/             medidor de latencia
tests/             pruebas del receptor
docs/              guias
```

## Pruebas

```bash
python tests/test_receiver.py      # lado PC, sin dependencias extra

# interfaz del celular, en un navegador de verdad
pip install playwright && playwright install chromium
python -m receiver --backend dummy --no-qr --port 8899 &
python tests/test_ui.py --url https://127.0.0.1:8899
```

`test_ui.py` comprueba en Chromium que la disposicion no se encime en seis
tamanios de pantalla, que el volante y los sensores den los valores correctos,
que restablecer una seccion no toque las demas y que el aviso de desconexion
aparezca y se vaya. Si Playwright no esta instalado se salta sola.

Las pruebas incluyen una que compara `web/js/protocol.js` contra
`receiver/protocol.py`: si alguien cambia la lista de botones de un lado y no
del otro, falla ahi en vez de terminar apretando botones equivocados dentro del
juego.

## Documentacion

- [Guia de uso](docs/guia.md) — cada modo y cada ajuste explicado
- [Solucion de problemas](docs/problemas.md)
- [Protocolo](docs/protocolo.md) — para escribir otro cliente
- [Compilar](docs/compilar.md) — armar el `.exe` y el instalador

## Licencia

MIT.



-
