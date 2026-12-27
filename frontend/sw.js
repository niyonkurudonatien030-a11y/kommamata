// AmataShield service worker: shows phone notifications, opens the right page when one is tapped, and (1.5.2)
// shows a small "No internet" page when a page cannot load, so the installed app / Android APK never shows a browser
// error. It does NOT cache deals, data or normal pages: the app always loads fresh data from the server.
const OFFLINE_CACHE = 'amatashield-offline-1.5.2';
const OFFLINE_FILES = ['/offline.html', '/css/style.css', '/assets/logo.svg', '/assets/favicon.svg'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(OFFLINE_CACHE).then((c) => c.addAll(OFFLINE_FILES)).catch(() => undefined).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (event) => event.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith('amatashield-offline-') && k !== OFFLINE_CACHE) await caches.delete(k);
  await self.clients.claim();
})()));

// Only page loads (navigation) are handled: try the network; if there is no connection, show the offline page.
self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  if (req.mode === 'navigate') {
    event.respondWith(fetch(req).catch(async () => (await caches.match('/offline.html')) || Response.error()));
    return;
  }
  // The offline page's own style and logo, only when the network fails.
  const url = new URL(req.url);
  if (url.origin === self.location.origin && OFFLINE_FILES.includes(url.pathname)) {
    event.respondWith(fetch(req).catch(async () => (await caches.match(url.pathname)) || Response.error()));
  }
});

// 1.7: an alert that arrives while AmataShield is closed. The tag is the notification's number, the same one the open
// page uses, so a phone never shows the same alert twice.
self.addEventListener('push', (event) => {
  let d = { id: 'new', body: 'Something new happened in AmataShield.', url: '/app.html#/notifications' };
  try { d = { ...d, ...event.data.json() }; } catch { /* an empty push: the default words */ }
  event.waitUntil(self.registration.showNotification('AmataShield', { body: d.body, icon: '/assets/icon_192.png', badge: '/assets/icon_192.png',
    tag: 'as-' + d.id, renotify: true, vibrate: [400, 150, 400], data: { url: d.url } }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/app.html#/notifications';
  event.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of all) {
      if (new URL(c.url).origin === self.location.origin && 'focus' in c) {
        await c.focus();
        if ('navigate' in c) return c.navigate(url);
        return undefined;
      }
    }
    return self.clients.openWindow(url);
  })());
});
