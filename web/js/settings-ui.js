// Panel de ajustes generado a partir de SETTINGS_SCHEMA.
//
// La ventaja de generarlo en vez de escribirlo a mano en el HTML es que los
// campos con `showIf` aparecen y desaparecen solos: si cambias de modo de
// direccion, la lista se reconstruye y solo quedan los ajustes que aplican a
// ese modo.

import { SETTINGS_SCHEMA } from './settings.js';

export class SettingsPanel {
  constructor({ settings, connection, root, tabsRoot, controlLabels, onChange }) {
    this.settings = settings;
    this.connection = connection;
    this.root = root;
    this.tabsRoot = tabsRoot;
    this.controlLabels = controlLabels ?? {};
    this.onChange = onChange;
    this.activeTab = SETTINGS_SCHEMA[0].id;
    this._statsTimer = null;
    this._renderTabs();
  }

  _renderTabs() {
    this.tabsRoot.textContent = '';
    const tabs = [...SETTINGS_SCHEMA, { id: 'stats', title: 'Conexion' }];
    for (const section of tabs) {
      const btn = document.createElement('button');
      btn.className = 'settings-tab' + (section.id === this.activeTab ? ' on' : '');
      btn.textContent = section.title;
      btn.addEventListener('click', () => {
        this.activeTab = section.id;
        this._renderTabs();
        this.render();
      });
      this.tabsRoot.append(btn);
    }
  }

  render() {
    this.root.textContent = '';
    clearInterval(this._statsTimer);
    this._statsTimer = null;

    if (this.activeTab === 'stats') {
      this._renderStats();
      return;
    }
    if (this.activeTab === 'visibility') {
      this._renderVisibility();
      return;
    }

    const section = SETTINGS_SCHEMA.find((s) => s.id === this.activeTab);
    if (!section) return;
    if (section.id === 'sticks') this.root.append(this._extraSticks());

    for (const item of section.items) {
      if (item.showIf && !item.showIf(this.settings)) continue;
      this.root.append(this._renderField(item));
    }

    if (section.id === 'steering') this.root.append(this._extraSteering());
    if (section.id === 'haptics') this.root.append(this._extraHaptics());
  }

  _renderField(item) {
    const field = document.createElement('div');
    field.className = 'field';

    const head = document.createElement('div');
    head.className = 'field-head';
    const label = document.createElement('span');
    label.className = 'field-label';
    label.textContent = item.label;
    head.append(label);

    const current = this.settings.get(item.path);

    if (item.type === 'toggle') {
      const sw = document.createElement('button');
      sw.className = 'switch' + (current ? ' on' : '');
      sw.setAttribute('role', 'switch');
      sw.setAttribute('aria-checked', String(!!current));
      sw.addEventListener('click', () => {
        const next = !this.settings.get(item.path);
        sw.classList.toggle('on', next);
        sw.setAttribute('aria-checked', String(next));
        this._commit(item.path, next);
      });
      head.append(sw);
      field.append(head);

    } else if (item.type === 'select') {
      field.append(head);
      const select = document.createElement('select');
      select.className = 'field-select';
      for (const option of item.options) {
        const el = document.createElement('option');
        el.value = option.value;
        el.textContent = option.label;
        if (option.value === current) el.selected = true;
        select.append(el);
      }
      select.addEventListener('change', () => this._commit(item.path, select.value));
      field.append(select);

    } else if (item.type === 'range') {
      const value = document.createElement('span');
      value.className = 'field-value';
      const format = (v) => `${item.step < 1 ? Number(v).toFixed(2) : Math.round(v)}${item.unit || ''}`;
      value.textContent = format(current);
      head.append(value);
      field.append(head);

      const range = document.createElement('input');
      range.type = 'range';
      range.min = item.min;
      range.max = item.max;
      range.step = item.step;
      range.value = current;
      // `input` se dispara en cada movimiento: el ajuste se siente en vivo.
      range.addEventListener('input', () => {
        const next = parseFloat(range.value);
        value.textContent = format(next);
        this._commit(item.path, next, { silent: true });
      });
      range.addEventListener('change', () => this.onChange?.(item.path));
      field.append(range);
    }

    if (item.help) {
      const help = document.createElement('p');
      help.className = 'field-help';
      help.textContent = item.help;
      field.append(help);
    }
    return field;
  }

  _commit(path, value, { silent = false } = {}) {
    this.settings.set(path, value);
    if (!silent) {
      this.onChange?.(path);
      // Un cambio puede hacer aparecer o desaparecer otros campos.
      if (path.endsWith('.mode') || path.endsWith('dynamicSmoothing') ||
          path.endsWith('gyroAim') || path.endsWith('enabled')) {
        this.render();
      }
    }
  }

  _extraSteering() {
    const wrap = document.createElement('div');
    wrap.className = 'field';
    const help = document.createElement('p');
    help.className = 'field-help';
    help.innerHTML =
      '<b>Como calibrar el offset de centro:</b> activa Modo calibracion, ' +
      'pon el offset en 0 y gira muy despacio. El valor en el que el auto ' +
      'empieza a moverse dentro del juego es el offset que necesitas.';
    wrap.append(help);
    return wrap;
  }

