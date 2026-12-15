// Ajustes de la app, con valores por defecto y guardado en localStorage.
//
// Los valores por defecto estan elegidos para que funcione bien de entrada en
// juegos tipo Forza / GTA: volante de 180 grados, offset de centro 0.24 (que es
// mas o menos donde arrancan a responder la mayoria de los juegos) y suavizado
// medio.

const STORAGE_KEY = 'appgiroscopio.settings.v1';

export const DEFAULTS = {
  layout: 'wheel',          // wheel | gamepad
  sendRate: 120,            // Hz a los que se manda el estado

  steering: {
    mode: 'wheel',          // wheel | tilt | gyro | gyrowheel
    maxSteeringAngle: 180,  // grados hasta el tope (modo volante)
    lockToLock: 540,        // grados totales (modo gyro wheel)
    maxTilt: 40,            // grados hasta el tope (modos por inclinacion)
    tiltDeadzoneDeg: 2,
    tiltSmoothMs: 0,
    rotationAxis: 'z',      // x | y | z
    invert: false,

    smoothing: 'medium',    // light | medium | heavy
    dynamicSmoothing: true,
    slowSwipe: 0.45,
    fastSwipe: 1.5,
    swipeThreshold: 220,    // grados/s a partir de los cuales es "rapido"
    returnSpeed: 4,         // 0 = no vuelve al centro
    deadzone: 0,
    linearity: 50,
    centerOffset: 0.24,
    maxOutput: 1,
    calibrationHud: false,
  },

  //: Offset de centro de los modos por juego. F1 y los simuladores de camion
  //: necesitan 0: con el 0.24 general el volante del juego se ve chueco.
  gameOffsets: { truck: 0, f1: 0 },

  pedals: {
    style: 'slider',        // slider | button
    cruise: false,          // el pedal se queda donde lo dejaste
    throttleLinearity: 50,
    brakeLinearity: 50,
    deadzone: 0,
    offset: 0,
    maxOutput: 1,
  },

  air: {
    enabled: false,
    gyroMode: false,
    cruise: false,
  },

  sticks: {
    mode: 'floating',     // fixed | floating
    deadzone: 0.10,       // fraccion del recorrido ignorada al centro
    saturation: 0.90,     // fraccion en la que ya se llega al tope
    linearity: 50,
    snap: false,          // redondear a 8 direcciones
    edgeHaptic: true,     // vibrar al llegar al tope
  },

  look: {
    sensitivity: 1.0,
    acceleration: 0.6,
    gyroAim: false,
    gyroAimScale: 0.8,     // horizontal
    gyroAimScaleY: 0.8,    // vertical
    gyroDeadzone: 2,       // grados/s que se ignoran (temblores)
    gyroAimButton: 'always', // always | hold | toggle
    invertY: false,
    returnToCenter: true,
  },

  //: Forma de las pulsaciones. Ver web/js/buttons.js: un toque muy rapido se
  //: perderia entero, y dos seguidos se fundirian en uno solo.
  buttons: {
    pulseMs: 60,          // minimo que se mantiene pulsado, aunque sueltes antes
    gapMs: 50,            // minimo que se suelta antes de poder volver a pulsar
  },

  haptics: {
    enabled: true,
    strength: 1.0,
    gameRumble: true,
    buttonFeedback: true,
  },

  display: {
    keepAwake: true,
    fullscreen: true,
    showHud: true,
    hideUiTimeoutMs: 0,
    uiScale: 1.0,         // tamanio de todos los controles a la vez
    opacity: 1.0,
    showExtras: false,    // LB/RB/LT/RT, D-pad y C1-C6 que vienen ocultos
    twoFingerCenter: false, // dos dedos en una zona vacia fijan el centro
    lockLayout: false,    // evita mover controles sin querer
  },

  //: Controles ocultos, por su `data-ctl`. Menos cosas en pantalla es mas
  //: sitio para las que si usas.
  hidden: [],

  customButtons: ['Custom 1', 'Custom 2', 'Custom 3', 'Custom 4', 'Custom 5', 'Custom 6'],
};

