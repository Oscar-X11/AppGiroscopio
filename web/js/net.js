// Transporte hacia la PC.
//
// Reglas para que no se acumule retraso:
//
//  1. Frames binarios chicos y de tamanio fijo (26 bytes).
//  2. Si `bufferedAmount` crece, se **descarta** el tick en vez de encolarlo.
//     En un mando, un dato viejo no sirve de nada: siempre gana el mas nuevo.
//     Encolar solo hace que el retraso crezca y no baje nunca.
//  3. El receptor devuelve un eco por cada paquete, y con eso se mide el RTT
//     real sin ningun trafico extra.

import { decodeServerMessage } from './protocol.js';

const MAX_BUFFERED = 512;      // bytes en vuelta antes de empezar a tirar ticks
const RECONNECT_MIN = 500;
const RECONNECT_MAX = 5000;

// Codigos de cierre del receptor (ver receiver/server.py).
const WS_UNAUTHORIZED = 4001;
const WS_BUSY = 4002;

export class Connection extends EventTarget {
  constructor(url) {
    super();
    this.url = url;
    this.ws = null;
    this.state = 'idle'; // idle | connecting | open | closed
    this.serverInfo = null;
    this.rejected = null; // por que nos rechazo el receptor

    this.rttMs = 0;
    this.rttMin = Infinity;
    this.rttMax = 0;
    this.jitterMs = 0;
    this.sent = 0;
    this.skipped = 0;
    this.received = 0;

    this._reconnectDelay = RECONNECT_MIN;
    this._reconnectTimer = null;
    this._closedByUser = false;
    this._t0 = performance.now();
  }

  /** Reloj en ms desde que arranco la app; cabe de sobra en un u32. */
  now() {
    return Math.round(performance.now() - this._t0);
  }

  connect() {
    if (this.ws && (this.state === 'connecting' || this.state === 'open')) return;
    this._closedByUser = false;
    this._setState('connecting');

    let ws;
    try {
      ws = new WebSocket(this.url);
    } catch (err) {
      this._scheduleReconnect();
      return;
    }
    ws.binaryType = 'arraybuffer';
    this.ws = ws;

    ws.onopen = () => {
      this._setState('open');
      this.rttMin = Infinity;
      this.rttMax = 0;
      this.sendJSON({
        type: 'identify',
        device: navigator.userAgent.slice(0, 120),
      });
    };

    ws.onmessage = (event) => {
      this.received++;
      if (typeof event.data === 'string') {
        let msg;
        try { msg = JSON.parse(event.data); } catch { return; }
        if (msg.type === 'hello') {
          // Solo un saludo confirma que nos aceptaron.
          this._reconnectDelay = RECONNECT_MIN;
          this.rejected = null;
        }
        if (msg.type === 'hello' || msg.type === 'profile') {
          this.serverInfo = msg.type === 'hello' ? msg : { ...this.serverInfo, ...msg };
        }
        this.dispatchEvent(new CustomEvent('message', { detail: msg }));
        return;
      }
      const msg = decodeServerMessage(event.data);
      if (msg.type === 'pong') {
        this._recordRtt(this.now() - msg.tClient);
      } else if (msg.type === 'rumble') {
        this.dispatchEvent(new CustomEvent('rumble', { detail: msg }));
      }
    };

    ws.onerror = () => {
      this.dispatchEvent(new CustomEvent('neterror'));
    };

    ws.onclose = (event) => {
      this.ws = null;
      if (event.code === WS_UNAUTHORIZED) this.rejected = 'unauthorized';
      else if (event.code === WS_BUSY) this.rejected = 'busy';
      this._setState('closed');
      // Sin token no tiene sentido insistir; ocupado, si: puede liberarse.
      if (this.rejected === 'busy') this._reconnectDelay = RECONNECT_MAX;
      if (!this._closedByUser && this.rejected !== 'unauthorized') this._scheduleReconnect();
    };
  }

  disconnect() {
    this._closedByUser = true;
    clearTimeout(this._reconnectTimer);
    if (this.ws) this.ws.close();
    this.ws = null;
    this._setState('idle');
  }

  get isOpen() {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }

  /**
   * ¿Hay hueco para mandar ahora? Se consulta **antes** de serializar el
   * frame: cada serializacion gasta un numero de secuencia, y si despues no se
   * pudiera mandar, el receptor veria un hueco y lo contaria como paquete
   * perdido cuando en realidad nunca salio.
   */
  get canSend() {
    if (!this.isOpen) return false;
    if (this.ws.bufferedAmount > MAX_BUFFERED) {
      this.skipped++;
      return false;
    }
    return true;
  }

  /**
   * Manda un frame de estado ya serializado. Devuelve false si se descarto por
   * congestion, para que la interfaz pueda avisar que la red esta ahogada.
   */
  sendState(buffer) {
    if (!this.canSend) return false;
    this.ws.send(buffer);
    this.sent++;
    return true;
  }

  sendJSON(payload) {
    if (!this.isOpen) return;
    this.ws.send(JSON.stringify(payload));
  }

  _recordRtt(sample) {
    if (sample < 0 || sample > 5000) return;
    // Media movil corta: reacciona rapido pero no baila con cada paquete.
    const previous = this.rttMs || sample;
    this.rttMs = previous + (sample - previous) * 0.2;
    this.jitterMs += (Math.abs(sample - previous) - this.jitterMs) * 0.2;
    if (sample < this.rttMin) this.rttMin = sample;
    if (sample > this.rttMax) this.rttMax = sample;
  }

  _setState(state) {
    if (this.state === state) return;
    this.state = state;
    this.dispatchEvent(new CustomEvent('state', { detail: state }));
  }

  _scheduleReconnect() {
    clearTimeout(this._reconnectTimer);
    this._reconnectTimer = setTimeout(() => this.connect(), this._reconnectDelay);
    this._reconnectDelay = Math.min(this._reconnectDelay * 2, RECONNECT_MAX);
  }

  stats() {
    return {
      state: this.state,
      rtt: Math.round(this.rttMs),
      rttMin: this.rttMin === Infinity ? 0 : Math.round(this.rttMin),
      rttMax: Math.round(this.rttMax),
      jitter: Math.round(this.jitterMs),
      sent: this.sent,
      skipped: this.skipped,
    };
  }
}

/** URL del WebSocket derivada de la pagina que se esta viendo. */
export function defaultWebSocketUrl() {
  const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${scheme}//${location.host}/ws`;
}

/**
 * Calidad del enlace a partir del retraso, su variacion y la fraccion de
 * paquetes que hubo que descartar por congestion.
 */
export function linkQuality({ rtt, jitter, skipRatio }) {
  if (rtt > 50 || jitter > 18 || skipRatio > 0.1) return 'bad';
  if (rtt > 22 || jitter > 7 || skipRatio > 0.02) return 'fair';
  return 'good';
}
