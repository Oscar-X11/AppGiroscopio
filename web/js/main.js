// Orquestador de la app del celular.
//
// Hay dos bucles separados a proposito:
//
//   * el bucle de **entrada** corre a `sendRate` Hz (120 por defecto) con
//     setInterval, calcula la fisica del volante y manda el paquete;
//   * el bucle de **dibujo** corre con requestAnimationFrame, a la frecuencia
//     de la pantalla.
//
// Separarlos importa: si el control fuera de la mano del dibujo, un celular con
// pantalla de 60 Hz mandaria como mucho 60 muestras por segundo, y ese techo se
// siente al contravolantear. Asi el volante responde a 120 Hz aunque la
// pantalla vaya a 60.

import { Connection, defaultWebSocketUrl, linkQuality } from './net.js';
import { Haptics } from './haptics.js';
import { LayoutEditor } from './layout.js';
import { Settings } from './settings.js';
import { SettingsPanel } from './settings-ui.js';
import { Sensors } from './sensors.js';
import { SteeringEngine, MODES } from './steering.js';
import { StateFrame, BUTTONS } from './protocol.js';
import { ButtonControl, LookPad, PedalControl, StickControl, WheelControl, clamp } from './controls.js';
import { PulseShaper } from './buttons.js';
import { pedalCurve, clamp11, gyroAimAxis } from './curves.js';
import { CalibrationWizard } from './wizard.js';

const $ = (id) => document.getElementById(id);

//: Aunque no cambie nada, se manda un paquete cada tanto para que el receptor
//: sepa que seguimos vivos (su watchdog suelta los controles a los 500 ms).
const KEEPALIVE_MS = 40;

//: Perfiles que traen su propia disposicion en el celular.
const GAME_LAYOUTS = ['truck', 'f1'];

class App {
  constructor() {
    this.settings = new Settings();
    this.sensors = new Sensors();
    this.steering = new SteeringEngine(this.settings, this.sensors);
    this.haptics = new Haptics(this.settings);
    this.connection = new Connection(defaultWebSocketUrl());
    this.frame = new StateFrame();

    this.buttons = new Map();
    // Los botones no van directos al frame: pasan por aqui, que convierte cada
    // toque en un pulso que el juego pueda ver. Ver web/js/buttons.js.
    this.pulsos = new PulseShaper(() => this.settings.buttons);
    this.pedals = {};
    this.sticks = {};
    this.air = 0;
    this.look = { x: 0, y: 0 };
    this.pedalButtons = { throttle: false, brake: false };
    this.aimHeld = false;
    this.aimOn = false;
    this._link = { at: 0, sent: 0, skipped: 0, badSince: 0, warnedAt: -Infinity, quality: 'good' };

    this.started = false;
    this.wakeLock = null;
    this._lastTick = performance.now();
    this._lastSignature = '';
    this._lastSentAt = 0;
    this._inputTimer = null;

    this.layout = new LayoutEditor($('playfield'), { onToast: (m) => this.toast(m) });
  }

  // ── arranque ──────────────────────────────────────────────────────────
  init() {
    this.layout.captureDefaults();
    this._showLayout(this.settings.layout);

    this._buildControls();
    this._buildHud();
    this._buildSettings();
    this._wireConnection();
    this._wireLifecycle();

    this._checkEnvironment();
    $('gate-start').addEventListener('click', () => this.start());
    this._renderLoop();
  }

  /**
   * Sin contexto seguro el navegador no entrega los sensores, y sin sensores
   * la mitad de los modos no existen. Vale la pena decirlo antes de que el
   * usuario descubra que "el giroscopio no funciona".
   */
  _checkEnvironment() {
    const status = $('gate-status');
    const error = $('gate-error');

    if (!window.isSecureContext) {
      status.textContent = 'Conexion no segura';
      status.classList.add('bad');
      error.hidden = false;
      error.innerHTML =
        'Esta pagina se abrio por <b>http</b>. Los navegadores solo dan acceso ' +
        'al giroscopio en <b>https</b>.<br><br>Abre la direccion <b>https://</b> ' +
        'que muestra el receptor en la PC y acepta el aviso de certificado. ' +
        'El modo volante en pantalla si funciona asi, pero los modos de ' +
        'inclinacion no.';
    } else {
      status.textContent = `Receptor en ${location.host}`;
      status.classList.add('ok');
    }
  }