/**
 * Fusiona `override` sobre `base` devolviendo **siempre una copia profunda**.
 *
 * Lo de la copia profunda no es un detalle: `{ ...DEFAULTS }` copia solo el
 * primer nivel, asi que `ajustes.steering` seguiria siendo *el mismo objeto*
 * que `DEFAULTS.steering`. Cambiar un ajuste escribiria dentro de los valores
 * de fabrica, y a partir de ahi "restablecer" devolveria justo los valores que
 * el usuario queria tirar. Es un fallo silencioso y muy dificil de ver.
 */
function deepMerge(base, override) {
  const out = Array.isArray(base) ? base.slice() : { ...base };
  for (const [key, value] of Object.entries(out)) {
    if (value && typeof value === 'object') out[key] = deepMerge(value, null);
  }
  if (!override || typeof override !== 'object') return out;
  for (const [key, value] of Object.entries(override)) {
    if (!(key in out)) continue;
    if (value && typeof value === 'object' && !Array.isArray(value) &&
        out[key] && typeof out[key] === 'object' && !Array.isArray(out[key])) {
      out[key] = deepMerge(out[key], value);
    } else if (Array.isArray(out[key]) && Array.isArray(value)) {
      // `hidden` crece y encoge segun lo que el usuario oculte; las demas
      // listas (los nombres de los botones personalizados) tienen tamanio fijo.
      out[key] = key === 'hidden' ? value.slice() : value.slice(0, out[key].length);
    } else if (typeof out[key] === typeof value) {
      out[key] = value;
    }
  }
  return out;
}

export class Settings {
  constructor() {
    this._data = deepMerge(DEFAULTS, this._read());
    this._listeners = new Set();
    this._saveTimer = null;
    Object.assign(this, this._data);
  }

  _read() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  /** Guardado diferido: mover un slider no escribe en disco en cada pixel. */
  save() {
    clearTimeout(this._saveTimer);
    this._saveTimer = setTimeout(() => {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(this.toJSON()));
      } catch { /* modo incognito o cuota llena: no es fatal */ }
    }, 250);
  }

  /** Cambia un ajuste con notacion de punto: set('steering.linearity', 70). */
  set(path, value) {
    const parts = path.split('.');
    let target = this;
    for (let i = 0; i < parts.length - 1; i++) target = target[parts[i]];
    const key = parts[parts.length - 1];
    if (target[key] === value) return;
    target[key] = value;
    this.save();
    this._emit(path, value);
  }

  get(path) {
    return path.split('.').reduce((obj, key) => (obj == null ? obj : obj[key]), this);
  }

  onChange(fn) {
    this._listeners.add(fn);
    return () => this._listeners.delete(fn);
  }

  _emit(path, value) {
    for (const fn of this._listeners) fn(path, value);
  }

  reset() {
    const fresh = deepMerge(DEFAULTS, null);
    Object.assign(this, fresh);
    this.save();
    this._emit('*', null);
  }

  /**
   * Devuelve solo unas claves a sus valores de fabrica.
   *
   * Es lo que permite decir "el volante quedo raro, devuelvelo como estaba"
   * sin tirar tambien la disposicion, la sensibilidad de los sticks y todo lo
   * demas que ya tenias afinado.
   */
  resetKeys(keys) {
    for (const key of keys) {
      if (!(key in DEFAULTS)) continue;
      const original = DEFAULTS[key];
      this[key] = (original && typeof original === 'object')
        ? deepMerge(original, null)      // copia, para no compartir el objeto
        : original;
    }
    this.save();
    this._emit('*', null);
  }

  toJSON() {
    const out = {};
    for (const key of Object.keys(DEFAULTS)) out[key] = this[key];
    return out;
  }
}

/**
 * Descripcion de los controles del panel de ajustes. La interfaz se genera
 * desde aqui, asi que agregar un ajuste nuevo es agregar una linea.
 */
