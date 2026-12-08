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
const CACHE = 'ccr-field-log-v3';

// Basemap tiles, kept apart from the shell so that bumping one does not throw
// away the other. A site whose tiles were loaded alongside the dock stays
// readable at that site with the network off, which is the only reason the
// basemap is worth having at all. Nothing is ever fetched into this cache
// unless the operator has switched the basemap on.
const TILES = 'ccr-field-log-tiles';
const TILE_HOST = 'tile.openstreetmap.org';

const SHELL = [
  './',
  './index.html',
  './sites.csv',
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
      .then((keys) => Promise.all(keys
        .filter((k) => k !== CACHE && k !== TILES)
        .map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Tiles: cache-first and kept for good. They are requested by the page only
  // when the basemap is on, so a worker that never sees one caches nothing.
  // The responses are opaque -- a tile is only ever drawn, never read -- which
  // is fine to store and fine to hand back.
  if (url.hostname === TILE_HOST) {
    event.respondWith(
      caches.open(TILES).then((cache) => cache.match(req).then((hit) => hit || fetch(req)
        .then((res) => {
          if (res && (res.ok || res.type === 'opaque')) {
            const copy = res.clone();
            event.waitUntil(cache.put(req, copy));
          }
          return res;
        })
        // Offline with no tile for this square: the map draws without it.
        .catch(() => new Response('', { status: 504 })))),
    );
    return;
  }

  // Everything else is the app itself, and nothing else belongs in its cache.
  if (url.origin !== self.location.origin) return;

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
