// Permite instalar la app en el teléfono. Solo guarda la "cáscara" (HTML, JS, CSS, íconos):
// nunca guarda respuestas de /api/, así que ningún dato de salud queda en el caché.
const CACHE = 'salud-cascara-v1'

self.addEventListener('install', () => self.skipWaiting())

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))
    .then(() => self.clients.claim()))
})

self.addEventListener('fetch', event => {
  const url = new URL(event.request.url)
  if (event.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  // Primero la red (para recibir versiones nuevas); sin conexión, la última cáscara guardada.
  event.respondWith(fetch(event.request).then(response => {
    if (response.ok && response.type === 'basic') {
      const copy = response.clone()
      caches.open(CACHE).then(cache => cache.put(event.request, copy))
    }
    return response
  }).catch(() => caches.match(event.request).then(hit => hit || caches.match('/'))))
})
