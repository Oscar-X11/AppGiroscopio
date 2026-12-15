# Guia de uso

## El panel de la PC

Es la ventana que se abre al iniciar AppGiroscopio. No hace falta tocar nada
para jugar, pero sirve para tres cosas:

**Conectar el celular.** El codigo QR lleva directo a la app.
Debajo esta la misma direccion escrita, con un boton para copiarla si prefieres
mandartela por mensaje.

**Ver quien esta conectado.** Cada celular aparece con un mando dibujado que
se ilumina con lo que el juego esta recibiendo, y barras de volante, gas y
freno. Tambien muestra paquetes por segundo y perdidos: unos pocos son
normales, muchos significan WiFi con problemas. Con un celular conectado, el QR
pasa debajo.

**Perfil automatico (Windows).** Al abrir un juego conocido se carga su perfil y
el celular cambia de disposicion: Truck Simulator, F1, Forza, GTA V y Roblox.
Para otro juego, abrelo, vuelve al panel, elige el perfil y toca *Usar este
perfil para este juego*. Si cambias el perfil a mano, se respeta hasta que abras
otro juego.

**Saber si falta el driver.** Si arriba sale un aviso amarillo, los juegos no
van a ver ningun mando por mas bien que conecte el celular.

Los botones de abajo abren el editor de perfiles y la pagina de diagnostico.
*Salir* cierra el programa entero.

Cerrar la ventana con la **X** hace lo mismo: la ventana del panel es la ventana
de la aplicacion, y al cerrarla se cierra el receptor. Si lo que quieres es
seguir jugando sin el panel delante, **minimizala** en vez de cerrarla.

## Modos de direccion

### Volante en pantalla

Un volante que giras con el dedo. Es el mas preciso si no tienes hardware, y el
unico que funciona sin permiso de sensores.

- **Angulo maximo** (45–540°): cuanto hay que girar para llegar al tope.
  90° para arcade y drift, 180–270° para simulacion.
- **Suavizado** (ligero / medio / pesado): filtra el ruido de la pantalla tactil
  y le da sensacion de peso al volante. Pesado se siente como un auto grande.
- **Sensibilidad dinamica**: cambia cuanto sigue el volante al dedo segun la
  velocidad del arrastre.
  - *Arrastre lento* (0.45): con movimientos suaves el volante gira **menos**
    que el dedo, para corregir con precision.
  - *Arrastre rapido* (1.5): con un manotazo gira **mas** que el dedo, para
    llegar al tope de golpe.
- **Vuelta al centro** (0–8): que tan rapido regresa al centro al soltar.
  0 lo deja donde lo dejaste.

### Inclinacion (acelerometro)

Sostienes el celular horizontal y lo inclinas como si fuera un volante. Usa el
vector de gravedad, asi que no se desvia con el tiempo.

- **Inclinacion maxima** (10–90°): cuanto hay que inclinar para el tope.
  30–45° es comodo.
- **Zona muerta**: grados que se ignoran alrededor del centro, para que el auto
  no se mueva solo si tu mano tiembla.
- **Suavizado de inclinacion**: 0 ms se siente arcade e inmediato; valores altos
  se sienten pesados.

Un detalle esperable: si sacudes el celular rapido, el acelerometro capta esa
sacudida ademas de la gravedad y la direccion puede irse un instante para el
lado contrario antes de estabilizarse. Es fisica del sensor, no un error. Si te
molesta, usa el modo Giroscopio.

### Giroscopio

Igual que el anterior, pero combinando el giroscopio con el acelerometro. El
giroscopio responde rapido y limpio pero se va desviando; el acelerometro no se
desvia pero es ruidoso. Juntos dan lo mejor de cada uno: respuesta inmediata sin
deriva.

El signo del giroscopio cambia de un modelo de celular a otro. En vez de
adivinarlo, la app lo **deduce sola** comparando lo que dicen los dos sensores
durante el primer segundo de movimiento. No tienes que configurar nada.

### Gyro Wheel

Para cuando montas el celular en un volante fisico: uno impreso en 3D, uno
casero, o cualquier cosa redonda que puedas girar con el celular sujeto al
centro.

- **Lock to lock** (180–2000°): giro total de tope a tope. **Es el doble de lo
  que giras hacia un lado**: si quieres 270° por lado, pon 540.