  async start() {
    if (this.started) return;
    this.started = true;

    if (Sensors.needsPermission()) {
      const granted = await this.sensors.requestPermission();
      if (!granted) {
        this.toast('Sin permiso de sensores: solo funciona el volante en pantalla');
      }
    }
    this.sensors.start();

    if (this.settings.display.fullscreen) await this._enterFullscreen();
    await this._lockOrientation();
    // El centro se fija con la pantalla ya en horizontal, no antes de girar.
    setTimeout(() => this.steering.calibrate(), 600);
    await this._acquireWakeLock();

    $('gate').hidden = true;
    this.connection.connect();
    this._startInputLoop();
    this.haptics.play('connect');
    this._watchSensors();
  }

  /**
   * Si los sensores no dan senal, decirlo. Antes la app se quedaba muda y el
   * volante simplemente no reaccionaba, que es lo peor de los dos mundos:
   * parece que la app esta rota cuando en realidad el navegador esta
   * bloqueando el sensor (Brave y Chrome con "sensores de movimiento"
   * desactivado son los casos comunes).
   */
  _watchSensors() {
    setTimeout(() => {
      if (this.sensors.available) return;
      const necesita = this.settings.steering.mode !== MODES.WHEEL;
      if (this.sensors.emptyEvents > 0) {
        this.toast('El navegador manda los sensores vacios. Abre /diag.html para ver por que', 6000);
      } else if (necesita) {
        this.toast('No llegan datos del sensor. Abre /diag.html en este celular', 6000);
      }
    }, 3000);
  }

  async _enterFullscreen() {
    try {
      await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
    } catch { /* iOS no lo permite; no es grave */ }
  }

  async _lockOrientation() {
    try {
      await screen.orientation.lock('landscape');
    } catch { /* solo funciona en pantalla completa y en algunos navegadores */ }
  }

  /** Sin wake lock la pantalla se apaga a media carrera y se corta todo. */
  async _acquireWakeLock() {
    if (!this.settings.display.keepAwake || !('wakeLock' in navigator)) return;
    try {
      this.wakeLock = await navigator.wakeLock.request('screen');
      this.wakeLock.addEventListener('release', () => { this.wakeLock = null; });
    } catch { /* puede fallar con bateria baja */ }
  }

  // ── controles ─────────────────────────────────────────────────────────
  _buildControls() {
    this.wheel = new WheelControl($('wheel'), this.steering, {
      onLimit: () => this.haptics.play('limit'),
    });

    this.pedals.throttle = new PedalControl($('pedal-throttle'), this.settings);
    this.pedals.brake = new PedalControl($('pedal-brake'), this.settings);

    const alTope = () => {
      if (this.settings.sticks.edgeHaptic) this.haptics.play('limit');
    };
    this.sticks.left = new StickControl($('stick-left'), this.settings, { onEdge: alTope });
    this.sticks.right = new StickControl($('stick-right'), this.settings, { onEdge: alTope });

    this.lookpad = new LookPad($('lookpad'), this.settings, {
      onChange: (x, y) => { this.look.x = x; this.look.y = y; },
    });

    // Botones que empujan un pedal al 100% (los LT/RT del modo volante).
    // Se resuelven contra el mismo valor que el deslizador, quedandose con el
    // mayor, asi que dedo y boton pueden convivir sin pisarse.
    for (const el of document.querySelectorAll('[data-pedal]')) {
      const pedal = el.dataset.pedal;
      if (!(pedal in this.pedalButtons)) continue;
      new ButtonControl(el, pedal, {
        onPress: () => { this.pedalButtons[pedal] = true; this._feedback(); },
        onRelease: () => { this.pedalButtons[pedal] = false; },
      });
    }

    for (const el of document.querySelectorAll('[data-btn]')) {
      const name = el.dataset.btn;
      if (!BUTTONS.includes(name)) continue;
      // Un mismo boton logico puede estar en varias disposiciones.
      this.buttons.set(el, new ButtonControl(el, name, {
        onPress: (n) => this._onButton(n, true),
        onRelease: (n) => this._onButton(n, false),
      }));
    }

    for (const el of document.querySelectorAll('[data-action="calibrate"]')) {
      el.addEventListener('pointerdown', (event) => {
        event.preventDefault();
        if (!this.layout.editing) this._calibrate();
      });
    }

    this._buildAim();
    this._buildTwoFingerCenter();

    this.wizard = new CalibrationWizard($('wizard'), {
      onStart: () => this._releaseAll(),
      onFinish: (value) => {
        const game = this.steering.game;
        this.settings.set(game ? `gameOffsets.${game}` : 'steering.centerOffset', value);
        this.toast(`Offset de centro guardado: ${value.toFixed(2)}`);
      },
    });

    this._applyAirVisibility();
    this._applyAppearance();
  }

