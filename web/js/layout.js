// Editor de disposicion: mover y redimensionar los controles.
//
// Las posiciones se guardan en porcentaje del ancho/alto de la pantalla, no en
// pixeles, para que la disposicion siga siendo valida si el celular cambia de
// resolucion o si abres la app en otro dispositivo.
//
// Cada disposicion (volante / mando) guarda sus propias posiciones, porque los
// controles utiles en cada una son distintos.

const STORAGE_KEY = 'appgiroscopio.layout.v1';
const PRESETS_KEY = 'appgiroscopio.presets.v1';
const MODOS = ['wheel', 'gamepad', 'truck', 'f1'];

export class LayoutEditor {
  constructor(root, { onToast } = {}) {
    this.root = root;
    this.onToast = onToast;
    this.editing = false;
    this.selected = null;
    this.mode = 'wheel';
    this.saved = this._read();

    this._dragPointer = null;
    this._dragOffset = { x: 0, y: 0 };

    this._onDown = this._onDown.bind(this);
    this._onMove = this._onMove.bind(this);
    this._onUp = this._onUp.bind(this);
  }

  get controls() {
    return Array.from(this.root.querySelectorAll('.ctl'));
  }

  _read() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }

  _write() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.saved));
    } catch { /* sin almacenamiento: la disposicion dura lo que la sesion */ }
  }

  /**
   * Guarda la disposicion de fabrica para poder volver a ella.
   *
   * Cada control trae en el HTML su posicion para el modo volante (`--x`,
   * `--y`, `--scale`) y, opcionalmente, la del modo mando en `data-gp` con el
   * formato `"x,y,escala"`. Los controles que se sienten bien en el mismo
   * lugar en los dos modos simplemente no llevan `data-gp`.
   */
  captureDefaults() {
    this.defaults = { wheel: {}, gamepad: {}, truck: {}, f1: {} };
    for (const el of this.controls) {
      const key = el.dataset.ctl;
      const base = {
        x: el.style.getPropertyValue('--x'),
        y: el.style.getPropertyValue('--y'),
        scale: el.style.getPropertyValue('--scale') || '1',
      };
      this.defaults.wheel[key] = base;

      for (const [mode, attr] of [['gamepad', 'gp'], ['truck', 'truck'], ['f1', 'f1']]) {
        const [x, y, scale] = (el.dataset[attr] || '').split(',').map((part) => part.trim());
        this.defaults[mode][key] = y ? { x, y, scale: scale || '1' } : base;
      }
    }
  }

  setMode(mode) {
    this.mode = mode;
    this.apply();
  }

  apply() {
    const stored = this.saved[this.mode] || {};
    const defaults = this.defaults?.[this.mode] || {};
    for (const el of this.controls) {
      const key = el.dataset.ctl;
      const pos = stored[key] || defaults[key];
      if (!pos) continue;
      el.style.setProperty('--x', pos.x);
      el.style.setProperty('--y', pos.y);
      el.style.setProperty('--scale', pos.scale ?? '1');
    }
  }

  _store(el) {
    const bucket = (this.saved[this.mode] ||= {});
    bucket[el.dataset.ctl] = {
      x: el.style.getPropertyValue('--x'),
      y: el.style.getPropertyValue('--y'),
      scale: el.style.getPropertyValue('--scale') || '1',
    };
    this._write();
  }

  start() {
    if (this.editing) return;
    this.editing = true;
    document.body.classList.add('editing');
    this.root.addEventListener('pointerdown', this._onDown, true);
    this.root.addEventListener('pointermove', this._onMove, true);
    this.root.addEventListener('pointerup', this._onUp, true);
    this.root.addEventListener('pointercancel', this._onUp, true);
    this.onToast?.('Arrastra los controles a donde te queden comodos');
  }

  stop() {
    if (!this.editing) return;
    this.editing = false;
    document.body.classList.remove('editing');
    this.root.removeEventListener('pointerdown', this._onDown, true);
    this.root.removeEventListener('pointermove', this._onMove, true);
    this.root.removeEventListener('pointerup', this._onUp, true);
    this.root.removeEventListener('pointercancel', this._onUp, true);
    this._select(null);
  }

  reset() {
    delete this.saved[this.mode];
    this._write();
    this.apply();
    this.onToast?.('Disposicion original restaurada');
  }

  // ── Disposiciones guardadas ──────────────────────────────────────────
  //
  // Cada juego pide una colocacion distinta: en un shooter quieres los sticks
  // grandes y los botones a mano, en un juego de autos el volante enorme y los
  // pedales en los bordes. Rehacerlo cada vez no tiene sentido, asi que se
  // guardan con nombre y se cargan de un toque.

  _readPresets() {
    try {
      const raw = localStorage.getItem(PRESETS_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }

  _writePresets(presets) {
    try {
      localStorage.setItem(PRESETS_KEY, JSON.stringify(presets));
    } catch { /* sin almacenamiento: se pierden al cerrar */ }
  }

  listPresets() {
    return Object.keys(this._readPresets()).sort((a, b) => a.localeCompare(b, 'es'));
  }

  /** Guarda la colocacion actual de **todos los modos** con ese nombre. */
  savePreset(name) {
    const limpio = String(name).trim().slice(0, 40);
    if (!limpio) return false;
    const presets = this._readPresets();
    // Se parte de la disposicion de fabrica y encima va lo que el usuario haya
    // movido, para que el preset quede completo aunque solo tocara un control.
    presets[limpio] = Object.fromEntries(MODOS.map((m) =>
      [m, { ...(this.defaults?.[m] ?? {}), ...(this.saved[m] ?? {}) }]));
    this._writePresets(presets);
    return true;
  }

  loadPreset(name) {
    const preset = this._readPresets()[name];
    if (!preset) return false;
    for (const m of MODOS) this.saved[m] = { ...(preset[m] ?? {}) };
    this._write();
    this.apply();
    return true;
  }

  deletePreset(name) {
    const presets = this._readPresets();
    if (!(name in presets)) return false;
    delete presets[name];
    this._writePresets(presets);
    return true;
  }

  /** Todo lo de disposicion, para exportar. */
  exportState() {
    return { current: this.saved, presets: this._readPresets() };
  }

  importState(state) {
    if (!state || typeof state !== 'object') return false;
    if (state.current && typeof state.current === 'object') {
      this.saved = state.current;
      this._write();
      this.apply();
    }
    if (state.presets && typeof state.presets === 'object') {
      this._writePresets(state.presets);
    }
    return true;
  }

  _select(el) {
    if (this.selected) this.selected.classList.remove('selected');
    this.selected = el;
    if (el) el.classList.add('selected');
  }

  scaleSelected(scale) {
    if (!this.selected) return;
    this.selected.style.setProperty('--scale', String(scale));
    this._store(this.selected);
  }

  get selectedScale() {
    if (!this.selected) return 1;
    return parseFloat(this.selected.style.getPropertyValue('--scale') || '1');
  }

  _onDown(event) {
    const el = event.target.closest('.ctl');
    if (!el) return;
    // En modo edicion los controles no deben reaccionar como controles.
    event.preventDefault();
    event.stopPropagation();

    this._select(el);
    this._dragPointer = event.pointerId;

    const rect = el.getBoundingClientRect();
    this._dragOffset = { x: event.clientX - rect.left, y: event.clientY - rect.bottom };
    this.root.setPointerCapture(event.pointerId);
  }

  _onMove(event) {
    if (event.pointerId !== this._dragPointer || !this.selected) return;
    event.preventDefault();
    event.stopPropagation();

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const left = event.clientX - this._dragOffset.x;
    const bottom = vh - (event.clientY - this._dragOffset.y);

    // Se deja siempre un margen visible para que ningun control se pueda
    // arrastrar fuera de la pantalla y quedar inalcanzable.
    const x = Math.max(-2, Math.min(96, (left / vw) * 100));
    const y = Math.max(-2, Math.min(92, (bottom / vh) * 100));

    this.selected.style.setProperty('--x', `${x.toFixed(2)}%`);
    this.selected.style.setProperty('--y', `${y.toFixed(2)}%`);
  }

  _onUp(event) {
    if (event.pointerId !== this._dragPointer) return;
    this._dragPointer = null;
    if (this.selected) this._store(this.selected);
  }
}
