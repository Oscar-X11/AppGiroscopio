// Controles tactiles: volante, pedales, sticks, botones y area de camara.
//
// Todos usan Pointer Events con `setPointerCapture`, que es lo que hace que el
// dedo siga controlando el elemento aunque se salga de el (indispensable en un
// volante: al girar, el dedo termina lejos de donde empezo).
//
// Nota sobre retraso: cuando el navegador lo soporta se escucha
// `pointerrawupdate` en vez de `pointermove`. Ese evento se dispara a la
// frecuencia real del digitalizador (a veces 240 Hz) en lugar de una vez por
// cuadro, y en un volante se nota.

const HAS_RAW_UPDATE = typeof window !== 'undefined' && 'onpointerrawupdate' in window;
const MOVE_EVENT = HAS_RAW_UPDATE ? 'pointerrawupdate' : 'pointermove';

const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

/**
 * Captura el puntero sin dejar que un fallo rompa el control.
 *
 * `setPointerCapture` puede lanzar si el puntero ya no esta activo (el dedo se
 * levanto entre el evento y el manejador, el navegador cancelo el gesto...).
 * Antes esa excepcion cortaba el manejador antes de registrar la pulsacion, y
 * el boton simplemente no respondia. La captura es una mejora, no un
 * requisito: sin ella el control sigue funcionando mientras el dedo no se
 * salga del elemento.
 */
function capture(element, pointerId) {
  try {
    element.setPointerCapture(pointerId);
  } catch {
    /* seguimos sin captura */
  }
}

class PointerControl {
  constructor(element) {
    this.element = element;
    this.activePointer = null;
    element.style.touchAction = 'none';

    this._down = this._down.bind(this);
    this._move = this._move.bind(this);
    this._up = this._up.bind(this);

    element.addEventListener('pointerdown', this._down);
    element.addEventListener(MOVE_EVENT, this._move);
    element.addEventListener('pointerup', this._up);
    element.addEventListener('pointercancel', this._up);
    element.addEventListener('lostpointercapture', this._up);
    // El menu contextual del long-press arruina cualquier control sostenido.
    element.addEventListener('contextmenu', (e) => e.preventDefault());
  }

  _down(event) {
    if (this.activePointer !== null) return;
    this.activePointer = event.pointerId;
    capture(this.element, event.pointerId);
    this.element.classList.add('is-active');
    event.preventDefault();
    this.onDown(event);
  }

  _move(event) {
    if (event.pointerId !== this.activePointer) return;
    event.preventDefault();
    this.onMove(event);
  }

  _up(event) {
    if (event.pointerId !== this.activePointer) return;
    this.activePointer = null;
    this.element.classList.remove('is-active');
    if (this.element.hasPointerCapture?.(event.pointerId)) {
      this.element.releasePointerCapture(event.pointerId);
    }
    this.onUp(event);
  }

  onDown() {}
  onMove() {}
  onUp() {}
}

/** Volante: el dedo lo gira, el elemento se rota con CSS. */
export class WheelControl extends PointerControl {
  constructor(element, engine, { onLimit } = {}) {
    super(element);
    this.engine = engine;
    this.onLimit = onLimit;
    this._wasAtLimit = false;
  }

  _angleOf(event) {
    const rect = this.element.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    return Math.atan2(event.clientX - cx, cy - event.clientY) * 180 / Math.PI;
  }

  onDown(event) { this.engine.beginTouch(this._angleOf(event)); }
  onMove(event) { this.engine.moveTouch(this._angleOf(event)); }
  onUp() { this.engine.endTouch(); }

  /** Se llama en cada cuadro desde el bucle principal. */
  render() {
    const angle = this.engine.angle;
    this.element.style.transform = `rotate(${angle.toFixed(2)}deg)`;
    const atLimit = Math.abs(angle) >= this.engine.maxAngle - 0.5;
    if (atLimit && !this._wasAtLimit) this.onLimit?.();
    this._wasAtLimit = atLimit;
    this.element.classList.toggle('at-limit', atLimit);
  }
}

/**
 * Pedal: barra vertical. El recorrido va de abajo (0) a arriba (1).
 *
 * En modo crucero el valor se queda donde lo dejaste al soltar, que es lo que
 * hace falta cuando tienes las dos manos ocupadas en un volante fisico.
 */
export class PedalControl extends PointerControl {
  constructor(element, settings, { onChange } = {}) {
    super(element);
    this.settings = settings;
    this.onChange = onChange;
    this.value = 0;
    this.fill = element.querySelector('.pedal-fill');
    this.readout = element.querySelector('.pedal-value');
  }

  get isButtonStyle() {
    return this.settings.pedals.style === 'button';
  }

  _valueFrom(event) {
    const rect = this.element.getBoundingClientRect();
    return clamp(1 - (event.clientY - rect.top) / rect.height, 0, 1);
  }

  onDown(event) {
    this._set(this.isButtonStyle ? 1 : this._valueFrom(event));
  }

  onMove(event) {
    if (!this.isButtonStyle) this._set(this._valueFrom(event));
  }