export const SETTINGS_SCHEMA = [
  {
    id: 'steering',
    resets: ['steering'],
    title: 'Direccion',
    items: [
      { path: 'steering.mode', label: 'Modo', type: 'select', options: [
        { value: 'wheel', label: 'Volante en pantalla' },
        { value: 'tilt', label: 'Inclinacion (acelerometro)' },
        { value: 'gyro', label: 'Inclinacion (giroscopio)' },
        { value: 'gyrowheel', label: 'Gyro Wheel (celular montado)' },
      ] },
      { path: 'steering.maxSteeringAngle', label: 'Angulo maximo', type: 'range',
        min: 45, max: 540, step: 5, unit: '°', showIf: (s) => s.steering.mode === 'wheel',
        help: 'Cuanto hay que girar para llegar al tope. 90° para arcade, 180-270° para simulacion.' },
      { path: 'steering.lockToLock', label: 'Lock to lock', type: 'range',
        min: 180, max: 2000, step: 20, unit: '°', showIf: (s) => s.steering.mode === 'gyrowheel',
        help: 'Giro total de tope a tope. El valor es el doble de lo que giras hacia un lado.' },
      { path: 'steering.maxTilt', label: 'Inclinacion maxima', type: 'range',
        min: 10, max: 90, step: 1, unit: '°',
        showIf: (s) => s.steering.mode === 'tilt' || s.steering.mode === 'gyro' },
      { path: 'steering.tiltDeadzoneDeg', label: 'Zona muerta', type: 'range',
        min: 0, max: 15, step: 0.5, unit: '°',
        showIf: (s) => s.steering.mode === 'tilt' || s.steering.mode === 'gyro' },
      { path: 'steering.tiltSmoothMs', label: 'Suavizado de inclinacion', type: 'range',
        min: 0, max: 300, step: 10, unit: ' ms', showIf: (s) => s.steering.mode === 'tilt',
        help: '0 = respuesta arcade inmediata. Mas alto se siente pesado.' },
      { path: 'steering.rotationAxis', label: 'Eje de rotacion', type: 'select',
        options: [{ value: 'z', label: 'Z (pantalla)' }, { value: 'x', label: 'X' }, { value: 'y', label: 'Y' }],
        showIf: (s) => s.steering.mode !== 'wheel',
        help: 'Z sirve para casi todos los montajes. Cambialo si el volante no responde bien.' },
      { path: 'steering.invert', label: 'Invertir direccion', type: 'toggle',
        showIf: (s) => s.steering.mode !== 'wheel' },
      { path: 'steering.smoothing', label: 'Suavizado', type: 'select',
        options: [{ value: 'light', label: 'Ligero' }, { value: 'medium', label: 'Medio' }, { value: 'heavy', label: 'Pesado' }],
        showIf: (s) => s.steering.mode === 'wheel' },
      { path: 'steering.dynamicSmoothing', label: 'Sensibilidad dinamica', type: 'toggle',
        showIf: (s) => s.steering.mode === 'wheel',
        help: 'Arrastres lentos = control fino. Manotazos = llegas al tope de golpe.' },
      { path: 'steering.slowSwipe', label: 'Arrastre lento', type: 'range',
        min: 0.1, max: 1.5, step: 0.05,
        showIf: (s) => s.steering.mode === 'wheel' && s.steering.dynamicSmoothing },
      { path: 'steering.fastSwipe', label: 'Arrastre rapido', type: 'range',
        min: 0.5, max: 3, step: 0.05,
        showIf: (s) => s.steering.mode === 'wheel' && s.steering.dynamicSmoothing },
      { path: 'steering.returnSpeed', label: 'Vuelta al centro', type: 'range',
        min: 0, max: 8, step: 1, showIf: (s) => s.steering.mode === 'wheel' },
      { path: 'steering.linearity', label: 'Linealidad', type: 'range',
        min: 0, max: 100, step: 1,
        help: '50 = uno a uno. Menos = suave al centro. Mas = sensible al centro.' },
      { path: 'gameOffsets.f1', label: 'Offset de centro en F1', type: 'range',
        min: 0, max: 0.4, step: 0.01,
        help: 'Solo en el perfil F1. Dejalo en 0 si el volante del juego se ve chueco.' },
      { path: 'gameOffsets.truck', label: 'Offset de centro en Truck Simulator', type: 'range',
        min: 0, max: 0.4, step: 0.01,
        help: 'Solo en el perfil Truck Simulator. Dejalo en 0 si el volante del juego se ve chueco.' },
      { path: 'steering.centerOffset', label: 'Offset de centro', type: 'range',
        min: 0, max: 0.6, step: 0.01,
        help: 'Si el auto tarda en reaccionar, subelo. Si salta de golpe, bajalo.' },
      { path: 'steering.maxOutput', label: 'Salida maxima', type: 'range', min: 0.3, max: 1, step: 0.01 },
      { path: 'steering.calibrationHud', label: 'Modo calibracion', type: 'toggle',
        help: 'Muestra el valor exacto que recibe el juego, de -1 a 1.' },
    ],
  },
  {
    id: 'pedals',
    resets: ['pedals'],
    title: 'Pedales',
    items: [
      { path: 'pedals.style', label: 'Estilo', type: 'select',
        options: [{ value: 'slider', label: 'Analogico (deslizar)' }, { value: 'button', label: 'Boton (todo o nada)' }] },
      { path: 'pedals.cruise', label: 'Modo crucero', type: 'toggle',
        help: 'El pedal se queda donde lo sueltas. Util con el celular montado en un volante.' },
      { path: 'pedals.throttleLinearity', label: 'Linealidad acelerador', type: 'range', min: 0, max: 100, step: 1 },
      { path: 'pedals.brakeLinearity', label: 'Linealidad freno', type: 'range', min: 0, max: 100, step: 1 },
      { path: 'pedals.offset', label: 'Offset', type: 'range', min: 0, max: 0.5, step: 0.01 },
      { path: 'pedals.maxOutput', label: 'Salida maxima', type: 'range', min: 0.3, max: 1, step: 0.01 },
    ],
  },
  {
    id: 'air',
    resets: ['air'],
    title: 'Controles de aire',
    items: [
      { path: 'air.enabled', label: 'Activar', type: 'toggle',
        help: 'Para juegos donde el auto se controla en el aire.' },
      { path: 'air.gyroMode', label: 'Por inclinacion', type: 'toggle', showIf: (s) => s.air.enabled },
      { path: 'air.cruise', label: 'Modo crucero', type: 'toggle', showIf: (s) => s.air.enabled },
    ],
  },
  {
    id: 'sticks',
    resets: ['sticks'],
    title: 'Joysticks',
    items: [
      { path: 'sticks.mode', label: 'Modo', type: 'select', options: [
        { value: 'floating', label: 'Flotante (centro donde toques)' },
        { value: 'fixed', label: 'Fijo (centro en el dibujo)' },
      ], help: 'Flotante es mas comodo con el pulgar: no hay que mirar la pantalla para acertarle al centro.' },
      { path: 'sticks.deadzone', label: 'Zona muerta', type: 'range',
        min: 0, max: 0.4, step: 0.01,
        help: 'Movimientos mas chicos que esto no cuentan. Subelo si el personaje camina solo.' },
      { path: 'sticks.saturation', label: 'Recorrido hasta el tope', type: 'range',
        min: 0.4, max: 1, step: 0.01,
        help: 'Cuanto hay que mover el dedo para llegar al maximo. Mas bajo = mas sensible.' },
      { path: 'sticks.linearity', label: 'Curva', type: 'range', min: 0, max: 100, step: 1,
        help: '50 = uno a uno. Menos = mas fino cerca del centro. Mas = reacciona antes.' },
      { path: 'sticks.snap', label: 'Solo 8 direcciones', type: 'toggle',
        help: 'Redondea el movimiento a recto y diagonal. Util en juegos de plataformas.' },
      { path: 'sticks.edgeHaptic', label: 'Vibrar al llegar al tope', type: 'toggle' },
    ],
  },
  {
    id: 'look',
    resets: ['look'],
    title: 'Camara',
    items: [
      { path: 'look.sensitivity', label: 'Sensibilidad', type: 'range', min: 0.2, max: 3, step: 0.05 },
      { path: 'look.acceleration', label: 'Aceleracion', type: 'range', min: 0, max: 2, step: 0.05,
        help: 'Un arrastre rapido gira mas que varios lentos del mismo recorrido: giras 180 grados de un gesto sin perder punteria fina.' },
      { path: 'look.gyroAim', label: 'Apuntado por giro', type: 'toggle',
        help: 'Mueve la camara inclinando el celular, como en Splatoon.' },
      { path: 'look.gyroAimButton', label: 'Cuando apuntar con el giro', type: 'select', options: [
        { value: 'always', label: 'Siempre' },
        { value: 'hold', label: 'Manteniendo el boton' },
        { value: 'toggle', label: 'Boton de encender / apagar' },
      ], showIf: (s) => s.look.gyroAim, help: 'El boton aparece en el modo mando.' },
      { path: 'look.gyroAimScale', label: 'Fuerza horizontal', type: 'range',
        min: 0.1, max: 2, step: 0.05, showIf: (s) => s.look.gyroAim },
      { path: 'look.gyroAimScaleY', label: 'Fuerza vertical', type: 'range',
        min: 0.1, max: 2, step: 0.05, showIf: (s) => s.look.gyroAim },
      { path: 'look.gyroDeadzone', label: 'Zona muerta contra temblores', type: 'range',
        min: 0, max: 15, step: 0.5, showIf: (s) => s.look.gyroAim },
      { path: 'look.invertY', label: 'Invertir eje Y', type: 'toggle' },
      { path: 'look.returnToCenter', label: 'Volver al centro', type: 'toggle' },
    ],
  },
  {
    id: 'buttons',
    resets: ['buttons'],
    title: 'Botones',
    items: [
      { path: 'buttons.pulseMs', label: 'Duracion minima', type: 'range',
        min: 20, max: 150, step: 5, unit: 'ms',
        help: 'Cuanto se mantiene pulsado un boton aunque sueltes antes. Los juegos leen el mando una vez por cuadro: por debajo de 33 ms un toque rapido puede pasar desapercibido en juegos a 30 fps.' },
      { path: 'buttons.gapMs', label: 'Separacion minima', type: 'range',
        min: 20, max: 150, step: 5, unit: 'ms',
        help: 'Cuanto se queda suelto antes de poder pulsarse otra vez. Sin esta pausa, dos toques seguidos se funden en una sola pulsacion larga. Bajalo si martilleas botones y quieres mas velocidad.' },
    ],
  },
  {
    id: 'haptics',
    resets: ['haptics'],
    title: 'Vibracion',
    items: [
      { path: 'haptics.enabled', label: 'Activar', type: 'toggle' },
      { path: 'haptics.strength', label: 'Intensidad', type: 'range',
        min: 0.2, max: 2, step: 0.05, showIf: (s) => s.haptics.enabled },
      { path: 'haptics.gameRumble', label: 'Vibracion del juego', type: 'toggle',
        showIf: (s) => s.haptics.enabled,
        help: 'Reenvia la vibracion que el juego le manda al mando virtual.' },
      { path: 'haptics.buttonFeedback', label: 'Al pulsar botones', type: 'toggle',
        showIf: (s) => s.haptics.enabled },
    ],
  },
  {
    id: 'visibility',
    resets: ['hidden'],
    title: 'Controles',
    items: [],          // se genera sola desde los controles que hay en pantalla
  },
  {
    id: 'display',
    resets: ['display', 'sendRate'],
    title: 'Pantalla y red',
    items: [
      { path: 'sendRate', label: 'Frecuencia de envio', type: 'range',
        min: 30, max: 250, step: 10, unit: ' Hz',
        help: '120 Hz esta bien para casi todo. Bajalo si tu WiFi es inestable.' },
      { path: 'display.uiScale', label: 'Tamanio de los controles', type: 'range',
        min: 0.6, max: 1.6, step: 0.05, help: 'Escala todos a la vez, sin perder la disposicion.' },
      { path: 'display.opacity', label: 'Opacidad', type: 'range', min: 0.3, max: 1, step: 0.05 },
      { path: 'display.showExtras', label: 'Mostrar botones extra', type: 'toggle',
        help: 'En volante: LB, RB, LT, RT, D-pad y C1-C6. En mando: pedales y C1-C6.' },
      { path: 'display.twoFingerCenter', label: 'Centrar con dos dedos', type: 'toggle',
        help: 'Manten dos dedos en una zona vacia para fijar el centro.' },
      { path: 'display.lockLayout', label: 'Bloquear disposicion', type: 'toggle',
        help: 'Desactiva el boton de editar, para no mover un control sin querer a media partida.' },
      { path: 'display.keepAwake', label: 'Mantener pantalla encendida', type: 'toggle' },
      { path: 'display.fullscreen', label: 'Pantalla completa', type: 'toggle' },
      { path: 'display.showHud', label: 'Mostrar barra superior', type: 'toggle' },
    ],
  },
];
