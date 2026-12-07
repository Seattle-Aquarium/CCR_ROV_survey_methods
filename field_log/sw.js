// Offline shell for the field log.
//
// Surveys happen at Neah Bay, in the San Juans and off a boat in Elliott Bay,
// where there is often no signal at all. The app therefore has to run with the
// network switched off entirely: load it once with service, add it to the home
// screen, and everything below is served from the cache from then on.
//
// Cache-first, not network-first. A network-first worker on a boat spends the
// whole timeout waiting for a server it cannot reach before falling back, which
// on deck looks exactly like the app having died. There is nothing live in the
// shell to go stale, so first-from-cache costs nothing.
//
// Bump CACHE whenever a shell file changes: the old cache is then deleted on
// activate and the new files fetched on the next load that has service.
const CACHE = 'ccr-field-log-v1';

const SHELL = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icon.svg',
  './icon-maskable.svg',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      // One miss must not fail the whole install and leave the app
      // uncacheable, so each file is added on its own.
      .then((cache) => Promise.allSettled(SHELL.map((url) => cache.add(url))))
      .then(() => self.skipWaiting()),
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
  const req = event.request;
  if (req.method !== 'GET') return;
  // Same-origin only: nothing else belongs in the shell cache.
  if (new URL(req.url).origin !== self.location.origin) return;

  event.respondWith(
    caches.match(req, { ignoreSearch: true }).then((hit) => {
      if (hit) {
        // Refresh in the background when there is service, so the next launch
        // is current without this one waiting on the network.
        event.waitUntil(
          fetch(req)
            .then((res) => res.ok && caches.open(CACHE).then((c) => c.put(req, res.clone())))
            .catch(() => {}),
        );
        return hit;
      }
      return fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            event.waitUntil(caches.open(CACHE).then((c) => c.put(req, copy)));
          }
          return res;
        })
        // A navigation that misses the cache offline still has to land
        // somewhere: the app itself.
        .catch(() => (req.mode === 'navigate'
          ? caches.match('./index.html')
          : Promise.reject(new Error('offline'))));
    }),
  );
});
