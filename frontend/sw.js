const CACHE_NAME = "orca-agents-v6";
const SHELL_ASSETS = [
  "/",
  "/index.html",
  "/css/styles.css",
  "/css/ops.css",
  "/js/i18n.js",
  "/js/core.js",
  "/js/board.js",
  "/js/console.js",
  "/js/bulletins.js",
  "/js/lab.js",
  "/js/knowledge.js",
  "/js/evaluation.js",
  "/js/ops.js",
  "/js/app.js",
  "/manifest.json",
  "/assets/india_coastline.geojson",
  "/assets/icon-192.png",
  "/assets/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);

  // Cache-first for map tiles so previously viewed coastal tiles work offline
  if (url.hostname.includes("arcgisonline.com")) {
    event.respondWith(
      caches.match(event.request).then((cached) =>
        cached || fetch(event.request).then((res) => {
          if (res.ok) {
            const clone = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return res;
        }).catch(() => cached)
      )
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  // Network-first with cache fallback for shell & /api/*
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        if (res.ok) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return res;
      })
      .catch(() => caches.match(event.request))
  );
});
