// Keeps Aurora's app shell available offline. Network first, so every new version reaches the device on the
// next open; the libraries (Three.js, Mermaid, math.js, fonts) and the brain's API go straight to the network.
const CACHE = "aurora-app-v8";
const SHELL = ["./", "./index.html", "./aurora-shim.js", "./aurora-jarvis.js", "./manifest.json", "./aurora-192.png", "./aurora-512.png", "./aurora-maskable-512.png", "./apple-touch-icon.png"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  e.respondWith(
    fetch(e.request)
      .then((res) => { if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); } return res; })
      .catch(() => caches.match(e.request).then((hit) => hit || caches.match("./index.html")))
  );
});
