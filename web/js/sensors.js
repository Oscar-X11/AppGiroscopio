// Lectura de los sensores del celular.
//
// Se usan dos fuentes distintas y cada una sirve para algo diferente:
//
//   devicemotion -> accelerationIncludingGravity y rotationRate
//   deviceorientation -> alpha/beta/gamma (respaldo)
//
// Para los modos de volante lo que realmente importa es el **vector de
// gravedad**: cuando el celular esta parado, ese vector apunta siempre hacia
// abajo, asi que el angulo entre el y los ejes del telefono dice exactamente
// cuanto esta rotado. No acumula deriva, a diferencia de integrar el
// giroscopio, y por eso el volante no se va desviando solo con el tiempo.
//
// El giroscopio (rotationRate) se usa aparte, para el modo "acelerometro"
// donde lo que manda es la velocidad del movimiento, y para el apuntado por
// giro en modo mando.

import { unwrapDegrees } from './curves.js';

const RAD = Math.PI / 180;

export class Sensors {
  constructor() {
    this.available = false;
    this.permission = 'unknown'; // unknown | granted | denied | unsupported

    // Gravedad en el sistema de referencia del celular (m/s^2).
    this.gx = 0;
    this.gy = 0;
    this.gz = -9.81;

    // Velocidad angular en grados/s.
    this.rateX = 0;
    this.rateY = 0;
    this.rateZ = 0;

    this.lastEventAt = 0;
    this.sampleCount = 0;
    this.sampleRate = 0;

    this._windowStart = 0;
    this._windowSamples = 0;

    // Angulo continuo (puede pasar de 360) por cada eje, y su punto cero.
    this._unwrapped = { x: 0, y: 0, z: 0 };
    this._zero = { x: 0, y: 0, z: 0 };

    this._onMotion = this._onMotion.bind(this);
    this._onOrientation = this._onOrientation.bind(this);
  }

  /**
   * En iOS 13+ hay que pedir permiso desde un gesto del usuario, si no los
   * eventos simplemente nunca llegan.
   */
  static needsPermission() {
    return typeof DeviceMotionEvent !== 'undefined' &&
      typeof DeviceMotionEvent.requestPermission === 'function';
  }

  async requestPermission() {
    if (!Sensors.needsPermission()) {
      this.permission = 'granted';
      return true;
    }
    try {
      const motion = await DeviceMotionEvent.requestPermission();
      let orientation = 'granted';
      if (typeof DeviceOrientationEvent !== 'undefined' &&
          typeof DeviceOrientationEvent.requestPermission === 'function') {
        orientation = await DeviceOrientationEvent.requestPermission();
      }
      const ok = motion === 'granted' && orientation === 'granted';
      this.permission = ok ? 'granted' : 'denied';
      return ok;
    } catch (err) {
      this.permission = 'denied';
      return false;
    }
  }

  start() {
    if (typeof window === 'undefined') return;
    window.addEventListener('devicemotion', this._onMotion, { passive: true });
    window.addEventListener('deviceorientation', this._onOrientation, { passive: true });
    this._windowStart = performance.now();
  }

  stop() {
    window.removeEventListener('devicemotion', this._onMotion);
    window.removeEventListener('deviceorientation', this._onOrientation);
  }

  _onMotion(event) {
    const g = event.accelerationIncludingGravity;
    if (g && (g.x !== null || g.y !== null || g.z !== null)) {
      this.gx = g.x ?? 0;
      this.gy = g.y ?? 0;
      this.gz = g.z ?? 0;
      this.available = true;
    }
    const r = event.rotationRate;
    if (r) {
      this.rateX = r.beta ?? 0;
      this.rateY = r.gamma ?? 0;
      this.rateZ = r.alpha ?? 0;
    }
    this._tick();
  }

  _onOrientation(event) {
    // Respaldo para navegadores que no dan accelerationIncludingGravity:
    // se reconstruye el vector de gravedad a partir de beta/gamma.
    if (this.available) return;
    const beta = (event.beta ?? 0) * RAD;
    const gamma = (event.gamma ?? 0) * RAD;
    this.gx = -Math.sin(gamma) * 9.81;
    this.gy = Math.sin(beta) * Math.cos(gamma) * 9.81;
    this.gz = -Math.cos(beta) * Math.cos(gamma) * 9.81;
    this.available = true;
    this._tick();
  }

  _tick() {
    const now = performance.now();
    this.lastEventAt = now;
    this.sampleCount++;
    this._windowSamples++;
    const elapsed = now - this._windowStart;
    if (elapsed >= 1000) {
      this.sampleRate = (this._windowSamples * 1000) / elapsed;
      this._windowSamples = 0;
      this._windowStart = now;
    }
    this._updateAngles();
  }

  /**
   * Angulo crudo de rotacion alrededor de cada eje del celular, en grados.
   *
   *   z -> giro en el plano de la pantalla (el que usa un volante)
   *   x -> inclinacion adelante/atras
   *   y -> inclinacion lateral
   */
  _rawAngles() {
    return {
      z: Math.atan2(this.gx, this.gy) / RAD,
      x: Math.atan2(this.gy, this.gz) / RAD,
      y: Math.atan2(this.gx, this.gz) / RAD,
    };
  }

  _updateAngles() {
    const raw = this._rawAngles();
    for (const axis of ['x', 'y', 'z']) {
      this._unwrapped[axis] = unwrapDegrees(this._unwrapped[axis], raw[axis]);
    }
  }

  /** Fija el cero: la posicion actual del celular pasa a ser el centro. */
  calibrate() {
    this._updateAngles();
    for (const axis of ['x', 'y', 'z']) {
      this._zero[axis] = this._unwrapped[axis];
    }
  }

  /**
   * Angulo respecto al cero calibrado, en grados. Sigue creciendo mas alla de
   * 360, que es justo lo que hace falta para un volante de 2000 grados.
   */
  angle(axis = 'z') {
    return this._unwrapped[axis] - this._zero[axis];
  }

  /** Velocidad angular alrededor del eje pedido, en grados/s. */
  rate(axis = 'z') {
    if (axis === 'x') return this.rateX;
    if (axis === 'y') return this.rateY;
    return this.rateZ;
  }

  get healthy() {
    return this.available && (performance.now() - this.lastEventAt) < 1000;
  }
}
