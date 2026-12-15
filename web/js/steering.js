// Motor de direccion: convierte el dedo o el sensor en el valor -1..1 final.
//
// Hay cuatro modos y todos terminan produciendo un "angulo del volante" en
// grados, que despues pasa por la misma curva (zona muerta -> linealidad ->
// offset de centro -> salida maxima). Separar "de donde sale el angulo" de
// "como se convierte en salida" es lo que permite que los ajustes comunes
// funcionen igual en todos los modos.

import { smoothTowards, steeringCurve, clamp, clamp11 } from './curves.js';

export const MODES = {
  WHEEL: 'wheel',        // volante en pantalla, se arrastra con el dedo
  TILT: 'tilt',          // inclinar el celular (acelerometro crudo)
  GYRO: 'gyro',          // inclinar el celular (giroscopio fusionado)
  GYRO_WHEEL: 'gyrowheel', // celular montado en un volante fisico
};

const SMOOTHING_TAU = { light: 0.012, medium: 0.030, heavy: 0.065 };

export class SteeringEngine {
  constructor(settings, sensors) {
    this.settings = settings;
    this.sensors = sensors;

    this.angle = 0;        // angulo mostrado en pantalla (grados)
    this.targetAngle = 0;  // a donde quiere llegar
    this.output = 0;       // -1..1 que se manda al juego

    this.game = null;      // 'truck' | 'f1' cuando hay un modo por juego

    this._touching = false;
    this._lastPointerAngle = 0;
    this._lastPointerTime = 0;
    this._pointerSpeed = 0;

    // Fusion giroscopio + acelerometro y deteccion automatica del signo.
    this._fused = 0;
    this._fusedReady = false;
    this._gyroSign = 0;
    this._signEvidence = 0;
    this._lastAccelAngle = 0;
  }

  get mode() {
    const mode = this.settings.steering.mode;
    // Los modos por juego no tienen volante en pantalla: se usa el giroscopio
    // sin cambiar el ajuste que el usuario tiene guardado.
    return this.game && mode === MODES.WHEEL ? MODES.GYRO : mode;
  }

  get maxAngle() {
    const s = this.settings.steering;
    switch (this.mode) {
      case MODES.WHEEL: return s.maxSteeringAngle;
      case MODES.GYRO_WHEEL: return s.lockToLock / 2;
      default: return s.maxTilt;
    }
  }

  // -- entrada tactil (modo volante) -------------------------------------
  beginTouch(pointerAngleDeg) {
    this._touching = true;
    this._lastPointerAngle = pointerAngleDeg;
    this._lastPointerTime = performance.now();
    this._pointerSpeed = 0;
  }

  moveTouch(pointerAngleDeg) {
    if (!this._touching) return;
    const now = performance.now();
    const dt = Math.max(1, now - this._lastPointerTime) / 1000;

    let delta = pointerAngleDeg - this._lastPointerAngle;
    if (delta > 180) delta -= 360;
    else if (delta < -180) delta += 360;

    // Velocidad suavizada del dedo, en grados/s.
    const instant = Math.abs(delta) / dt;
    this._pointerSpeed += (instant - this._pointerSpeed) * 0.35;

    this.targetAngle = clamp(
      this.targetAngle + delta * this._dragGain(),
      -this.maxAngle,
      this.maxAngle,
    );

    this._lastPointerAngle = pointerAngleDeg;
    this._lastPointerTime = now;
  }

  endTouch() {
    this._touching = false;
    this._pointerSpeed = 0;
  }

  /**
   * Ganancia del arrastre. Con "smoothing dinamico" activado, un movimiento
   * lento mueve el volante menos que el dedo (control fino) y un movimiento
   * rapido lo mueve mas (llegar al tope de un manotazo).
   */
  _dragGain() {
    const s = this.settings.steering;
    if (!s.dynamicSmoothing) return 1;
    const lo = s.slowSwipe;
    const hi = s.fastSwipe;
    const t = clamp((this._pointerSpeed - s.swipeThreshold * 0.5) / (s.swipeThreshold * 1.5), 0, 1);
    return lo + (hi - lo) * t;
  }

  // -- sensores -----------------------------------------------------------
  calibrate() {
    this.sensors.calibrate();
    this._fused = 0;
    this._fusedReady = false;
    this.targetAngle = 0;
    this.angle = 0;
    this.output = 0;
  }

