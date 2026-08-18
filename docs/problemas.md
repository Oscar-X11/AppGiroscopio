# Solucion de problemas

## El celular no abre la pagina

**Revisa que los dos esten en la misma red.** El celular en la WiFi y la PC por
cable al mismo router cuenta como la misma red. El celular en datos moviles, no.

**Aislamiento de clientes.** Muchos routers (sobre todo en la red de invitados)
bloquean que dos dispositivos se vean entre si. Busca en la configuracion del
router una opcion tipo *AP isolation*, *Client isolation* o *Aislamiento de
clientes* y desactivala. Si estas en la red de invitados, cambiate a la normal.

**Firewall de Windows.** Es la causa mas comun, y la mas silenciosa: el celular
se queda cargando para siempre sin decir nada.

Si instalaste con el instalador, la regla ya esta puesta y esto no te aplica.
Si usaste el ZIP portable o lo corres desde el codigo, Windows pregunta la
primera vez si permites la conexion; si le diste "Cancelar", ponla a mano en
PowerShell **como administrador**:

```powershell
New-NetFirewallRule -DisplayName "AppGiroscopio" -Direction Inbound `
  -Protocol TCP -LocalPort 8443 -Action Allow -Profile Private
```

Para comprobar si la regla existe:

```powershell
Get-NetFirewallRule -DisplayName "AppGiroscopio"
```

**IP equivocada.** Si la PC tiene varias interfaces (WiFi + cable + VPN +
VirtualBox), el receptor puede mostrar la que no es. Fijate en la linea "Otras
interfaces" que imprime al arrancar y prueba con las demas.

**VPN activa.** Apagala mientras juegas: cambia el ruteo y el celular deja de
alcanzar la PC.

## Dice "conexion no privada"

Es normal y es seguro. **Avanzado → Continuar de todos modos.**

El certificado se lo firma la propia PC, y no existe ninguna autoridad que
pueda firmar certificados para una IP privada como `192.168.1.x`. El navegador
no puede distinguir eso de un certificado sospechoso, asi que avisa.

Sin HTTPS, los navegadores **no dan acceso al giroscopio**. Por eso no se usa
HTTP normal. (Si solo vas a usar el volante en pantalla, puedes arrancar con
`--no-tls` y evitar el aviso.)

Cuando cambies de red y la PC cambie de IP, el certificado se regenera solo y
vas a tener que aceptar el aviso una vez mas.

## Algun boton no hace nada en el juego

Abre **Ajustes → ¿Que hace cada cosa?** en el celular. Ahi sale cada control con
lo que manda al juego usando el perfil activo. Si dice *sin asignar en este
perfil*, el control esta bien pero el perfil no le dio destino: asignalo en
`https://<ip-de-tu-pc>:8443/config.html` o cambia de perfil.

## Cuantos dedos aguanta la pantalla

En `diag.html` hay una prueba de multitactil. Apoya todos los dedos que puedas a
la vez: hacen falta al menos **3** para manejar (volante y los dos pedales). Si
tu pantalla solo reconoce 2, el sintoma es que "a veces se ignora un boton" sin
razon aparente, y no tiene arreglo por software.

## El giroscopio no responde

**Abre primero la pagina de diagnostico**, que te dice exactamente cual de todos
estos casos es el tuyo en vez de que los pruebes a ciegas:

```
https://<ip-de-tu-pc>:8443/diag.html
```

Mueve el celular mirandola. Arriba sale el veredicto y abajo los valores en
crudo del acelerometro y del giroscopio. El boton "Copiar todo" te arma un
reporte que puedes pegar si necesitas ayuda.

Segun lo que diga:

**"Estas en HTTP, no en HTTPS"** — ningun navegador entrega sensores por HTTP.
Abre la direccion `https://` que muestra el receptor y acepta el certificado.

**"Falta dar permiso"** — toca el boton. En iPhone hay que hacerlo cada vez que
se recarga la pagina.

**"El navegador no esta entregando NADA"** — algo los esta bloqueando, por orden
de probabilidad:

- **Brave**: toca el leon en la barra de direcciones y baja los *Escudos* para
  este sitio. Brave bloquea los sensores de movimiento por defecto como
  proteccion anti-huella. Esta es la causa mas comun con diferencia.
- **Chrome en Android**: toca el candado junto a la direccion → *Permisos* o
  *Configuracion del sitio* → activa **Sensores de movimiento**.