  /** Boton que activa el apuntado por giro, manteniendolo o alternando. */
  _buildAim() {
    const button = document.querySelector('[data-action="aim"]');
    const paint = () => button.classList.toggle('on', this.aimHeld || this.aimOn);
    button.addEventListener('pointerdown', (event) => {
      event.preventDefault();
      if (this.layout.editing) return;
      if (this.settings.look.gyroAimButton === 'toggle') this.aimOn = !this.aimOn;
      else {
        this.aimHeld = true;
        button.setPointerCapture(event.pointerId);
      }
      this._feedback();
      paint();
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      button.addEventListener(type, () => { this.aimHeld = false; paint(); });
    }
  }

  get aimActive() {
    switch (this.settings.look.gyroAimButton) {
      case 'hold': return this.aimHeld;
      case 'toggle': return this.aimOn;
      default: return true;
    }
  }

  /** Dos dedos quietos en una zona vacia fijan el centro (si esta activado). */
  _buildTwoFingerCenter() {
    const field = $('playfield');
    const fingers = new Set();
    let timer = null;
    field.addEventListener('pointerdown', (event) => {
      if (event.target !== field || this.layout.editing) return;
      if (!this.settings.display.twoFingerCenter) return;
      fingers.add(event.pointerId);
      clearTimeout(timer);
      if (fingers.size === 2) timer = setTimeout(() => this._calibrate(), 450);
    });
    const lift = (event) => {
      if (fingers.delete(event.pointerId)) clearTimeout(timer);
    };
    window.addEventListener('pointerup', lift);
    window.addEventListener('pointercancel', lift);
  }

  /** Escala, opacidad y controles ocultos: todo lo visual de una pasada. */
  _applyAppearance() {
    const d = this.settings.display;
    document.body.style.setProperty('--ui-scale', String(d.uiScale));
    document.body.style.setProperty('--ui-opacity', String(d.opacity));
    $('btn-edit').disabled = d.lockLayout;
    $('btn-edit').classList.toggle('is-locked', d.lockLayout);

    document.body.classList.toggle('show-extras', d.showExtras);
    const look = this.settings.look;
    document.body.classList.toggle('aim-button', look.gyroAim && look.gyroAimButton !== 'always');

    const ocultos = new Set(this.settings.hidden);
    for (const el of document.querySelectorAll('.ctl')) {
      el.classList.toggle('is-off', ocultos.has(el.dataset.ctl));
    }
  }

  /**
   * Que entrada logica manda cada control en pantalla. Con esto y el perfil
   * activo se puede decirle al usuario a que llega cada boton dentro del
   * juego, en vez de solo como se llama.
   */
  static controlGuide() {
    return {
      wheel: { inputs: ['steering'] },
      'stick-left': { inputs: ['stick_x', 'stick_y'] },
      'stick-right': { inputs: ['look_x', 'look_y'] },
      lookpad: { inputs: ['look_x', 'look_y'] },
      'pedal-brake': { inputs: ['brake'] },
      'pedal-throttle': { inputs: ['throttle'] },
      dpad: { inputs: ['dpad_up', 'dpad_down', 'dpad_left', 'dpad_right'] },
      'btn-a': { inputs: ['a'] },
      'btn-b': { inputs: ['b'] },
      'btn-x': { inputs: ['x'] },
      'btn-y': { inputs: ['y'] },
      l3: { inputs: ['l3'] },
      r3: { inputs: ['r3'] },
      lb: { inputs: ['lb'] },
      rb: { inputs: ['rb'] },
      lt: { note: 'Lleva el pedal de freno al 100%' },
      rt: { note: 'Lleva el pedal de acelerador al 100%' },
      car: { inputs: ['handbrake', 'horn', 'camera'] },
      shift: { inputs: ['shift_up', 'shift_down'] },
      air: { inputs: ['air_up', 'air_down'] },
      custom: { inputs: ['custom1', 'custom2', 'custom3', 'custom4', 'custom5', 'custom6'] },
      'truck-left': { inputs: ['custom1'] },
      'truck-right': { inputs: ['custom2'] },
      'truck-center': { note: 'Fija el centro del giroscopio' },
      'truck-luces': { inputs: ['custom5'] },
      'truck-altas': { inputs: ['x'] },
      'truck-emergencia': { inputs: ['custom3'] },
      'truck-freno-motor': { inputs: ['custom4'] },
      'truck-limpia': { inputs: ['custom6'] },
      'truck-camara': { inputs: ['camera'] },
      'truck-ret-menos': { inputs: ['shift_down'] },
      'truck-ret-mas': { inputs: ['shift_up'] },
      'truck-motor': { inputs: ['b'] },
      'truck-claxon': { inputs: ['horn'] },
      'truck-crucero': { inputs: ['a'] },
      'truck-freno-mano': { inputs: ['handbrake'] },
      'f1-down': { inputs: ['shift_down'] },
      'f1-up': { inputs: ['shift_up'] },
      'f1-center': { note: 'Fija el centro del giroscopio' },
      'f1-drs': { inputs: ['custom1'] },
      'f1-ers': { inputs: ['custom2'] },
      'f1-boxes': { inputs: ['custom3'] },
      'f1-mfd': { inputs: ['custom4'] },
      'f1-camara': { inputs: ['camera'] },
      'f1-arriba': { inputs: ['dpad_up'] },
      'f1-abajo': { inputs: ['dpad_down'] },
      'f1-izq': { inputs: ['dpad_left'] },
      'f1-der': { inputs: ['dpad_right'] },
      'f1-pausa': { inputs: ['start'] },
      system: { inputs: ['back', 'start', 'guide'] },
      recenter: { note: 'Fija el centro del giroscopio' },
      aim: { note: 'Activa el apuntado por giro' },
    };
  }

  /** Nombre legible de cada control, para la lista de "Controles". */
  static controlLabels() {
    return {
      wheel: 'Volante', 'stick-left': 'Joystick izquierdo', 'stick-right': 'Joystick derecho',
      lookpad: 'Area de camara', 'pedal-brake': 'Pedal de freno',
      'pedal-throttle': 'Pedal de acelerador', dpad: 'D-pad',
      'btn-a': 'Boton A', 'btn-b': 'Boton B', 'btn-x': 'Boton X', 'btn-y': 'Boton Y',
      l3: 'L3', r3: 'R3', lb: 'LB', rb: 'RB', lt: 'LT', rt: 'RT',
      car: 'Freno de mano / claxon / camara', shift: 'Paletas de cambio',
      air: 'Controles de aire', custom: 'Botones personalizados',
      system: 'Start / Back / Guide',
      recenter: 'Centrar',
      aim: 'Apuntar con giroscopio',
      'truck-left': 'Direccional izquierda',
      'truck-right': 'Direccional derecha',
      'truck-center': 'Centrar',
      'truck-luces': 'Luces',
      'truck-altas': 'Luces altas',
      'truck-emergencia': 'Emergencia',
      'truck-freno-motor': 'Freno motor',
      'truck-limpia': 'Limpiabrisas',
      'truck-camara': 'Cámara',
      'truck-ret-menos': 'Retardador −',
      'truck-ret-mas': 'Retardador +',
      'truck-motor': 'Motor',
      'truck-claxon': 'Claxon',
      'truck-crucero': 'Crucero',
      'truck-freno-mano': 'Freno de mano',
      'f1-down': 'Bajar cambio',
      'f1-up': 'Subir cambio',
      'f1-center': 'Centrar',
      'f1-drs': 'DRS',
      'f1-ers': 'ERS',
      'f1-boxes': 'Boxes',
      'f1-mfd': 'MFD',
      'f1-camara': 'Cámara',
      'f1-arriba': '▲',
      'f1-abajo': '▼',
      'f1-izq': '◀',
      'f1-der': '▶',
      'f1-pausa': 'Pausa',
    };
  }

  _onButton(name, pressed) {
    if (this.layout.editing) return;
    if (pressed) this.pulsos.press(name, performance.now());
    else this.pulsos.release(name);

    if (pressed && this.settings.haptics.buttonFeedback) {
      this.haptics.play(name === 'shift_up' || name === 'shift_down' ? 'shift' : 'press');
    }

    // Los controles de aire tambien alimentan el eje analogico, para los
    // juegos que esperan un valor continuo en vez de dos botones.
    if (name === 'air_up' || name === 'air_down') {
      const direction = name === 'air_up' ? 1 : -1;
      if (pressed) this.air = direction;
      else if (!this.settings.air.cruise) this.air = 0;
    }
  }

  _applyAirVisibility() {
    const holder = document.querySelector('[data-ctl="air"]');
    if (holder) holder.hidden = !this.settings.air.enabled;
  }

  // ── barra superior ────────────────────────────────────────────────────
  _buildHud() {
    const plegar = (cerrar) => {
      $('hud').classList.toggle('collapsed', cerrar);
      $('btn-hud').setAttribute('aria-expanded', String(!cerrar));
      $('btn-hud').textContent = cerrar ? '☰' : '✕';
    };
    $('btn-hud').addEventListener('click', () => plegar(!$('hud').classList.contains('collapsed')));
    // Se cierra solo al tocar una accion, para no tapar el juego.
    for (const id of ['btn-layout', 'btn-calibrate', 'btn-edit', 'btn-settings']) {
      $(id).addEventListener('click', () => plegar(true));
    }
    $('btn-settings').addEventListener('click', () => this._toggleSettings());
    $('settings-close').addEventListener('click', () => this._toggleSettings(false));

    $('btn-calibrate').addEventListener('click', () => this._calibrate());

    $('btn-layout').addEventListener('click', () => {
      // Desde un modo por juego, este boton vuelve a la disposicion normal.
      const enJuego = GAME_LAYOUTS.includes(this.layout.mode);
      const next = enJuego ? this.settings.layout
        : this.settings.layout === 'gamepad' ? 'wheel' : 'gamepad';
      this.settings.set('layout', next);
      this.steering.game = null;
      this._showLayout(next);
      this._releaseAll();
      this.toast(next === 'gamepad' ? 'Modo mando' : 'Modo volante');
    });

    $('btn-edit').addEventListener('click', () => this._toggleEditor());
    $('edit-done').addEventListener('click', () => this._toggleEditor(false));
    $('edit-reset').addEventListener('click', () => this.layout.reset());
    $('edit-scale').addEventListener('input', (e) => {
      this.layout.scaleSelected(parseFloat(e.target.value));
    });
    $('edit-side').addEventListener('click', () => {
      $('edit-bar').classList.toggle('at-bottom');
    });

    const modeSelect = $('mode-select');
    modeSelect.value = this.settings.steering.mode;
    modeSelect.addEventListener('change', () => {
      this.settings.set('steering.mode', modeSelect.value);
      this.steering.calibrate();
      this.panel?.render();
      this.toast(`Direccion: ${modeSelect.selectedOptions[0].textContent}`);
    });

    $('profile-select').addEventListener('change', (e) => {
      this.connection.sendJSON({ type: 'selectProfile', id: e.target.value });
    });

    document.body.classList.toggle('hud-hidden', !this.settings.display.showHud);
  }

  _calibrate() {
    this.steering.calibrate();
    this.haptics.play('tap');
    this.toast('Centro fijado en la posicion actual');
  }

  _showLayout(name) {
    for (const mode of ['wheel', 'gamepad', ...GAME_LAYOUTS]) {
      document.body.classList.toggle(`layout-${mode}`, mode === name);
    }
    this.layout.setMode(name);
  }

  /** Disposicion que pide el perfil activo (camion, F1 o la normal). */
  _followProfile(id) {
    const game = GAME_LAYOUTS.includes(id) ? id : null;
    if (game === this.steering.game) return;
    this.steering.game = game;
    this._releaseAll();
    this._showLayout(game ?? this.settings.layout);
    $('mode-select').value = this.steering.mode;
    this.steering.calibrate();
    if (game) this.toast('Sosten el celular como volante y toca Centrar', 4000);
  }

  _toggleSettings(force) {
    const panel = $('settings');
    const open = force ?? panel.hidden;
    panel.hidden = !open;
    $('btn-settings').classList.toggle('on', open);
    if (open) {
      this._releaseAll();
      this.panel.render();
    }
  }

  _toggleEditor(force) {
    if (this.settings.display.lockLayout && !this.layout.editing) {
      this.toast('La disposicion esta bloqueada (Ajustes -> Pantalla y red)');
      return;
    }
    const on = force ?? !this.layout.editing;
    $('edit-bar').hidden = !on;
    $('btn-edit').classList.toggle('on', on);
    if (on) {
      this._releaseAll();
      this.layout.start();
    } else {
      this.layout.stop();
    }
  }

  _buildSettings() {
    this.panel = new SettingsPanel({
      settings: this.settings,
      connection: this.connection,
      root: $('settings-body'),
      tabsRoot: $('settings-tabs'),
      controlLabels: App.controlLabels(),
      controlGuide: App.controlGuide(),
      layout: this.layout,
      onWizard: () => { this._toggleSettings(false); this.wizard.open(); },
      onChange: (path) => this._onSettingChange(path),
    });
    $('settings-version').textContent = `protocolo v1 · ${location.host}`;
    $('btn-reset').addEventListener('click', () => {
      this.settings.reset();
      this._applyAppearance();
      this.panel.render();
      this.toast('Ajustes restablecidos');
    });
  }

  _onSettingChange(path) {
    if (path === 'sendRate') this._startInputLoop();
    if (path === 'air.enabled') this._applyAirVisibility();
    if (path.startsWith('display.') || path.startsWith('look.gyroAim') || path === 'hidden') {
      this.aimOn = false;
      this._applyAppearance();
    }
    if (path === 'display.showHud') {
      document.body.classList.toggle('hud-hidden', !this.settings.display.showHud);
    }
    if (path === 'display.keepAwake') {
      if (this.settings.display.keepAwake) this._acquireWakeLock();
      else this.wakeLock?.release();
    }
    if (path === 'steering.mode') $('mode-select').value = this.settings.steering.mode;
    if (path.startsWith('haptics') && !this.settings.haptics.enabled) this.haptics.stopRumble();
    $('calibration').hidden = !this.settings.steering.calibrationHud;
  }

  // ── conexion ──────────────────────────────────────────────────────────
  _wireConnection() {
    const chip = $('hud-conn');

    this.connection.addEventListener('state', (event) => {
      const state = event.detail;
      chip.className = `hud-chip state-${state}`;
      if (state === 'open') {
        this.haptics.play('connect');
      } else if (state === 'closed') {
        this.wizard.cancel();
        this.haptics.stopRumble();
        this._releaseAll();
        $('hud-rtt').textContent = '--';
      }
      this._renderOffline(state);
    });

    this.connection.addEventListener('message', (event) => {
      const msg = event.detail;
      if (msg.type === 'hello') {
        $('hud-pc').textContent = msg.pcName ?? '';
        // Con varios celulares conectados, saber cual eres es lo primero.
        const jugador = $('hud-player');
        jugador.hidden = !msg.multiController;
        jugador.textContent = `J${msg.player ?? '?'}`;
        this._fillProfiles(msg.profiles, msg.profile?.id);
        this._followProfile(msg.profile?.id);
        if (msg.backend === 'dummy') {
          this.toast('El receptor no tiene driver de mando: los juegos no lo veran');
        }
      } else if (msg.type === 'profile') {
        $('profile-select').value = msg.profile.id;
        this._followProfile(msg.profile.id);
        // La guia muestra a que llega cada control con el perfil activo, asi
        // que si cambia el perfil hay que repintarla.
        if (!$('settings').hidden) this.panel?.render();
      } else if (msg.type === 'error') {
        this.toast(msg.message ?? 'Error del receptor');
      }
    });

    this.connection.addEventListener('rumble', (event) => {
      this.haptics.setRumble(event.detail.large, event.detail.small);
    });
  }

  /**
   * Aviso de conexion caida.
   *
   * Solo aparece una vez que ya se estaba jugando: durante el primer intento
   * de conexion seria ruido, porque todavia no hay nada que perder.
   */
  _renderOffline(state) {
    const box = $('offline');
    if (!this.started || state === 'open' || state === 'idle') {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    const rechazo = {
      unauthorized: 'Escanea el codigo QR que muestra la PC',
      busy: 'Otro celular esta usando el mando',
    }[this.connection.rejected];
    $('offline-detail').textContent = rechazo ?? (state === 'connecting'
      ? 'Reconectando…'
      : 'Revisa que el receptor siga abierto en la PC y que sigas en la misma WiFi');
  }

  _fillProfiles(profiles, activeId) {
    const select = $('profile-select');
    select.textContent = '';
    for (const profile of profiles ?? []) {
      const option = document.createElement('option');
      option.value = profile.id;
      option.textContent = profile.name;
      select.append(option);
    }
    if (activeId) select.value = activeId;
  }

  _wireLifecycle() {
    // Si la app pasa a segundo plano, todo se suelta. Un boton pegado en un
    // juego es lo peor que puede pasar.
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) {
        this.wizard.cancel();
        this._releaseAll();
        this.haptics.stopRumble();
      } else if (this.started) {
        this._acquireWakeLock();
      }
    });