  /**
   * Angulo fusionado giroscopio + acelerometro.
   *
   * El acelerometro da un angulo sin deriva pero sucio (cualquier sacudida lo
   * contamina); el giroscopio da un cambio de angulo limpio y rapido pero que
   * se va desviando. El filtro complementario se queda con lo bueno de cada
   * uno: sigue al giroscopio a corto plazo y se corrige con el acelerometro a
   * largo plazo.
   *
   * El signo del giroscopio respecto al angulo del acelerometro depende del
   * modelo de celular, asi que en vez de adivinarlo se deduce solo: se compara
   * hacia donde dice cada sensor que se movio, y cuando la evidencia es clara
   * se fija el signo.
   */
  _fusedAngle(axis, dt) {
    const accelAngle = this.sensors.angle(axis);
    const rate = this.sensors.rate(axis);

    if (!this._fusedReady) {
      this._fused = accelAngle;
      this._lastAccelAngle = accelAngle;
      this._fusedReady = true;
      return this._fused;
    }

    const accelDelta = accelAngle - this._lastAccelAngle;
    this._lastAccelAngle = accelAngle;

    if (this._gyroSign === 0) {
      // Solo cuenta el movimiento claro; el ruido en reposo no aporta nada.
      if (Math.abs(accelDelta) > 0.15 && Math.abs(rate) > 8) {
        this._signEvidence += accelDelta * rate * dt;
        if (Math.abs(this._signEvidence) > 30) {
          this._gyroSign = Math.sign(this._signEvidence);
        }
      }
      return (this._fused = accelAngle);
    }

    const predicted = this._fused + rate * this._gyroSign * dt;
    // Cuanto tira el acelerometro: 2% por tick a 120 Hz, igual a cualquier sendRate.
    const alpha = 1 - Math.pow(0.98, dt * 120);
    this._fused = predicted + (accelAngle - predicted) * alpha;
    return this._fused;
  }

  // -- actualizacion ------------------------------------------------------
  update(dt) {
    const s = this.settings.steering;

    switch (this.mode) {
      case MODES.WHEEL:
        this._updateWheel(dt);
        break;
      case MODES.GYRO_WHEEL:
        this.targetAngle = clamp(
          this.sensors.angle(s.rotationAxis) * (s.invert ? -1 : 1),
          -this.maxAngle,
          this.maxAngle,
        );
        this.angle = this.targetAngle;
        break;
      case MODES.GYRO:
        this.targetAngle = clamp(
          this._fusedAngle(s.rotationAxis, dt) * (s.invert ? -1 : 1),
          -this.maxAngle,
          this.maxAngle,
        );
        this.angle = this.targetAngle;
        break;
      case MODES.TILT:
      default: {
        const raw = this.sensors.angle(s.rotationAxis) * (s.invert ? -1 : 1);
        this.targetAngle = clamp(raw, -this.maxAngle, this.maxAngle);
        // El "tilt smooth time" es lo que le da peso al manejo por inclinacion.
        this.angle = s.tiltSmoothMs > 0
          ? smoothTowards(this.angle, this.targetAngle, s.tiltSmoothMs / 1000, dt)
          : this.targetAngle;
        break;
      }
    }

    let normalized = this.maxAngle > 0 ? this.angle / this.maxAngle : 0;

    // La zona muerta de los modos por inclinacion esta en grados, no en
    // fraccion, porque asi es como la piensa el usuario ("que no cuente si
    // muevo menos de 3 grados").
    let dz = s.deadzone;
    if (this.mode === MODES.TILT || this.mode === MODES.GYRO) {
      dz = this.maxAngle > 0 ? s.tiltDeadzoneDeg / this.maxAngle : 0;
    }

    this.output = steeringCurve(normalized, {
      deadzone: dz,
      linearity: s.linearity,
      centerOffset: this.game ? this.settings.gameOffsets[this.game] : s.centerOffset,
      maxOutput: s.maxOutput,
    });
    return this.output;
  }

  _updateWheel(dt) {
    const s = this.settings.steering;

    if (!this._touching && s.returnSpeed > 0) {
      // Volver al centro. La velocidad se expresa como fraccion del recorrido
      // total por segundo, para que se sienta igual con 90 que con 540 grados.
      const speed = s.returnSpeed * 0.6 * this.maxAngle;
      const step = speed * dt;
      if (Math.abs(this.targetAngle) <= step) this.targetAngle = 0;
      else this.targetAngle -= Math.sign(this.targetAngle) * step;
    }

    const tau = SMOOTHING_TAU[s.smoothing] ?? SMOOTHING_TAU.medium;
    this.angle = smoothTowards(this.angle, this.targetAngle, tau, dt);
    if (Math.abs(this.angle - this.targetAngle) < 0.05) this.angle = this.targetAngle;
  }

  /** Diagnostico para la pantalla de calibracion. */
  debug() {
    return {
      mode: this.mode,
      angle: this.angle,
      maxAngle: this.maxAngle,
      output: this.output,
      gyroSign: this._gyroSign,
      pointerSpeed: Math.round(this._pointerSpeed),
    };
  }
}

/** Angulo del dedo respecto al centro de un elemento, en grados (0 = arriba). */
export function pointerAngle(element, clientX, clientY) {
  const rect = element.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  return Math.atan2(clientX - cx, cy - clientY) * 180 / Math.PI;
}

export { clamp11 };
