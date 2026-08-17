// Service worker: solo sirve para que la app se pueda "instalar" en el celular
// y arranque rapido. Nunca toca el WebSocket, que es por donde va el control.
//
// Estrategia de red primero con respaldo en cache: mientras la PC este
// encendida siempre se sirve la version mas nueva (importante al desarrollar),
// y si la PC no responde al menos la app abre y avisa que no hay receptor.

const CACHE = 'appgiroscopio-v1';
const ASSETS = [
  './',
  'index.html',
  'diag.html',
  'css/app.css',
  'manifest.webmanifest',
  'icons/icon.svg',
  'js/main.js',
  'js/net.js',
  'js/protocol.js',
  'js/curves.js',
  'js/sensors.js',
  'js/steering.js',
  'js/controls.js',
  'js/settings.js',
  'js/settings-ui.js',
  'js/layout.js',
  'js/haptics.js',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(ASSETS))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== location.origin) return;
  // La API del receptor nunca se cachea: siempre tiene que ser dato fresco.
  if (url.pathname.startsWith('/api/') || url.pathname === '/ws') return;

  event.respondWith(
    fetch(request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy)).catch(() => {});
        return response;
      })
      .catch(() => caches.match(request).then((hit) => hit || caches.match('index.html'))),
  );
});
