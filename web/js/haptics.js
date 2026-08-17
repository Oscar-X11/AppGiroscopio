// Vibracion del celular.
//
// Dos fuentes:
//   * toques de la interfaz (pulsar un boton, tocar el tope del volante)
//   * la vibracion que el propio juego le pide al mando virtual, que ViGEm nos
//     reenvia y aqui se convierte en pulsos de `navigator.vibrate`
//
// `navigator.vibrate` no permite variar la intensidad, solo la duracion, asi
// que un motor fuerte se simula con pulsos mas largos y mas seguidos. Es
// aproximado, pero se siente bastante bien.

const PATTERNS = {
  tap: 12,
  press: 18,
  release: 8,
  limit: 30,      // el volante llego al tope
  connect: [30, 60, 30],
  disconnect: [80, 60, 80],
  shift: [10, 20, 14],
};

export class Haptics {
  constructor(settings) {
    this.settings = settings;
    this.supported = typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function';
    this._rumbleTimer = null;
    this._rumbleLevel = 0;
  }

  get enabled() {
    return this.supported && this.settings.haptics.enabled;
  }

  play(name) {
    if (!this.enabled) return;
    const pattern = PATTERNS[name];
    if (pattern === undefined) return;
    const scale = this.settings.haptics.strength;
    if (Array.isArray(pattern)) {
      navigator.vibrate(pattern.map((ms, i) => (i % 2 === 0 ? Math.round(ms * scale) : ms)));
    } else {
      navigator.vibrate(Math.max(1, Math.round(pattern * scale)));
    }
  }

  /**
   * Vibracion continua pedida por el juego. `large` y `small` van de 0 a 255
   * y son los dos motores del mando de Xbox.
   */
  setRumble(large, small) {
    if (!this.enabled || !this.settings.haptics.gameRumble) {
      this.stopRumble();
      return;
    }
    // El motor grande pesa mas que el chico en la sensacion final.
    const level = Math.min(255, large * 0.7 + small * 0.3) / 255;
    this._rumbleLevel = level * this.settings.haptics.strength;

    if (this._rumbleLevel < 0.03) {
      this.stopRumble();
      return;
    }
    if (this._rumbleTimer === null) {
      this._pulse();
      this._rumbleTimer = setInterval(() => this._pulse(), 90);
    }
  }

  _pulse() {
    if (this._rumbleLevel < 0.03) {
      this.stopRumble();
      return;
    }
    // 90 ms de ciclo: a intensidad maxima vibra casi todo el intervalo.
    navigator.vibrate(Math.max(8, Math.round(this._rumbleLevel * 75)));
  }

  stopRumble() {
    if (this._rumbleTimer !== null) {
      clearInterval(this._rumbleTimer);
      this._rumbleTimer = null;
    }
    this._rumbleLevel = 0;
    if (this.supported) navigator.vibrate(0);
  }
}
