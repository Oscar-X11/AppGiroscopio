# Solucion de problemas

## El celular no abre la pagina

**Revisa que los dos esten en la misma red.** El celular en la WiFi y la PC por
cable al mismo router cuenta como la misma red. El celular en datos moviles, no.

**Aislamiento de clientes.** Muchos routers (sobre todo en la red de invitados)
bloquean que dos dispositivos se vean entre si. Busca en la configuracion del
router una opcion tipo *AP isolation*, *Client isolation* o *Aislamiento de
clientes* y desactivala. Si estas en la red de invitados, cambiate a la normal.

**Firewall de Windows.** La primera vez que arranca el receptor, Windows suele
preguntar si permites la conexion. Si le diste "Cancelar", agrega la regla a
mano:

```powershell
New-NetFirewallRule -DisplayName "AppGiroscopio" -Direction Inbound `
  -Protocol TCP -LocalPort 8443 -Action Allow -Profile Private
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

## El giroscopio no responde

1. **¿Estas en `https://`?** Si la barra dice `http://`, no hay sensores. La app
   te lo avisa en la pantalla de inicio.
2. **¿Aceptaste el permiso?** En iPhone se pide al tocar Empezar y solo se puede
   pedir una vez por carga de pagina. Recarga y vuelve a intentar.
3. **Modo de direccion.** El modo "Volante en pantalla" no usa sensores. Cambia a
   Inclinacion, Giroscopio o Gyro Wheel.
4. **Revisa el sensor.** Activa Modo calibracion: si la linea "Sensor" dice
   "sin datos", el navegador no esta entregando nada.
5. Algunos celulares de gama baja no traen giroscopio. El modo Inclinacion
   funciona igual porque usa el acelerometro, que si tienen todos.

## Los juegos no ven ningun mando

Fijate en la linea **"Mando virtual"** al arrancar el receptor:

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

## Varios celulares a la vez

Arranca con `--multi`. Cada celular que se conecta recibe su propio mando
virtual, asi que pueden jugar a pantalla dividida sin configurar nada.