    window.addEventListener('blur', () => this._releaseAll());
    window.addEventListener('resize', () => this.layout.apply());

    // El service worker solo sirve para poder instalar la app en la pantalla
    // de inicio. Con un certificado autofirmado los navegadores se niegan a
    // registrarlo y escriben un error en la consola; es esperado y no afecta
    // al control, que va por WebSocket.
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('sw.js').catch(() => {});
    }
  }

  _releaseAll() {
    for (const button of this.buttons.values()) button.release();
    this.pulsos.releaseAll();
    this.frame.clearButtons();
    this.pedals.throttle?.reset();
    this.pedals.brake?.reset();
    this.pedalButtons.throttle = false;
    this.pedalButtons.brake = false;
    this.sticks.left?.reset();
    this.sticks.right?.reset();
    this.look.x = 0;
    this.look.y = 0;
    this.aimHeld = false;
    if (!this.settings.air.cruise) this.air = 0;
  }

  // ── bucle de entrada ──────────────────────────────────────────────────
  _startInputLoop() {
    clearInterval(this._inputTimer);
    const period = 1000 / clamp(this.settings.sendRate, 30, 250);
    this._lastTick = performance.now();
    this._inputTimer = setInterval(() => this._tick(), period);
  }

  _tick() {
    const now = performance.now();
    const dt = Math.min(0.05, (now - this._lastTick) / 1000);
    this._lastTick = now;

    // Primero los botones, para que el aire —que escribe sus bits mas abajo a
    // partir del angulo del celular— siga mandando sobre los suyos.
    this.pulsos.apply(this.frame, now);

    this.steering.update(dt);
    this.lookpad.update(dt);
    this._updateAir(dt);

    const frame = this.frame;
    const s = this.settings;

    frame.steering = this.steering.output;

    frame.throttle = pedalCurve(this._pedalValue('throttle'), {
      linearity: s.pedals.throttleLinearity,
      deadzone: s.pedals.deadzone,
      offset: s.pedals.offset,
      maxOutput: s.pedals.maxOutput,
    });
    frame.brake = pedalCurve(this._pedalValue('brake'), {
      linearity: s.pedals.brakeLinearity,
      deadzone: s.pedals.deadzone,
      offset: s.pedals.offset,
      maxOutput: s.pedals.maxOutput,
    });

    frame.stickX = this.sticks.left.x;
    frame.stickY = this.sticks.left.y;

    let lookX = this.look.x + this.sticks.right.x;
    let lookY = this.look.y + this.sticks.right.y;

    if (s.look.gyroAim && this.aimActive && this.sensors.healthy) {
      // El giro aporta velocidad, no posicion: se suma al valor del dedo para
      // afinar la punteria sin dejar de poder arrastrar.
      const dz = s.look.gyroDeadzone;
      lookX += gyroAimAxis(-this.sensors.rate('z'), dz, s.look.gyroAimScale);
      lookY += gyroAimAxis(this.sensors.rate('x'), dz, s.look.gyroAimScaleY);
    }
    if (s.look.invertY) lookY = -lookY;

    frame.lookX = clamp11(lookX * s.look.sensitivity);
    frame.lookY = clamp11(lookY * s.look.sensitivity);
    frame.air = this.air;

    // Durante la calibracion la direccion la mueve el asistente, sin curvas.
    if (this.wizard.active) {
      frame.steering = this.wizard.value;
      frame.throttle = 0;
      frame.brake = 0;
    }

    this._send(now);
  }

  /** Recorrido del pedal: gana el mayor entre el deslizador y su boton. */
  _pedalValue(name) {
    return Math.max(this.pedals[name].value, this.pedalButtons[name] ? 1 : 0);
  }

  _feedback() {
    if (this.settings.haptics.buttonFeedback) this.haptics.play('press');
  }

  _updateAir(dt) {
    const s = this.settings.air;
    if (!s.enabled) { this.air = 0; return; }
    if (s.gyroMode && this.sensors.healthy) {
      // Se usa el eje X (inclinar adelante/atras) para no chocar con la
      // direccion, que va por el eje Z.
      const angle = this.sensors.angle('x');
      this.air = clamp11(angle / Math.max(5, this.settings.steering.maxTilt));
      this.frame.setButton('air_up', this.air > 0.5);
      this.frame.setButton('air_down', this.air < -0.5);
    }
  }

  /**
   * Manda el frame. Si nada cambio desde el ultimo envio y el keepalive todavia
   * no vence, se salta: en reposo la app deja de gastar radio y bateria sin
   * que el receptor llegue a pensar que se corto.
   */
  _send(now) {
    const signature = this.frame.signature();
    const stale = now - this._lastSentAt >= KEEPALIVE_MS;
    if (signature === this._lastSignature && !stale) return;
    if (!this.connection.canSend) return;

    if (this.connection.sendState(this.frame.encode(this.connection.now()))) {
      this._lastSignature = signature;
      this._lastSentAt = now;
    }
  }

  // ── bucle de dibujo ───────────────────────────────────────────────────
  _renderLoop() {
    const draw = () => {
      requestAnimationFrame(draw);
      if (!this.started) return;

      this.wheel.render();
      this._renderHud();
      if (this.settings.steering.calibrationHud) this._renderCalibration();
    };
    requestAnimationFrame(draw);
  }

  _renderHud() {
    // El panel de ajustes muestra la frecuencia del sensor aunque la barra
    // superior este oculta, asi que esto va antes de la salida temprana.
    if (this.panel) this.panel.sensorRate = this.sensors.sampleRate;
    if (!this.settings.display.showHud) return;

    const stats = this.connection.stats();
    const open = stats.state === 'open';
    const link = this._judgeLink(stats);
    const label = { good: 'Buena', fair: 'Regular', bad: 'Mala' }[link];
    $('hud-rtt').textContent = open ? `${stats.rtt} ms · ${label}` : '--';
    $('hud-conn').classList.toggle('q-fair', open && link === 'fair');
    $('hud-conn').classList.toggle('q-bad', open && link === 'bad');
  }

  /** Evalua el enlace una vez por segundo y avisa si lleva un rato mal. */
  _judgeLink(stats) {
    const link = this._link;
    const now = performance.now();
    if (stats.state !== 'open') {
      link.badSince = 0;
      return (link.quality = 'good');
    }
    if (now - link.at < 1000) return link.quality;
    const sent = stats.sent - link.sent;
    const skipped = stats.skipped - link.skipped;
    Object.assign(link, { at: now, sent: stats.sent, skipped: stats.skipped });
    link.quality = linkQuality({
      rtt: stats.rtt,
      jitter: stats.jitter,
      skipRatio: skipped > 0 ? skipped / (sent + skipped) : 0,
    });

    if (link.quality !== 'bad') link.badSince = 0;
    else if (!link.badSince) link.badSince = now;
    else if (now - link.badSince > 5000 && now - link.warnedAt > 60000) {
      link.warnedAt = now;
      this.toast('Conexion inestable: prueba la red de 5 GHz o acercate al router', 5000);
    }
    return link.quality;
  }

  _renderCalibration() {
    const box = $('calibration');
    if (box.hidden) box.hidden = false;
    const out = this.steering.output;
    $('cal-steer').textContent = out.toFixed(3);
    $('cal-angle').textContent = `${this.steering.angle.toFixed(1)}° / ${this.steering.maxAngle}°`;
    $('cal-pedals').textContent = `${this.frame.throttle.toFixed(2)} / ${this.frame.brake.toFixed(2)}`;
    $('cal-sensor').textContent = this._sensorLabel();

    const fill = $('cal-fill');
    const half = Math.abs(out) * 50;
    fill.style.left = out >= 0 ? '50%' : `${50 - half}%`;
    fill.style.width = `${half}%`;
  }

  /** Texto del estado del sensor en la lectura de calibracion. */
  _sensorLabel() {
    if (this.sensors.healthy) {
      const hz = `${Math.round(this.sensors.sampleRate)} Hz`;
      return this.sensors.usingOrientationFallback ? `${hz} (respaldo)` : hz;
    }
    // Distinguir "el navegador no manda nada" de "manda eventos vacios" es lo
    // que separa un problema de permisos de uno de bloqueo del sensor.
    if (this.sensors.emptyEvents > 0) return 'vacio · ver /diag.html';
    if (this.steering.mode === MODES.WHEEL) return 'no se usa';
    return 'sin datos · ver /diag.html';
  }

  // ── avisos ────────────────────────────────────────────────────────────
  toast(message, ms = 2200) {
    const el = $('toast');
    el.textContent = message;
    el.hidden = false;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }
}

const app = new App();
app.init();
window.appGiroscopio = app; // util para depurar desde la consola remota