- **Eje de rotacion** (Z / X / Y): Z sirve para casi todos los montajes (el
  celular plano contra el volante). Si la direccion no responde bien o responde
  al eje equivocado, prueba X o Y.
- Usa el boton **◎ Calibrar** con el volante centrado antes de jugar.

Cuando tienes las dos manos en el volante no puedes usar los pedales. Para eso
esta el **modo crucero** en Pedales: el pedal se queda donde lo sueltas en vez
de volver a cero.

## Ajustes comunes a todos los modos

**Linealidad** (0–100). Como se reparte la sensibilidad a lo largo del recorrido.

- `0` — poco sensible cerca del centro, cada vez mas rapido hacia el tope. Bueno
  para ir derecho a alta velocidad.
- `50` — uno a uno, sin curva.
- `100` — muy sensible cerca del centro, casi plano en el tope. Bueno para
  maniobrar despacio.

**Offset de centro** (0–0.6). Compensa el punto muerto interno del juego. Ver la
seccion de calibracion mas abajo.

**Salida maxima** (0.3–1). Limita el valor maximo que recibe el juego. Dejalo en
1 salvo que tu juego ya sature antes.

**Modo calibracion**. Muestra en pantalla el valor exacto que esta recibiendo el
juego, de -1 a +1, mas el angulo actual y el estado del sensor.

## Conexion por cable USB

Si tu WiFi es inestable:

1. Conecta el celular a la PC con su cable y activa **Anclaje USB** (compartir
   internet por USB).
2. Cierra AppGiroscopio y vuelve a abrirlo, para que vea la red nueva.
3. En el panel, elige la red nueva en la lista **Red** y escanea ese QR.

El anclaje puede hacer que la PC use los datos del celular. Si no quieres,
apaga los datos moviles. En iPhone la PC necesita tener iTunes instalado.

El indicador del celular muestra el retraso y si la conexion es *Buena*,
*Regular* o *Mala*. Con WiFi, la banda de 5 GHz suele ir mejor.

## Calibrar el offset de centro

**Con el asistente:** abre el juego con el vehiculo detenido y ve a Ajustes →
Direccion → **Asistente de calibracion**. La direccion gira sola muy despacio y
tu tocas *¡Se movio!* en cuanto el juego reaccione. En modo camion o F1 el valor
se guarda para ese juego.

**A mano:**

Este es el ajuste que arregla la queja mas comun: *"el auto tarda en girar"*.

1. Modo volante en pantalla, angulo maximo 540° (mientras mas grande, mas fina
   la lectura).
2. Activa **Modo calibracion** y pon el **offset de centro en 0**.
3. Entra al juego con el auto detenido.
4. Gira **muy despacio** mirando el numero en la pantalla del celular.
5. El valor exacto en el que el auto empieza a girar dentro del juego es tu
   offset. Ponlo ahi.

La mayoria de los juegos caen alrededor de **0.24**, que es el valor de fabrica.

Si el auto **pega un volantazo** apenas tocas el volante, es lo contrario: el
offset esta muy alto, bajalo.

## Pedales

- **Analogico**: el recorrido depende de que tan arriba pongas el dedo en la
  barra. Deslizas para dosificar.
- **Boton**: todo o nada, como una tecla.
- **Modo crucero**: el valor se queda donde lo sueltas. Pensado para Gyro Wheel.
- **Linealidad** separada para acelerador y freno: te deja tener un freno
  progresivo y un acelerador directo, o al reves.

## Hombros y gatillos

**LB, RB, LT y RT** estan disponibles en los dos modos, y **cada uno se mueve
por separado**: puedes poner LT y RT arriba, donde caen los dedos indices al
sujetar el celular, y dejar LB y RB en otro lado.

LB y RB son botones normales. **LT y RT llevan su pedal al 100%**: son un atajo
digital al freno y al acelerador, no un control aparte. Puedes usar el boton o
la barra indistintamente; gana el que este mas pisado, asi que no se estorban.

Lo mismo vale para los pedales: **el freno y el acelerador son dos controles
independientes**, no un bloque. Ponlos uno en cada borde si te resulta mas
comodo.

## Joysticks (Ajustes → Joysticks)

