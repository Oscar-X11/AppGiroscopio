// Forma de las pulsaciones: convierte lo que hace el dedo en pulsos que el
// juego pueda ver.
//
// Hay dos problemas distintos, y los dos se sienten como "los botones no
// responden".
//
// 1. El toque rapido que se pierde entero
//
//    El estado se muestrea 120 veces por segundo y se manda tal cual. Si el
//    dedo baja y sube entre dos muestreos —menos de 8 ms— el bit se pone y se
//    quita sin que ningun paquete lo lleve. El toque no es que llegue tarde:
//    **no sale del celular**. Estirarlo en la PC no sirve de nada, porque alli
//    nunca se entera de que existio.
//
// 2. Los toques rapidos seguidos que se funden
//
//    Aunque lleguen, un juego detecta un boton por el flanco: el momento en que
//    pasa de suelto a pulsado. Si dos toques se juntan y el boton no llega a
//    soltarse entre medias, el juego ve una pulsacion larga en vez de dos.
//
// La solucion es la misma para los dos: cada toque se convierte en un pulso
// limpio de `pulseMs` encendido y por lo menos `gapMs` apagado. Lo que llegue
// mientras hay un pulso en marcha se guarda en cola y sale detras, en fila.
// Mantener el dedo sigue funcionando igual: el pulso no se corta mientras el
// dedo este apoyado.
//
// Por que estos valores por defecto: a 60 fps el juego mira el mando cada
// 16.7 ms, y a 30 fps cada 33. Con 60 ms encendido se cubren tres cuadros a
// 60 fps o dos a 30; con 50 ms apagado, el juego ve seguro que se solto. El
// techo queda en unas 9 pulsaciones por segundo, mas de lo que se puede
// martillear un boton con el pulgar. Quien quiera mas puede bajarlos en
// Ajustes.

/** Cuantos toques se guardan mientras hay un pulso en marcha. */
const MAX_COLA = 4;

const LIBRE = 0;
const ENCENDIDO = 1;
const HUECO = 2;

class Boton {
  constructor() {
    this.estado = LIBRE;
    this.desde = 0;
    this.dedo = false;
    this.cola = 0;
  }
}

export class PulseShaper {
  /**
   * @param {() => {pulseMs: number, gapMs: number}} ajustes  se leen en cada
   *        pulso, para que cambiarlos surta efecto sin recargar.
   */
  constructor(ajustes) {
    this._ajustes = ajustes;
    this._botones = new Map();
  }

  _de(nombre) {
    let b = this._botones.get(nombre);
    if (!b) { b = new Boton(); this._botones.set(nombre, b); }
    return b;
  }

  /** El dedo se apoyo. */
  press(nombre, ahora) {
    const b = this._de(nombre);
    b.dedo = true;
    if (b.estado === LIBRE) {
      b.estado = ENCENDIDO;
      b.desde = ahora;
    } else if (b.cola < MAX_COLA) {
      // Llego mientras salia otro pulso: va a la cola y no se pierde.
      b.cola += 1;
    }
  }

  /** El dedo se levanto. No apaga nada: el pulso dura lo que tiene que durar. */
  release(nombre) {
    const b = this._botones.get(nombre);
    if (b) b.dedo = false;
  }

  /** Suelta todo, sin dejar cola. Para cuando se pierde la conexion. */
  releaseAll() {
    for (const b of this._botones.values()) {
      b.dedo = false;
      b.cola = 0;
      if (b.estado === ENCENDIDO) { b.estado = HUECO; b.desde = 0; }
    }
  }

  /** Escribe en el frame el estado que toca ahora mismo. */
  apply(frame, ahora) {
    const { pulseMs, gapMs } = this._ajustes();

    for (const [nombre, b] of this._botones) {
      if (b.estado === ENCENDIDO) {
        frame.setButton(nombre, true);
        // Se apaga cuando ya duro lo minimo Y el dedo ya no esta: mientras el
        // dedo siga apoyado esto es una pulsacion mantenida normal.
        if (!b.dedo && ahora - b.desde >= pulseMs) {
          b.estado = HUECO;
          b.desde = ahora;
        }
      } else if (b.estado === HUECO) {
        frame.setButton(nombre, false);
        if (ahora - b.desde >= gapMs) {
          if (b.cola > 0) {
            b.cola -= 1;
            b.estado = ENCENDIDO;
            b.desde = ahora;
          } else if (b.dedo) {
            b.estado = ENCENDIDO;      // volvio a apoyar durante el hueco
            b.desde = ahora;
          } else {
            b.estado = LIBRE;
          }
        }
      } else {
        frame.setButton(nombre, false);
      }
    }
  }

  /** Solo para las pruebas: en que estado esta un boton. */
  _debug(nombre) {
    const b = this._botones.get(nombre);
    return b ? { estado: b.estado, cola: b.cola, dedo: b.dedo } : null;
  }
}

export const ESTADOS = { LIBRE, ENCENDIDO, HUECO };
