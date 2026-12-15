// Panel de ajustes generado a partir de SETTINGS_SCHEMA.
//
// La ventaja de generarlo en vez de escribirlo a mano en el HTML es que los
// campos con `showIf` aparecen y desaparecen solos: si cambias de modo de
// direccion, la lista se reconstruye y solo quedan los ajustes que aplican a
// ese modo.

import { SETTINGS_SCHEMA } from './settings.js';

export class SettingsPanel {
  constructor({ settings, connection, root, tabsRoot, controlLabels, controlGuide, layout, onChange, onWizard }) {
    this.settings = settings;
    this.connection = connection;
    this.root = root;
    this.tabsRoot = tabsRoot;
    this.controlLabels = controlLabels ?? {};
    this.controlGuide = controlGuide ?? {};
    this.layout = layout;
    this.onChange = onChange;
    this.onWizard = onWizard;
    this.activeTab = SETTINGS_SCHEMA[0].id;
    this._statsTimer = null;
    this._renderTabs();
  }

  _renderTabs() {
    this.tabsRoot.textContent = '';
    const tabs = [
      { id: 'guide', title: '¿Que hace cada cosa?' },
      ...SETTINGS_SCHEMA,
      { id: 'stats', title: 'Conexion' },
    ];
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
      const seccion = SETTINGS_SCHEMA.find((x) => x.id === 'visibility');
      if (seccion?.resets) this.root.append(this._resetButton(seccion));
      this._renderPresets();
      return;
    }
    if (this.activeTab === 'guide') {
      this._renderGuide();
      return;
    }

    const section = SETTINGS_SCHEMA.find((s) => s.id === this.activeTab);
    if (!section) return;
    if (section.id === 'sticks') this.root.append(this._extraSticks());
    if (section.id === 'steering') this.root.append(this._wizardField());

    for (const item of section.items) {
      if (item.showIf && !item.showIf(this.settings)) continue;
      this.root.append(this._renderField(item));
    }

