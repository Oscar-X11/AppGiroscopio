// Espejo exacto de receiver/protocol.py. Si cambias uno, cambia el otro.

export const PROTOCOL_VERSION = 1;

export const MSG_STATE = 0x01;
export const MSG_PING = 0x02;
export const MSG_RUMBLE = 0x81;
export const MSG_PONG = 0x82;

export const STATE_SIZE = 26;

// El indice en este arreglo ES el numero de bit dentro del campo `buttons`.
export const BUTTONS = [
  'handbrake', 'horn', 'camera',
  'dpad_up', 'dpad_down', 'dpad_left', 'dpad_right',
  'a', 'b', 'x', 'y',
  'lb', 'rb', 'l3', 'r3',
  'start', 'back', 'guide',
  'shift_up', 'shift_down',
  'air_up', 'air_down',
  'custom1', 'custom2', 'custom3', 'custom4', 'custom5', 'custom6',
];

export const BUTTON_BITS = Object.fromEntries(BUTTONS.map((name, bit) => [name, bit]));

const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
const s16 = (v) => clamp(Math.round(v * 32767), -32767, 32767);
const u16 = (v) => clamp(Math.round(v * 65535), 0, 65535);

/**
 * Estado que se manda en cada tick. Se reutiliza el mismo objeto y el mismo
 * ArrayBuffer para no generar basura 120 veces por segundo.
 */
export class StateFrame {
  constructor() {
    this.buffer = new ArrayBuffer(STATE_SIZE);
    this.view = new DataView(this.buffer);
    this.seq = 0;
    this.reset();
  }

  reset() {
    this.steering = 0;
    this.throttle = 0;
    this.brake = 0;
    this.stickX = 0;
    this.stickY = 0;
    this.lookX = 0;
    this.lookY = 0;
    this.air = 0;
    this.buttons = 0;
  }

  setButton(name, pressed) {
    const bit = BUTTON_BITS[name];
    if (bit === undefined) return;
    if (pressed) this.buttons |= (1 << bit);
    else this.buttons &= ~(1 << bit);
  }

  isPressed(name) {
    const bit = BUTTON_BITS[name];
    return bit !== undefined && (this.buttons & (1 << bit)) !== 0;
  }

  clearButtons() {
    this.buttons = 0;
  }

  /** Serializa el estado actual. `tClient` son ms para medir el RTT. */
  encode(tClient) {
    const v = this.view;
    this.seq = (this.seq + 1) & 0xff;
    v.setUint8(0, MSG_STATE);
    v.setUint8(1, this.seq);
    v.setUint32(2, tClient >>> 0, true);
    v.setInt16(6, s16(this.steering), true);
    v.setUint16(8, u16(this.throttle), true);
    v.setUint16(10, u16(this.brake), true);
    v.setInt16(12, s16(this.stickX), true);
    v.setInt16(14, s16(this.stickY), true);
    v.setInt16(16, s16(this.lookX), true);
    v.setInt16(18, s16(this.lookY), true);
    v.setInt16(20, s16(this.air), true);
    v.setUint32(22, this.buttons >>> 0, true);
    return this.buffer;
  }

  /**
   * Comparacion barata contra el ultimo estado enviado. Si nada cambio y no
   * toca un keepalive, el tick se puede saltar y ahorrar ancho de banda.
   */
  signature() {
    return `${s16(this.steering)},${u16(this.throttle)},${u16(this.brake)},` +
      `${s16(this.stickX)},${s16(this.stickY)},${s16(this.lookX)},${s16(this.lookY)},` +
      `${s16(this.air)},${this.buttons}`;
  }
}

export function encodePing(seq, tClient) {
  const buf = new ArrayBuffer(6);
  const v = new DataView(buf);
  v.setUint8(0, MSG_PING);
  v.setUint8(1, seq & 0xff);
  v.setUint32(2, tClient >>> 0, true);
  return buf;
}

/** Decodifica los mensajes que manda el receptor (pong y vibracion). */
export function decodeServerMessage(buffer) {
  const v = new DataView(buffer);
  const type = v.getUint8(0);
  if (type === MSG_PONG && buffer.byteLength >= 6) {
    return { type: 'pong', seq: v.getUint8(1), tClient: v.getUint32(2, true) };
  }
  if (type === MSG_RUMBLE && buffer.byteLength >= 4) {
    return { type: 'rumble', large: v.getUint8(1), small: v.getUint8(2) };
  }
  return { type: 'unknown' };
}