  onUp() {
    if (!this.settings.pedals.cruise) this._set(0);
  }

  _set(value) {
    if (this.value === value) return;
    this.value = value;
    this.onChange?.(value);
    this.render();
  }

  render() {
    if (this.fill) this.fill.style.height = `${(this.value * 100).toFixed(1)}%`;
    if (this.readout) this.readout.textContent = `${Math.round(this.value * 100)}%`;
  }

  reset() { this._set(0); }
}

/** Stick analogico con retorno al centro. */
export class StickControl extends PointerControl {
  constructor(element, { onChange } = {}) {
    super(element);
    this.knob = element.querySelector('.stick-knob');
    this.onChange = onChange;
    this.x = 0;
    this.y = 0;
  }

  _update(event) {
    const rect = this.element.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const radius = rect.width / 2;
    let dx = (event.clientX - cx) / radius;
    let dy = (cy - event.clientY) / radius;
    const magnitude = Math.hypot(dx, dy);
    if (magnitude > 1) { dx /= magnitude; dy /= magnitude; }
    this.x = dx;
    this.y = dy;
    this.onChange?.(dx, dy);
    this.render();
  }

  onDown(event) { this._update(event); }
  onMove(event) { this._update(event); }
  onUp() { this.reset(); }

  reset() {
    this.x = 0;
    this.y = 0;
    this.onChange?.(0, 0);
    this.render();
  }

  render() {
    if (!this.knob) return;
    const rect = this.element.getBoundingClientRect();
    const radius = rect.width / 2 * 0.62;
    this.knob.style.transform = `translate(${(this.x * radius).toFixed(1)}px, ${(-this.y * radius).toFixed(1)}px)`;
  }
}

/**
 * Area de camara: arrastre relativo, como un touchpad.
 *
 * El valor no depende de donde tocas sino de cuanto mueves el dedo desde el
 * punto anterior, que es como se siente natural para mirar alrededor. Se
 * acumula un desplazamiento que decae solo, de modo que mientras arrastras la
 * camara gira y al soltar se frena.
 */
export class LookPad extends PointerControl {
  constructor(element, settings, { onChange } = {}) {
    super(element);
    this.settings = settings;
    this.onChange = onChange;
    this.x = 0;
    this.y = 0;
    this._lastX = 0;
    this._lastY = 0;
  }

  onDown(event) {
    this._lastX = event.clientX;
    this._lastY = event.clientY;
  }

  onMove(event) {
    const rect = this.element.getBoundingClientRect();
    const scale = this.settings.look.sensitivity * 3.2 / Math.max(rect.width, 1);
    const dx = (event.clientX - this._lastX) * scale;
    const dy = (event.clientY - this._lastY) * scale;
    this._lastX = event.clientX;
    this._lastY = event.clientY;

    this.x = clamp(this.x + dx * 8, -1, 1);
    this.y = clamp(this.y - dy * 8, -1, 1);
    this.onChange?.(this.x, this.y);
  }

  onUp() {
    if (this.settings.look.returnToCenter) {
      this.x = 0;
      this.y = 0;
      this.onChange?.(0, 0);
    }
  }

  /** Decaimiento por cuadro: sin dedo encima, la camara se detiene sola. */
  update(dt) {
    if (this.activePointer !== null) return;
    if (!this.settings.look.returnToCenter) return;
    const decay = Math.exp(-dt / 0.06);
    this.x *= decay;
    this.y *= decay;
    if (Math.abs(this.x) < 0.002) this.x = 0;
    if (Math.abs(this.y) < 0.002) this.y = 0;
    this.onChange?.(this.x, this.y);
  }
}

/**
 * Boton. Se lleva la cuenta de los dedos encima en vez de un solo booleano:
 * si dos dedos caen sobre el mismo boton y uno se levanta, el boton tiene que
 * seguir presionado hasta que se vayan los dos.
 */
export class ButtonControl {
  constructor(element, name, { onPress, onRelease } = {}) {
    this.element = element;
    this.name = name;
    this.pressed = false;
    this.onPress = onPress;
    this.onRelease = onRelease;
    this._pointers = new Set();

    element.style.touchAction = 'none';
    element.addEventListener('contextmenu', (e) => e.preventDefault());

    element.addEventListener('pointerdown', (event) => {
      capture(element, event.pointerId);
      this._add(event.pointerId);
      event.preventDefault();
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      element.addEventListener(type, (event) => this._remove(event.pointerId));
    }
  }

  _add(id) {
    this._pointers.add(id);
    if (!this.pressed) {
      this.pressed = true;
      this.element.classList.add('is-active');
      this.onPress?.(this.name);
    }
  }

  _remove(id) {
    this._pointers.delete(id);
    if (this.pressed && this._pointers.size === 0) {
      this.pressed = false;
      this.element.classList.remove('is-active');
      this.onRelease?.(this.name);
    }
  }

  release() {
    this._pointers.clear();
    if (this.pressed) {
      this.pressed = false;
      this.element.classList.remove('is-active');
      this.onRelease?.(this.name);
    }
  }
}

export { clamp, MOVE_EVENT, HAS_RAW_UPDATE };