- **Ahorro de bateria** encendido: apagalo, apaga la radio y los sensores entre
  lecturas.
- **Firefox en Android**: `about:config` → `device.sensors.enabled` en `true`.

**"Llegan eventos pero vienen vacios"** — el navegador manda el evento con todos
los valores en null. Suele ser una proteccion anti-huella falseando el sensor, o
un celular sin acelerometro accesible.

**"Funciona a medias"** — no hay `devicemotion` pero si `deviceorientation`. Los
modos Inclinacion y Gyro Wheel funcionan con el respaldo; el modo Giroscopio
pierde la fusion fina. En la lectura de calibracion vas a ver "(respaldo)".

**"Los sensores funcionan" pero el volante sigue sin moverse** — entonces no es
el sensor. Revisa que el modo de direccion no sea "Volante en pantalla" (ese no
usa sensores) y que la salida maxima no este en un valor muy bajo.

### Dentro de la app

La barra de control esta **abajo**; arriba solo queda el indicador de retraso.

La lectura de **Modo calibracion** (Ajustes → Direccion) tambien lo resume en la
linea "Sensor":

| Dice | Significa |
|------|-----------|
| `120 Hz` | todo bien |
| `60 Hz (respaldo)` | va por `deviceorientation`, funciona |
| `no se usa` | estas en modo volante en pantalla |
| `vacio · ver /diag.html` | llegan eventos sin datos: sensor bloqueado |
| `sin datos · ver /diag.html` | no llega ningun evento |

Ademas, si a los 3 segundos de arrancar no hay senal, la app te lo avisa sola
con un mensaje en pantalla.

Nota: los celulares de gama muy baja pueden no traer giroscopio. El modo
**Inclinacion** funciona igual porque usa el acelerometro, que si lo traen
todos.

## Falla la instalacion en Windows con "Permission denied"

El mensaje se parece a este:

```
ERROR: Could not install packages due to an OSError: [Errno 13]
Permission denied: 'c:\\users\\...\\appdata\\local\\pip\\cache\\wheels\\...'
```

**No es problema de Python.** Es la cache de pip, que quedo con permisos rotos o
bloqueada por otro proceso. Pasa aunque Python, la red y los permisos de la
carpeta del proyecto esten perfectos.

`start.bat` ya instala con `--no-cache-dir`, que salta la cache por completo, asi
que con la version actual no deberia volver a ocurrir. Si te pasa igual:

```
rmdir /s /q "%LOCALAPPDATA%\pip\cache"
```

Y vuelve a ejecutar `start.bat`.

Para arreglarlo a mano sin usar el script:

```
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
.venv\Scripts\python.exe -m receiver
```

### Si la instalacion se corto a la mitad

`start.bat` escribe un archivo marcador (`.venv\.instalado`) solo cuando la
instalacion termina bien. Si fallo, el marcador no existe y el script vuelve a
intentar la instalacion en el siguiente arranque en vez de seguir adelante con
un entorno incompleto.

Si quieres empezar de cero, borra la carpeta `.venv` y ejecuta `start.bat` otra
vez.

## Los juegos no ven ningun mando

En el panel de la PC, mira el recuadro **"Mando virtual"**. Si dice *sin driver*
y arriba sale un aviso amarillo, ese es el problema: falta ViGEmBus. Cierra
AppGiroscopio y vuelve a abrirlo, y cuando ofrezca instalar el driver di que si.

Desde la terminal es la linea **"Mando virtual"** al arrancar el receptor:

- Dice `dummy` → no hay driver. En Windows instala
  [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) y reinicia.
  En Linux, revisa los permisos de `/dev/uinput` (ver el README).
- Dice `vigem-x360` o `uinput-x360` → el mando existe.

Para comprobarlo aparte del juego:

- **Windows**: `Win+R` → `joy.cpl`. Deberia aparecer "Xbox 360 Controller for
  Windows". Abre Propiedades y mueve el volante en el celular: los ejes se
  mueven ahi.
- **Linux**: `evtest` o `jstest /dev/input/js0`.

Si el mando aparece en `joy.cpl` pero el juego lo ignora, es del juego: algunos
solo leen el primer mando conectado. Desconecta los otros mandos.

## Hay que mantener los botones presionados para que el juego los note

Un toque rapido no hace nada, pero si dejas el dedo apoyado si funciona.

