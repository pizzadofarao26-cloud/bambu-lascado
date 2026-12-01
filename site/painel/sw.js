// Olho do Admin: guarda a tela do app para abrir rápido. Os dados (relatos, visitas)
// vêm sempre do Supabase, ao vivo; nada disso fica guardado aqui.
const CACHE = "oc-admin-v2";
const BASE = ["./", "manifest.webmanifest", "icone-192.png", "../img/simbolo.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(BASE)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith("oc-admin") && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.startsWith("/painel/")) return;
  e.respondWith(fetch(e.request).then(r => {
    const copia = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copia)); return r;
  }).catch(() => caches.match(e.request, {ignoreSearch: true})));
});