**Modo.** *Flotante* (por defecto) pone el centro del stick donde caiga tu dedo
dentro de su zona: no hay que mirar la pantalla para acertarle al centro y el
recorrido util siempre empieza donde tienes el pulgar. *Fijo* deja el centro en
el dibujo, como un mando de verdad.

**Zona muerta** (0–40%). Movimientos mas chicos que esto no cuentan. Subela si
el personaje camina solo. Es **circular**, no por eje: en diagonal hay que mover
lo mismo que en recto, asi que las diagonales no se sienten pegajosas.

**Recorrido hasta el tope** (40–100%). Cuanto hay que mover el dedo para llegar
al maximo. Bajarlo lo hace mas sensible sin tocar nada mas: con 60% ya vas a
tope moviendo el dedo poco mas de la mitad del radio.

**Curva** (0–100). 50 es uno a uno. Menos de 50 da mas finura cerca del centro
(bueno para caminar despacio o apuntar); mas de 50 reacciona antes.

**Solo 8 direcciones.** Redondea a recto y diagonal. Util en juegos de
plataformas o de menus.

**Vibrar al llegar al tope.** Un toque corto cuando el stick llega al maximo,
para saber que estas a fondo sin mirar.

### Por donde empezar

| Si notas... | Cambia |
|-------------|--------|
| El personaje se mueve solo | Sube la zona muerta |
| Va lento de reaccion | Baja el recorrido hasta el tope |
| Cuesta caminar despacio | Baja la curva hacia 30 |
| Cuesta llegar al tope | Baja el recorrido hasta el tope a 0.7 |

## Camara

**Sensibilidad** y **Aceleracion**. La aceleracion hace que un arrastre rapido
gire mas que varios lentos que sumen el mismo recorrido: puedes darte la vuelta
de un gesto sin perder punteria fina cuando mueves despacio. Con 0 se desactiva
y la camara responde siempre igual.

## Menos cosas en pantalla (Ajustes → Controles)

Cada control se puede apagar. Menos cosas en pantalla es mas sitio para las que
si usas, y menos toques accidentales. Los apagados siguen viendose en fantasma
mientras editas la disposicion, para poder recolocarlos antes de volver a
encenderlos.

En **Pantalla y red** ademas hay:

- **Tamanio de los controles**: los escala todos a la vez sin perder la
  disposicion que armaste.
- **Opacidad**: para que estorben menos a la vista.
- **Bloquear disposicion**: desactiva el boton de editar, para no mover un
  control sin querer a media partida.

## Centrar y botones extra

El boton **Centrar** fija la posicion actual del celular como centro; se puede
mover como cualquier otro. En Ajustes → Pantalla y red puedes activar ademas
**Centrar con dos dedos** (mantenlos en una zona vacia).

Para que las pantallas queden limpias, en volante vienen ocultos LB, RB, LT, RT,
el D-pad y los botones C1-C6, y en mando los pedales y C1-C6. **Mostrar botones
extra** los trae de vuelta.

Si ya habias movido controles, la disposicion guardada se respeta: toca ✥ y
**Disposicion original** para ver la nueva.

## Modo mando

El boton 🎮 de la barra de abajo (toca ☰ para desplegarla) cambia entre disposicion de volante y
disposicion de mando. Cada una guarda sus propias posiciones de controles.

En modo mando tienes dos sticks, D-pad, ABXY, hombros y gatillos. El area de
camara funciona como un touchpad: la camara gira segun cuanto arrastras.

**Apuntado por giro** suma el giroscopio al movimiento del dedo, como en los
juegos de Switch: arrastras para el movimiento grande y afinas la punteria
moviendo el celular. Se activa en Ajustes → Camara, donde tambien eliges si
actua siempre, manteniendo el boton **Apuntar** o alternandolo, la fuerza
horizontal y vertical y una zona muerta contra temblores.

## Editar la disposicion

Boton **✥** en la barra de abajo (toca ☰ para desplegarla).

1. Arrastra cualquier control a donde te quede comodo.
2. Toca uno para seleccionarlo y usa la barra de abajo para cambiar su tamanio.
3. **Listo** para salir. Se guarda solo.

Todo se mueve pieza por pieza: cada boton de hombro, cada gatillo, cada pedal y
cada uno de los botones A, B, X e Y son controles independientes. Los unicos que
siguen yendo juntos son el D-pad y la rejilla de botones personalizados, porque
ahi la posicion relativa es parte del control.

