// Service worker de NutriScan CO: guarda la "cáscara" de la app (página, íconos y
// lector de códigos) para que abra rápido y aun sin conexión. Las consultas de
// productos siempre van a la red, porque necesitan la API.
const CACHE = "nutriscan-v2";
const CASCARA = ["/", "/manifest.webmanifest", "/static/vendor/zxing.min.js",
                 "/static/icono-192.png", "/static/icono-512.png", "/static/apple-touch-icon.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CASCARA)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/producto/")) {
    e.respondWith(fetch(e.request).catch(() => new Response(
      JSON.stringify({ detail: "Sin conexión: la consulta necesita internet." }),
      { status: 503, headers: { "Content-Type": "application/json" } })));
    return;
  }
  // Primero la red (para ver siempre la última versión); si falla, la copia guardada.
  e.respondWith(fetch(e.request)
    .then((r) => { const copia = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia)); return r; })
    .catch(() => caches.match(e.request)));
});