**Ya viene arreglado**, pero conviene entender por que pasaba: un toque en una
pantalla tactil puede durar menos de 16 ms, y el juego lee el mando **una vez
por cuadro** (16.7 ms a 60 fps). Si el dedo baja y sube entre dos lecturas, el
juego no ve nada. La pulsacion ocurrio de verdad, viajo por la red y llego al
driver, pero el juego nunca miro en ese instante.

El receptor estira cada pulsacion hasta un minimo de **60 ms**, que cubre cuatro
cuadros a 60 fps. El limite queda en unas 16 pulsaciones por segundo, mas rapido
de lo que nadie toca, asi que no estorba.

Si algun juego lo necesita distinto:

```
python -m receiver --min-press 100    # mas margen, para juegos que leen lento
python -m receiver --min-press 0      # desactivado
```

El valor activo se muestra al arrancar, en la linea "Pulsacion min".

## El juego marca acelerador y freno clavados en 50%

El indicador de pedales del juego muestra los dos a la mitad sin que toques
nada, como si mantuvieras pisados los dos a la vez.

**No es que el receptor los este mandando pisados.** Puedes comprobarlo: abre
`https://<ip-de-tu-pc>:8443/config.html` y mira "Estado en vivo". Si dice
`0.00 / 0.00` con nadie tocando el celular, el receptor esta mandando cero y el
problema esta en como el juego lee el mando.

Lo que pasa es que el juego esta leyendo los pedales desde un **eje de stick**,
y un stick descansa en el **centro** de su recorrido. En una escala de 0 a 100%,
el centro es 50%. El juego no ve un pedal suelto: ve un eje a la mitad.

El caso mas comun es que el juego lea el mando por **DirectInput** en vez de
XInput. En DirectInput los dos gatillos de un mando de Xbox se fusionan en un
solo eje Z que descansa en el centro, y ahi los dos pedales marcan 50% fijo.

Hay dos arreglos, prueba en este orden:

**1. Que el juego use XInput.** En las opciones de control busca algo como
"Tipo de mando", "Controller type" o "Input method" y elige *Xbox / XInput* en
vez de *DirectInput* o *Volante*. Con eso los gatillos vuelven a ser dos ejes
independientes que descansan en cero, y el problema desaparece solo.

**2. Modo Pedal en el receptor.** Si el juego no te deja elegir, abre
`config.html`, y en la tabla de ejes analogicos pon `throttle` y `brake` en
modo **Pedal**, cada uno hacia un eje de stick distinto (por ejemplo `RY` y
`LY`). Ese modo estira el recorrido 0..1 sobre el rango completo del eje, de
forma que el pedal suelto descansa en un **extremo** y a fondo llega al otro,
igual que un pedal de verdad. Guarda, y despues vuelve a asignar los pedales
dentro del juego.

Despues de cambiarlo, reasigna los controles en el juego: muchos guardan la
asignacion vieja y hay que rehacerla para que tome los ejes nuevos.

## El auto tarda en girar

