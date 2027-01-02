// LinguaMiner service worker. It makes the web app an installable PWA and gives
// an offline start of the "shell". It never caches /api/ or /media/ (dynamic and
// heavy). CACHE is tied to the pyproject version (test_assets guarantees it).
const CACHE = "linguaminer-2.1.1";
const SHELL = [
  "/",
  "/index.html",
  "/app.js",
  "/nav.js",
  "/embed.js",
  "/embed-web.js",
  "/i18n.js",
  "/segmap.js",
  "/sync.js",
  "/opensubs.js",
  "/other-language.js",
  "/explain.js",
  "/keys.js",
  "/lang-menu.js",
  "/cards.js",
  "/best.js",
  "/old-cards.js",
  "/compare.js",
  "/dictation.js",
  "/charts.js",
  "/pages.js",
  "/guide.js",
  "/style.css",
  "/favicon.png",
  "/manifest.webmanifest",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;          // same origin only
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/media/")) return;

  // Navigations: network first, cached index.html as offline fallback.
  if (req.mode === "navigate") {
    e.respondWith(
      fetch(req, { cache: "no-cache" })
        .then((res) => {
          const copy = res.clone();        // now: once the page reads it, it can't be copied
          caches.open(CACHE).then((c) => c.put("/index.html", copy));
          return res;
        })
        .catch(() => caches.match("/index.html").then((r) => r || caches.match("/")))
    );
    return;
  }

  // Static assets: network FIRST (the server is local → no real latency), with
  // no-cache to skip the browser's HTTP cache; the SW cache is only an offline
  // fallback. It used to be stale-while-revalidate and the first start after
  // updating served the old shell; the ?v= wasn't enough.
  e.respondWith(
    fetch(req, { cache: "no-cache" })
      .then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(url.pathname, copy));
        }
        return res;
      })
      .catch(() =>
        caches.match(req, { ignoreSearch: true })
          .then((r) => r || Response.error()))
  );
});