Mientras editas, la barra de control y el indicador de retraso
desaparecen para dejar la pantalla libre. La barra de edicion se pone arriba; si
justo tapa un control que quieres mover, el boton **⇅** la manda abajo.

Las posiciones se guardan en porcentaje de la pantalla, asi que siguen sirviendo
si cambias de celular o rotas la pantalla. **Disposicion original** deshace todo.

## Vibracion

Dos fuentes:

- **Al pulsar botones**: un toque corto de confirmacion.
- **Vibracion del juego**: cuando el juego le manda vibracion al mando virtual
  (choques, derrapes, disparos), el receptor la reenvia al celular.

`navigator.vibrate` no permite variar la intensidad, solo la duracion, asi que
un motor fuerte se simula con pulsos mas largos y seguidos. Se acerca bastante.

En iPhone la vibracion desde el navegador todavia no esta permitida por Apple.

## ¿Que hace cada cosa?

Primera pestania de Ajustes. Lista los botones de la barra y **cada control en
pantalla con lo que manda al juego segun el perfil activo**: no "FRENO MANO",
sino "FRENO MANO → boton A". Si algo sale como *sin asignar en este perfil*, ese
control no hace nada ahora mismo; puedes darle destino en `config.html` desde la
PC, o cambiar de perfil.

## Restablecer

Cada seccion de Ajustes tiene su propio boton al final: **Restablecer
direccion**, **Restablecer joysticks**, etc. Devuelve solo esa parte a como
venia, sin tirar todo lo demas que ya tenias afinado. El **Restablecer todo** del
pie sigue estando, para empezar de cero.

## Disposiciones guardadas (Ajustes → Controles)

Guarda la colocacion actual con un nombre y recuperala de un toque. Guarda **los
dos modos a la vez** (volante y mando), porque cambiar de juego normalmente
implica cambiar los dos.

Util para tener, por ejemplo, una "Carreras" con el volante grande y los pedales
en los bordes, y otra "A pie" con los sticks a mano.

## Copia de seguridad (Ajustes → Pantalla y red)

**Exportar** deja toda la configuracion (ajustes, disposicion y disposiciones
guardadas) como texto y lo copia al portapapeles. Guardalo donde quieras.
**Importar** la restaura pegando ese texto: sirve para volver atras, para pasarla
a otro celular o para compartir tu configuracion con alguien.

## Si se cae la conexion

Aparece un aviso a pantalla completa, no un puntito en una esquina: a media
partida hay que enterarse al instante. El aviso **deja pasar los toques**, asi
que si la conexion vuelve en mitad de una curva el volante sigue respondiendo por
debajo. Se va solo al reconectar.

## Varios celulares a la vez

Arranca el receptor con `--multi` (o `start.bat --multi`). Cada celular que se
conecta recibe **su propio mando virtual**, asi que el juego los ve como
jugador 1, jugador 2, etc. y se puede jugar a pantalla dividida sin configurar
nada mas.

Cada celular ve su numero arriba a la izquierda, junto al indicador de retraso:
**J1**, **J2**… Si alguien se desconecta y vuelve, recupera su mismo numero.

Todos comparten el perfil de juego activo, que es lo normal: en pantalla
dividida los dos jugadores usan los mismos controles.

Ten en cuenta que cada celular consume su propio ancho de banda de WiFi. Con dos
o tres no se nota; si empiezas a ver el retraso subir, baja la frecuencia de
envio en Ajustes → Pantalla y red.

## Perfiles de juego

Un perfil dice a que eje o boton del mando virtual va cada entrada del celular.

Vienen incluidos:

| Perfil | Para |
|--------|------|
| Forza Horizon 4 / 5 | Volante en LX, gatillos para gas y freno |
| GTA V / RDR2 | Igual, mas el stick izquierdo para ir a pie |
| Roblox / arcade | Camara con sensibilidad reducida |
| Sim Wheel | Volante y pedales separados, con paletas de cambio |
| Mando generico | Todo mapeado como un Xbox 360 normal |

Para editarlos abre `https://<ip-de-tu-pc>:8443/config.html`. Los de fabrica no
se pueden borrar; si editas uno, tu version se guarda aparte y tapa al original.
Para volver al de fabrica, borra tu version.
