/* Automata service worker: keeps the app shell available; never caches API data. */
const CACHE = 'automata-shell-v73';
const SHELL = ['/pointer.js','/voids.css','/voids.js','/phone.css','/phone.js','/personas.css','/personas.js','/lab.css','/lab.js','/library.css','/library.js','/hold-store.js','/hold.js','/', '/app.css', '/automata.css', '/automata.js', '/core.js', '/cormorant-500.woff2', '/unbounded-500.woff2', '/space-grotesk-400.woff2', '/space-grotesk-600.woff2', '/ibm-plex-mono-400.woff2', '/markdown.js', '/models.js', '/models.css', '/managers.js','/managers.css','/voice.js','/voice.css','/mic.js','/app.js', '/code.js', '/code.css', '/stats.js', '/mobile.css', '/workspace.js', '/learn.js', '/scene.js', '/learn.css', '/study.js', '/study.css', '/katex.min.js', '/markdown-it.min.js', '/highlight.min.js', '/theme.js', '/icon.svg', '/icon-192.png', '/manifest.webmanifest'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith("automata-shell-") && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/shared/') || url.pathname.startsWith('/api/') || url.pathname.startsWith('/files/') || url.pathname === '/google/callback' || url.pathname === '/pair' || url.pathname === '/sandbox.html') return;
  // Network first so updates show up immediately; the cache is only a fallback.
  e.respondWith(fetch(e.request).then(res => {
    if (res.ok && (SHELL.includes(url.pathname) || url.pathname === '/banner' || url.pathname.startsWith('/picture/') || e.request.mode === 'navigate')) {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(e.request.mode === 'navigate' ? '/' : e.request, copy));
    }
    return res;
  }).catch(() => caches.match(e.request.mode === 'navigate' ? '/' : e.request)));
});
