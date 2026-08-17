# Guia de uso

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

## Calibrar el offset de centro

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

## Modo mando

El boton 🎮 de la barra de abajo cambia entre disposicion de volante y
disposicion de mando. Cada una guarda sus propias posiciones de controles.

En modo mando tienes dos sticks, D-pad, ABXY, hombros y gatillos. El area de
camara funciona como un touchpad: la camara gira segun cuanto arrastras.

**Apuntado por giro** suma el giroscopio al movimiento del dedo, como en los
juegos de Switch: arrastras para el movimiento grande y afinas la punteria
moviendo el celular. Se activa en Ajustes → Camara.

## Editar la disposicion

Boton **✥** en la barra de abajo.

1. Arrastra cualquier control a donde te quede comodo.
2. Toca uno para seleccionarlo y usa la barra de abajo para cambiar su tamanio.
3. **Listo** para salir. Se guarda solo.

Todo se mueve pieza por pieza: cada boton de hombro, cada gatillo, cada pedal y
cada uno de los botones A, B, X e Y son controles independientes. Los unicos que
siguen yendo juntos son el D-pad y la rejilla de botones personalizados, porque
ahi la posicion relativa es parte del control.

Mientras editas, la barra de control de abajo y el indicador de retraso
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