**No es latencia de red.** Es el offset de centro. Ver
[la guia](guia.md#calibrar-el-offset-de-centro).

Los juegos ignoran los valores chicos alrededor del centro, asi que hasta que
el eje no pasa cierto umbral no pasa nada. Subir el offset hace que la salida
arranque justo en ese umbral.

Al reves — si el auto pega un volantazo apenas tocas — el offset esta muy alto.

## Se siente con retraso

Mira el numero de ms en la barra superior. Es el tiempo real de ida y vuelta.

**Menos de 15 ms**: el retraso que sientes no es de la red. Revisa el offset de
centro, el suavizado (prueba "ligero") y si el juego tiene su propio filtro de
direccion o V-Sync con varios cuadros de buffer.

**Mas de 25 ms o el numero salta mucho**:

- Usa **WiFi de 5 GHz**. La de 2.4 GHz comparte espectro con microondas,
  bluetooth y los vecinos.
- **Conecta la PC por cable.** Si los dos estan por WiFi, cada paquete cruza el
  aire dos veces.
- **Apaga el ahorro de bateria** del celular: apaga la radio entre paquetes y
  eso se ve como saltos de latencia.
- Acercate al router.
- Baja la frecuencia de envio a 60 Hz en Ajustes → Pantalla y red. Menos
  paquetes aguantan mejor una red mala.
- Mira "descartados" en Ajustes → Conexion. Si sube, la red esta saturada.

Para separar el retraso de la PC del de la red, corre esto **en la PC**:

```bash
python tools/latency_test.py --url https://127.0.0.1:8443
```

Eso mide solo el software. Lo que el celular vea de mas es la WiFi.

## La direccion va al reves

En los modos por sensor, activa **Invertir direccion** en Ajustes → Direccion.

En Gyro Wheel, si girar no hace nada o mueve el eje equivocado, prueba cambiar
el **eje de rotacion** entre Z, X e Y segun como este montado el celular.

## El volante no vuelve al centro

Sube **Vuelta al centro** (esta en 0 = no vuelve). El valor recomendado es 4.

## Se queda un boton apretado

No deberia pasar: la app suelta todo cuando pierde el foco o se va a segundo
plano, y el receptor suelta todo si deja de recibir datos por medio segundo.

Si pasa igual, recarga la pagina. Si se repite, abre un issue contando que
estabas haciendo.

## Se apaga la pantalla a media carrera

Deberia estar activo **Mantener pantalla encendida** (Ajustes → Pantalla y red).
Algunos navegadores no permiten el bloqueo de pantalla con bateria baja; en ese
caso sube el tiempo de apagado en los ajustes del celular.

## No puedo instalarla como app

El instalador de PWA de algunos navegadores se niega con certificados
autofirmados, porque no puede registrar el service worker. La app funciona
igual desde el navegador; solo pierdes el icono en la pantalla de inicio.

En Android suele funcionar despues de aceptar el certificado una vez y recargar.

## Windows dice que el programa no es seguro / el antivirus lo borra

Le pasa a cualquier programa nuevo que no este firmado con un certificado de
pago. SmartScreen muestra "Windows protegio su PC": toca **Mas informacion →
Ejecutar de todas formas**.

Si el antivirus directamente borra `AppGiroscopio.exe`, es un falso positivo por
como esta armado el archivo (PyInstaller mete el interprete de Python dentro del
ejecutable, y ese patron lo comparten algunos programas maliciosos). Agrega una
excepcion para la carpeta donde lo instalaste, o compilalo tu mismo siguiendo
[compilar.md](compilar.md).

## "No se pudo escuchar en el puerto 8443"

Ya no deberia salir: si el puerto lo tiene otra copia de AppGiroscopio, la
segunda no arranca un servidor, solo reabre la ventana de la que ya estaba. Y si
lo tiene otro programa, se prueban los cuatro puertos siguientes.

Si aun asi sale, es que hay cinco puertos seguidos ocupados. Cambia el puerto en
`~/.appgiroscopio/config.json` o arranca con `--port 9000`.

Cuando la aplicacion se cambia de puerto sola, la direccion y el QR del panel ya
salen con el puerto bueno: escanea otra vez desde el celular.

## Al reinstalar dice que no puede cerrar la aplicacion

> *El programa de instalacion no pudo cerrar de forma automatica todas las
> aplicaciones.*

Es que AppGiroscopio sigue abierto. Cierra su ventana y pulsa **Reintentar**.

Si no ves ninguna ventana, la aplicacion quedo corriendo en segundo plano.
Abre el Administrador de tareas (**Ctrl+Shift+Esc**), busca **AppGiroscopio** en
la lista y pulsa **Finalizar tarea**. O desde PowerShell:

```powershell
Stop-Process -Name AppGiroscopio -Force
```

No elijas *"Ignorar el error y continuar"*: los archivos siguen bloqueados y la
instalacion quedaria a medias.

Si despues sale *"La Carpeta Ya Existe"*, responde **Si**. Es normal cuando una
desinstalacion anterior no pudo borrar la carpeta por lo mismo.

## Desinstalar

*Configuracion → Aplicaciones → Aplicaciones instaladas → AppGiroscopio →
Desinstalar.* Al terminar pregunta si quieres borrar tambien tus ajustes,
perfiles y el certificado (la carpeta `%USERPROFILE%\.appgiroscopio`). Si
piensas reinstalar, responde que no y se conserva todo.

El driver ViGEmBus se desinstala aparte, desde la misma lista de aplicaciones.
Ojo: otros programas de mandos virtuales tambien lo usan.


## Varios celulares a la vez

Arranca con `--multi`. Cada celular que se conecta recibe su propio mando
virtual, asi que pueden jugar a pantalla dividida sin configurar nada.
