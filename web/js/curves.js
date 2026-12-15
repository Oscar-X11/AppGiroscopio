// Matematicas de la direccion: como se convierte un angulo de giro en el valor
// -1..1 que recibe el juego.

export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
export const clamp11 = (v) => clamp(v, -1, 1);

/**
 * Zona muerta proporcional: por debajo de `dz` la salida es 0, y por encima el
 * rango restante se vuelve a estirar a 0..1 para no perder recorrido.
 */
export function deadzone(value, dz) {
  if (dz <= 0) return value;
  const m = Math.abs(value);
  if (m <= dz) return 0;
  return Math.sign(value) * (m - dz) / (1 - dz);
}

/**
 * Linealidad 0..100.
 *
 *   0   -> poco sensible cerca del centro y cada vez mas rapido hacia el tope
 *   50  -> uno a uno, sin curva
 *   100 -> muy sensible cerca del centro y casi plano en el tope
 *
 * Se implementa como exponente: out = sign(x) * |x|^gamma, con gamma entre 3 y
 * 1/3. Cuando linearity es 50 el exponente vale 1 y la curva desaparece.
 */
export function linearity(value, lin) {
  const gamma = Math.pow(3, (50 - lin) / 50);
  if (gamma === 1) return value;
  return Math.sign(value) * Math.pow(Math.abs(value), gamma);
}

/**
 * Compensacion del punto muerto interno del juego.
 *
 * Casi todos los juegos ignoran valores muy chicos alrededor del centro, asi
 * que el auto no empieza a girar hasta que el eje pasa cierto umbral. El
 * offset arranca la salida directamente en ese umbral: en cuanto mueves el
 * volante un poco, el juego ya responde.
 *
 * Ojo: solo se aplica cuando ya hay algo de giro. Con el volante centrado la
 * salida sigue siendo exactamente 0.
 */
export function centerOffset(value, offset) {
  if (offset <= 0 || value === 0) return value;
  return Math.sign(value) * (offset + (1 - offset) * Math.abs(value));
}

/**
 * Cadena completa que se aplica al angulo del volante.
 *
 * @param {number} normalized  giro normalizado -1..1 (angulo / angulo maximo)
 * @param {object} cfg  { deadzone, linearity, centerOffset, maxOutput }
 */
export function steeringCurve(normalized, cfg) {
  let v = clamp11(normalized);
  v = deadzone(v, cfg.deadzone ?? 0);
  v = linearity(v, cfg.linearity ?? 50);
  v = centerOffset(v, cfg.centerOffset ?? 0);
  v *= cfg.maxOutput ?? 1;
  return clamp11(v);
}

/**
 * Curva de los pedales. Igual que la direccion pero en 0..1 y sin signo.
 */
export function pedalCurve(value, cfg) {
  let v = clamp(value, 0, 1);
  const dz = cfg.deadzone ?? 0;
  if (dz > 0) {
    if (v <= dz) return 0;
    v = (v - dz) / (1 - dz);
  }
  const lin = cfg.linearity ?? 50;
  const gamma = Math.pow(3, (50 - lin) / 50);
  if (gamma !== 1) v = Math.pow(v, gamma);
  const offset = cfg.offset ?? 0;
  if (offset > 0 && v > 0) v = offset + (1 - offset) * v;
  return clamp(v * (cfg.maxOutput ?? 1), 0, 1);
}

/**
 * Filtro exponencial independiente de la tasa de refresco.
 *
 * `tau` es el tiempo en segundos que tarda la salida en recorrer ~63% de la
 * distancia hacia el objetivo. Calcular alpha a partir de dt es lo que hace
 * que el volante se sienta igual a 60 Hz que a 120 Hz.
 */
export function smoothTowards(current, target, tau, dt) {
  if (tau <= 0) return target;
  const alpha = 1 - Math.exp(-dt / tau);
  return current + (target - current) * alpha;
}

/**
 * Desenrolla un angulo en grados para que no salte de +180 a -180. Es lo que
 * permite acumular varias vueltas completas en el modo Gyro Wheel.
 *
 * Condicion: entre dos muestras el celular no puede haber girado mas de 180°,
 * porque un giro de +230° y uno de -130° producen exactamente la misma lectura
 * y se elige siempre el camino corto. A 60 muestras por segundo eso serian
 * 10.800 grados por segundo (30 vueltas completas en un segundo), asi que
 * ningun movimiento humano se acerca al limite.
 */
export function unwrapDegrees(previousUnwrapped, rawDegrees) {
  const previousRaw = ((previousUnwrapped + 180) % 360 + 360) % 360 - 180;
  let delta = rawDegrees - previousRaw;
  if (delta > 180) delta -= 360;
  else if (delta < -180) delta += 360;
  return previousUnwrapped + delta;
}

/**
 * Curva de un stick analogico. Devuelve el vector ya procesado.
 *
 * La clave es que todo se hace sobre el **modulo** del vector, no sobre cada
 * eje por separado. Aplicar una zona muerta a X y a Y de forma independiente
 * deja un hueco cuadrado alrededor del centro: en diagonal habria que mover el
 * dedo mucho mas que en recto para que el juego reaccione, y las diagonales se
 * sienten "pegajosas". Con el modulo la zona muerta es un circulo y todas las
 * direcciones se comportan igual.
 *
 * @param {object} cfg
 *   deadzone    fraccion del recorrido que se ignora al centro (0..0.5)
 *   saturation  fraccion del recorrido en la que ya se llega al tope (0.4..1)
 *   linearity   0 suave al centro, 50 uno a uno, 100 sensible al centro
 *   snap        si es true, redondea a las 8 direcciones
 */
export function stickVector(x, y, cfg) {
  let magnitude = Math.hypot(x, y);
  if (magnitude === 0) return { x: 0, y: 0, magnitude: 0 };

  // Direccion pura, para reconstruir el vector al final.
  const ux = x / magnitude;
  const uy = y / magnitude;
  magnitude = Math.min(1, magnitude);

  const deadzone = cfg.deadzone ?? 0;
  const saturation = Math.max(deadzone + 0.05, cfg.saturation ?? 1);

  if (magnitude <= deadzone) return { x: 0, y: 0, magnitude: 0 };

  // Se reescala lo que queda entre la zona muerta y la saturacion a 0..1, para
  // no perder recorrido util por el camino.
  let t = clamp((magnitude - deadzone) / (saturation - deadzone), 0, 1);

  const gamma = Math.pow(3, (50 - (cfg.linearity ?? 50)) / 50);
  if (gamma !== 1) t = Math.pow(t, gamma);

  if (cfg.snap) {
    // A la direccion de 8 mas cercana, manteniendo el modulo.
    const angle = Math.round(Math.atan2(uy, ux) / (Math.PI / 4)) * (Math.PI / 4);
    return { x: Math.cos(angle) * t, y: Math.sin(angle) * t, magnitude: t };
  }
  return { x: ux * t, y: uy * t, magnitude: t };
}

/**
 * Apuntado por giro: velocidad angular (grados/s) a desplazamiento -1..1.
 * La zona muerta se resta en vez de cortar, para que no haya un salto.
 */
export function gyroAimAxis(rate, deadzoneDps, strength) {
  const m = Math.abs(rate) - (deadzoneDps || 0);
  if (m <= 0) return 0;
  return clamp11(Math.sign(rate) * m * (strength / 220));
}