    if (section.id === 'steering') this.root.append(this._extraSteering());
    if (section.id === 'haptics') this.root.append(this._extraHaptics());
    if (section.id === 'display') this.root.append(this._backup());
    if (section.resets) this.root.append(this._resetButton(section));
  }

  /**
   * Copia de seguridad de toda la configuracion.
   *
   * Afinar los ajustes y la disposicion lleva su rato; perderlo por limpiar los
   * datos del navegador o por cambiar de celular seria una lastima. Sale como
   * texto para poder guardarlo donde sea o pasarselo a alguien.
   */
  _backup() {
    const wrap = document.createElement('div');
    wrap.className = 'field';

    const titulo = document.createElement('div');
    titulo.className = 'field-head';
    const label = document.createElement('span');
    label.className = 'field-label';
    label.textContent = 'Copia de seguridad';
    titulo.append(label);
    wrap.append(titulo);

    const help = document.createElement('p');
    help.className = 'field-help';
    help.textContent =
      'Guarda ajustes y disposiciones como texto, para restaurarlos despues o ' +
      'pasarlos a otro celular.';
    wrap.append(help);

    const area = document.createElement('textarea');
    area.className = 'backup-area';
    area.placeholder = 'Aqui aparece la copia, o pega una para restaurar';
    wrap.append(area);

    const fila = document.createElement('div');
    fila.className = 'backup-row';

    const exportar = document.createElement('button');
    exportar.className = 'ghost-btn';
    exportar.textContent = 'Exportar';
    exportar.addEventListener('click', async () => {
      const datos = {
        version: 1,
        settings: this.settings.toJSON(),
        layout: this.layout?.exportState() ?? null,
      };
      area.value = JSON.stringify(datos);
      area.select();
      try {
        await navigator.clipboard.writeText(area.value);
        exportar.textContent = 'Copiado ✓';
      } catch {
        exportar.textContent = 'Copia el texto de abajo';
      }
      setTimeout(() => { exportar.textContent = 'Exportar'; }, 1800);
    });

    const importar = document.createElement('button');
    importar.className = 'ghost-btn';
    importar.textContent = 'Importar';
    importar.addEventListener('click', () => {
      let datos;
      try {
        datos = JSON.parse(area.value);
      } catch {
        importar.textContent = 'Texto invalido';
        setTimeout(() => { importar.textContent = 'Importar'; }, 1800);
        return;
      }
      if (datos?.settings) {
        // Se pasa por el mismo camino que un ajuste normal para que los valores
        // desconocidos o corruptos se descarten en vez de colarse.
        for (const [key, value] of Object.entries(datos.settings)) {
          this.settings.set(key, value);
        }
      }
      if (datos?.layout) this.layout?.importState(datos.layout);
      this.onChange?.('*');
      this.render();
      importar.textContent = 'Importado ✓';
      setTimeout(() => { importar.textContent = 'Importar'; }, 1800);
    });

    fila.append(exportar, importar);
    wrap.append(fila);
    return wrap;
  }

  /**
   * Restablecer solo esta seccion.
   *
   * El boton de "Restablecer todo" del pie sigue existiendo, pero rara vez es
   * lo que uno quiere: normalmente solo se te fue la mano en un apartado y el
   * resto ya lo tenias como te gusta.
   */
  _resetButton(section) {
    const wrap = document.createElement('div');
    wrap.className = 'field field-reset';

    const btn = document.createElement('button');
    btn.className = 'ghost-btn';
    btn.textContent = `Restablecer ${section.title.toLowerCase()}`;
    btn.addEventListener('click', () => {
      this.settings.resetKeys(section.resets);
      this.render();
      this.onChange?.('*');
      btn.textContent = 'Restablecido ✓';
      setTimeout(() => { btn.textContent = `Restablecer ${section.title.toLowerCase()}`; }, 1400);
    });
    wrap.append(btn);
    return wrap;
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

  _wizardField() {
    const wrap = document.createElement('div');
    wrap.className = 'field';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'hud-btn wizard-open';
    button.textContent = 'Asistente de calibracion del centro';
    button.style.width = '100%';
    button.addEventListener('click', () => this.onWizard?.());
    const help = document.createElement('p');
    help.className = 'field-help';
    help.textContent = 'Mide solo el offset de centro del juego que tienes abierto. ' +
      'En modo camion o F1 se guarda para ese juego.';
    wrap.append(button, help);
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
  /**
   * Disposiciones guardadas con nombre.
   *
   * Guarda los dos modos a la vez (volante y mando), porque cambiar de juego
   * suele implicar cambiar los dos, y llevarlos separados obligaria a acordarse
   * de cargar dos cosas.
   */
  _renderPresets() {
    if (!this.layout) return;

    const titulo = document.createElement('h3');
    titulo.className = 'guide-title';
    titulo.textContent = 'Disposiciones guardadas';
    this.root.append(titulo);

    const nota = document.createElement('p');
    nota.className = 'field-help';
    nota.textContent =
      'Guarda la colocacion actual con un nombre y recuperala de un toque. ' +
      'Cada juego pide algo distinto: sirve tener una para carreras y otra ' +
      'para andar a pie.';
    this.root.append(nota);

    const nombres = this.layout.listPresets();
    for (const nombre of nombres) {
      const fila = document.createElement('div');
      fila.className = 'preset-row';

      const cargar = document.createElement('button');
      cargar.className = 'ghost-btn preset-load';
      cargar.textContent = nombre;
      cargar.addEventListener('click', () => {
        this.layout.loadPreset(nombre);
        this.onChange?.('*');
        cargar.textContent = `${nombre} ✓`;
        setTimeout(() => { cargar.textContent = nombre; }, 1200);
      });

      const borrar = document.createElement('button');
      borrar.className = 'ghost-btn preset-del';
      borrar.textContent = '✕';
      borrar.setAttribute('aria-label', `Borrar ${nombre}`);
      borrar.addEventListener('click', () => {
        if (!confirm(`¿Borrar la disposicion "${nombre}"?`)) return;
        this.layout.deletePreset(nombre);
        this.render();
      });

      fila.append(cargar, borrar);
      this.root.append(fila);
    }

    if (!nombres.length) {
      const vacio = document.createElement('p');
      vacio.className = 'field-help';
      vacio.textContent = 'Todavia no guardaste ninguna.';
      this.root.append(vacio);
    }

    const guardar = document.createElement('button');
    guardar.className = 'ghost-btn preset-save';
    guardar.textContent = '+ Guardar la disposicion actual';
    guardar.addEventListener('click', () => {
      const nombre = prompt('Nombre de la disposicion', 'Mi disposicion');
      if (!nombre) return;
      this.layout.savePreset(nombre);
      this.render();
    });
    this.root.append(guardar);
  }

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

  /**
   * Guia de controles: que hace cada cosa y, sobre todo, **a que llega dentro
   * del juego** con el perfil que este activo.
   *
   * Esa segunda parte es la que de verdad hace falta: saber que el boton dice
   * "FRENO MANO" no sirve de nada si el juego lo tiene asignado a otra cosa.
   * El mapeo sale del perfil que manda el receptor, asi que siempre coincide
   * con lo que va a pasar de verdad.
   */
  _renderGuide() {
    const perfil = this.connection.serverInfo?.profile;

    const intro = document.createElement('p');
    intro.className = 'field-help';
    if (perfil) {
      const nombre = document.createElement('b');
      nombre.textContent = perfil.name;
      intro.append('Con el perfil ', nombre, ', esto es lo que manda cada control al juego.');
    } else {
      intro.textContent = 'Sin conexion con la PC no se puede saber a que llega cada control. ' +
        'Conecta y vuelve a abrir esta pestania.';
    }
    this.root.append(intro);

    this.root.append(this._guideBlock('La barra de abajo', [
      ['⚙', 'Abre y cierra estos ajustes'],
      ['🎮', 'Cambia entre disposicion de volante y de mando'],
      ['◎', 'Fija el centro del giroscopio en la posicion actual del celular'],
      ['✥', 'Editar disposicion: arrastra los controles a donde quieras'],
      ['⇅', 'Dentro del editor, cambia la barra de arriba a abajo'],
      ['● 9 ms', 'Retraso de ida y vuelta. Arriba de 25 ms se pone amarillo'],
    ]));

    const filas = [];
    for (const el of document.querySelectorAll('.ctl')) {
      if (getComputedStyle(el).display === 'none') continue;
      const id = el.dataset.ctl;
      const info = this.controlGuide?.[id];
      if (!info) continue;
      filas.push([this.controlLabels[id] ?? id, this._destino(info, perfil)]);
    }
    this.root.append(this._guideBlock('Los controles en pantalla', filas));

    const cola = document.createElement('p');
    cola.className = 'field-help';
    cola.innerHTML =
      '¿Algo sale como <b>sin asignar</b>? Ese control no hace nada con este ' +
      'perfil. Puedes darle un destino desde la PC, en ' +
      `<b>${location.host}/config.html</b>, o cambiar de perfil en la barra de abajo.`;
    this.root.append(cola);
  }

  /** Traduce las entradas logicas de un control a lo que ve el juego. */
  _destino(info, perfil) {
    if (info.note) return info.note;
    if (!perfil) return info.inputs.join(', ');

    const partes = [];
    for (const nombre of info.inputs) {
      const eje = perfil.axes?.[nombre];
      if (eje?.target) { partes.push(`eje ${eje.target}`); continue; }
      const boton = perfil.buttons?.[nombre];
      if (boton) { partes.push(`boton ${boton}`); continue; }
      partes.push('sin asignar en este perfil');
    }
    // Varias entradas que acaban en el mismo sitio se dicen una sola vez.
    const unicas = [...new Set(partes)];
    return unicas.length ? unicas.join(' · ') : 'sin asignar en este perfil';
  }

  _guideBlock(titulo, filas) {
    const wrap = document.createElement('div');
    const h = document.createElement('h3');
    h.className = 'guide-title';
    h.textContent = titulo;
    wrap.append(h);
    for (const [izq, der] of filas) {
      const row = document.createElement('div');
      row.className = 'guide-row';
      const a = document.createElement('span');
      a.className = 'guide-key';
      a.textContent = izq;
      const b = document.createElement('span');
      b.className = 'guide-val';
      b.textContent = der;
      row.append(a, b);
      wrap.append(row);
    }
    return wrap;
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
