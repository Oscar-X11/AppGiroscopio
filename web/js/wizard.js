// Asistente de calibracion del "offset de centro".
//
// Gira la direccion del juego muy despacio, primero a la derecha y despues a
// la izquierda, y el usuario avisa en cuanto el vehiculo empieza a moverse. Ese
// valor es el punto muerto interno del juego.

const RAMP_PER_S = 0.05;   // cuanto crece la direccion por segundo
const RAMP_MAX = 0.40;
const REACTION = 0.015;    // lo que sigue creciendo mientras el dedo reacciona
const OFFSET_MAX = 0.35;

export class CalibrationWizard {
  constructor(root, { onStart, onFinish }) {
    this.root = root;
    this.onStart = onStart;
    this.onFinish = onFinish;
    this.active = false;
    this.value = 0;          // lo que la app manda como direccion
    this._timer = null;
    this._found = [];

    this.text = root.querySelector('.wizard-text');
    this.bar = root.querySelector('.wizard-bar i');
    this.main = root.querySelector('.wizard-main');
    this.main.addEventListener('click', () => this._next());
    root.querySelector('.wizard-cancel').addEventListener('click', () => this.cancel());
  }

  open() {
    this.active = true;
    this.value = 0;
    this._found = [];
    this._step = 'intro';
    this.root.hidden = false;
    this.onStart?.();
    this._show('Abre el juego, deja el vehiculo detenido y sin pausa. ' +
      'La direccion va a girar sola muy despacio: toca el boton grande en cuanto ' +
      'veas que las ruedas o el volante del juego se mueven.', 'Empezar');
  }

  cancel() {
    if (!this.active) return;
    this._close();
  }

  _close() {
    clearInterval(this._timer);
    this.active = false;
    this.value = 0;
    this.root.hidden = true;
  }

  _show(text, button) {
    this.text.textContent = text;
    this.main.textContent = button;
    this.bar.style.width = `${(Math.abs(this.value) / RAMP_MAX) * 100}%`;
  }

  _ramp(sign) {
    clearInterval(this._timer);
    let magnitude = 0;
    let last = performance.now();
    this._step = sign > 0 ? 'right' : 'left';
    this.value = 0;
    this._show(sign > 0 ? 'Girando a la derecha…' : 'Ahora a la izquierda…', '¡Se movió!');
    this._timer = setInterval(() => {
      const now = performance.now();
      magnitude = Math.min(RAMP_MAX, magnitude + RAMP_PER_S * Math.min(0.2, (now - last) / 1000));
      last = now;
      this.value = sign * magnitude;
      this.bar.style.width = `${(magnitude / RAMP_MAX) * 100}%`;
      if (magnitude >= RAMP_MAX) {
        clearInterval(this._timer);
        this.value = 0;
        this._step = 'intro';
        this._found = [];
        this._show('No marcaste ningun movimiento. Revisa que el juego este abierto, ' +
          'sin pausa y usando el mando.', 'Repetir');
      }
    }, 30);
  }

  _next() {
    if (this._step === 'intro') { this._ramp(1); return; }
    if (this._step === 'right' || this._step === 'left') {
      clearInterval(this._timer);
      this._found.push(Math.max(0, Math.abs(this.value) - REACTION));
      this.value = 0;
      if (this._step === 'right') {
        this._step = 'between';
        this._show('Anotado. Deja que el volante vuelva al centro.', 'Seguir');
      } else {
        const average = (this._found[0] + this._found[1]) / 2;
        this.result = Math.round(Math.min(OFFSET_MAX, average) * 100) / 100;
        this._step = 'done';
        this._show(`Offset de centro medido: ${this.result.toFixed(2)}`, 'Guardar');
      }
      return;
    }
    if (this._step === 'between') { this._ramp(-1); return; }
    if (this._step === 'done') {
      this._close();
      this.onFinish?.(this.result);
    }
  }
}