  _extraSticks() {
    const wrap = document.createElement('div');
    wrap.className = 'field';
    const help = document.createElement('p');
    help.className = 'field-help';
    help.innerHTML =
      '<b>Por donde empezar:</b> si el personaje se mueve solo, sube la zona ' +
      'muerta. Si se siente lento de reaccion, baja el recorrido hasta el tope. ' +
      'Si cuesta caminar despacio, baja la curva hacia 30.';
    wrap.append(help);
    return wrap;
  }

  _extraHaptics() {
    const wrap = document.createElement('div');
    wrap.className = 'field';
    const help = document.createElement('p');
    help.className = 'field-help';
    help.textContent = navigator.vibrate
      ? 'Este celular soporta vibracion.'
      : 'Este navegador no expone vibracion (iOS todavia no la permite en web).';
    wrap.append(help);
    return wrap;
  }

  /**
   * Lista de controles que se pueden ocultar.
   *
   * Se genera leyendo el DOM en vez de una lista escrita a mano: asi, si
   * manianna se agrega un control nuevo, aparece aqui solo. Solo salen los del
   * modo activo, porque ocultar algo que no se ve no significa nada.
   */
  _renderVisibility() {
    const nota = document.createElement('p');
    nota.className = 'field-help';
    nota.textContent =
      'Apaga lo que no uses: menos cosas en pantalla es mas sitio y menos ' +
      'toques accidentales. Mientras editas la disposicion los apagados se ' +
      'siguen viendo en fantasma, para poder recolocarlos.';
    this.root.append(nota);

    const ocultos = new Set(this.settings.hidden);

    for (const el of document.querySelectorAll('.ctl')) {
      const id = el.dataset.ctl;
      // `only-wheel` / `only-gamepad` deciden si el control existe en el modo
      // actual; getComputedStyle lo resuelve sin duplicar esa logica aqui.
      const delOtroModo = getComputedStyle(el).display === 'none' && !ocultos.has(id);
      if (delOtroModo) continue;

      const field = document.createElement('div');
      field.className = 'field';
      const head = document.createElement('div');
      head.className = 'field-head';
      const label = document.createElement('span');
      label.className = 'field-label';
      label.textContent = this.controlLabels[id] ?? id;
      head.append(label);

      const visible = !ocultos.has(id);
      const sw = document.createElement('button');
      sw.className = 'switch' + (visible ? ' on' : '');
      sw.setAttribute('role', 'switch');
      sw.setAttribute('aria-checked', String(visible));
      sw.addEventListener('click', () => {
        const lista = new Set(this.settings.hidden);
        if (lista.has(id)) lista.delete(id); else lista.add(id);
        this.settings.set('hidden', [...lista]);
        sw.classList.toggle('on', !lista.has(id));
        sw.setAttribute('aria-checked', String(!lista.has(id)));
        this.onChange?.('hidden');
      });
      head.append(sw);
      field.append(head);
      this.root.append(field);
    }
  }

  _renderStats() {
    const grid = document.createElement('div');
    grid.className = 'stat-grid';
    this.root.append(grid);

    const cells = {};
    const add = (key, label) => {
      const stat = document.createElement('div');
      stat.className = 'stat';
      const value = document.createElement('b');
      value.textContent = '--';
      const name = document.createElement('span');
      name.textContent = label;
      stat.append(value, name);
      grid.append(stat);
      cells[key] = value;
    };

    add('rtt', 'RETRASO IDA Y VUELTA');
    add('jitter', 'VARIACION');
    add('rttMin', 'MINIMO');
    add('rttMax', 'MAXIMO');
    add('sent', 'PAQUETES ENVIADOS');
    add('skipped', 'DESCARTADOS');
    add('sensor', 'SENSOR (Hz)');
    add('state', 'ESTADO');

    const note = document.createElement('p');
    note.className = 'field-help';
    note.textContent =
      'En una WiFi de 5 GHz lo normal son 3 a 10 ms. Si ves mas de 25 ms o ' +
      'muchos descartados: acercate al router, usa 5 GHz, apaga el ahorro de ' +
      'bateria del celular y evita que el PC este por WiFi tambien.';
    this.root.append(note);

    const refresh = () => {
      const stats = this.connection.stats();
      cells.rtt.textContent = `${stats.rtt} ms`;
      cells.jitter.textContent = `${stats.jitter} ms`;
      cells.rttMin.textContent = `${stats.rttMin} ms`;
      cells.rttMax.textContent = `${stats.rttMax} ms`;
      cells.sent.textContent = stats.sent.toLocaleString('es');
      cells.skipped.textContent = stats.skipped.toLocaleString('es');
      cells.sensor.textContent = Math.round(this.sensorRate ?? 0);
      cells.state.textContent = { open: 'conectado', connecting: 'conectando', closed: 'cortado', idle: 'inactivo' }[stats.state] ?? stats.state;
    };
    refresh();
    this._statsTimer = setInterval(refresh, 400);
  }

  destroy() {
    clearInterval(this._statsTimer);
    this._statsTimer = null;
  }
}
