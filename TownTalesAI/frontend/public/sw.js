/* App shell cache plus notifications. Nothing under /api is ever cached here. */
const CACHE = 'towntales-v1'

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(['/', '/manifest.webmanifest', '/icon.svg', '/icon-192.png'])))
  self.skipWaiting()
})

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api')) return
  if (e.request.mode === 'navigate') {
    // Fresh page when the PC answers quickly, the saved shell when it does not.
    e.respondWith(
      (async () => {
        const cache = await caches.open(CACHE)
        try {
          const r = await fetch(e.request, { signal: AbortSignal.timeout(4000) })
          if (r.ok) await cache.put('/', r.clone())
          return r.status >= 500 ? (await cache.match('/')) || r : r
        } catch {
          return (await cache.match('/')) || Response.error()
        }
      })(),
    )
    return
  }
  e.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(e.request)
      if (hit && url.pathname.startsWith('/assets/')) return hit
      try {
        const r = await fetch(e.request)
        if (r.ok) cache.put(e.request, r.clone())
        return r
      } catch (err) {
        if (hit) return hit
        throw err
      }
    }),
  )
})

self.addEventListener('push', (e) => {
  let d = { title: 'TownTales AI', body: 'Something finished.', url: '/' }
  try { d = { ...d, ...e.data.json() } } catch { /* keep the defaults */ }
  e.waitUntil(self.registration.showNotification(d.title, { body: d.body, icon: '/icon-192.png', badge: '/badge.png', tag: d.url, data: d.url }))
})

self.addEventListener('notificationclick', (e) => {
  e.notification.close()
  const url = new URL(e.notification.data || '/', location.origin).href
  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async (list) => {
      const open = list[0]
      if (!open) return self.clients.openWindow(url)
      await open.focus()
      open.postMessage({ type: 'open', url })
    }),
  )
})
