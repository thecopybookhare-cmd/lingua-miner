// La extensión de verdad (content.js y la parte de página de cada web) en una
// página de mentira de Netflix o de Disney+. Lo mínimo del navegador: eventos,
// querySelector por una tabla y los setInterval a mano (tick).
//
// Uso: node fakestream.js <carpeta extension> <escenario.json>
// El escenario: {host, path, title, files: [...], steps: ["código", ...]}.
// Cada paso ve `w` (la página) y devuelve algo que se pueda pasar a JSON.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [ext, file] = process.argv.slice(2);
const sc = JSON.parse(fs.readFileSync(file, "utf8"));

class El extends EventTarget {
  constructor(tag) {
    super();
    Object.assign(this, { tagName: tag.toUpperCase(), style: {}, attrs: {}, children: [],
      parentElement: null, textContent: "", box: { left: 0, top: 0, width: 0, height: 0 } });
    this.classList = { contains: (c) => (this.className || "").split(" ").includes(c) };
  }
  setAttribute(k, v) { this.attrs[k] = v; }
  hasAttribute(k) { return k in this.attrs; }
  appendChild(c) { c.remove(); c.parentElement = this; this.children.push(c); return c; }
  remove() {
    if (this.parentElement) this.parentElement.children = this.parentElement.children.filter((x) => x !== this);
    this.parentElement = null;
  }
  contains(o) { for (let n = o; n; n = n.parentElement) if (n === this) return true; return false; }
  closest(sel) { for (let n = this; n; n = n.parentElement) if (n.tagName === sel.toUpperCase()) return n; return null; }
  moveBefore(c) { w.moved.push(this.className || this.tagName); this.appendChild(c); }
  blur() { w.focus.push("blur"); }
  get parentNode() { return this.parentElement; }
  get isConnected() {
    for (let n = this; n; n = n.parentElement || n.host) if (n === doc.documentElement) return true;
    return false;
  }
  getBoundingClientRect() { return this.box; }
}

const FULL = { left: 0, top: 0, width: 1000, height: 600 };
const doc = new EventTarget();
const nodes = {};                       // selector → elemento o lista
const all = (sel) => [].concat(nodes[sel] || []);
Object.assign(doc, {
  title: sc.title || "",
  documentElement: new El("html"),
  body: new El("body"),
  fullscreenElement: null,
  createElement: (t) => {
    const e = new El(t);
    if (t === "iframe") e.contentWindow = { postMessage: (m, o, ports) => { e.port = ports[0]; } };
    return e;
  },
  getElementById: (id) => doc.documentElement.children.find((c) => c.id === id) || null,
  querySelector: (sel) => all(sel)[0] || null,
  querySelectorAll: (sel) => all(sel),
});
doc.documentElement.box = doc.body.box = FULL;
doc.documentElement.appendChild(doc.body);

const win = new EventTarget();
const timers = [];
const ports = [];                       // lo que content.js manda a la app
class Channel {
  constructor() {
    const sent = [];
    this.port1 = { postMessage: (m) => sent.push(JSON.parse(JSON.stringify(m))), close() {}, sent };
    this.port2 = {};
    ports.push(this.port1);
  }
}
let now = 1000;
const store = {};
Object.assign(win, {
  focus: () => w.focus.push("page"),
  document: doc, innerWidth: 1000, innerHeight: 600, URL, console, Set, Map, JSON, Math, Number,
  location: { hostname: sc.host, pathname: sc.path, href: `https://${sc.host}${sc.path}` },
  navigator: { language: "es", clipboard: { writeText: async () => {} } },
  performance: { now: () => now },
  Date: { now: () => now },
  CustomEvent: class extends Event { constructor(t, o) { super(t); this.detail = o && o.detail; } },
  MessageChannel: Channel,
  setInterval: (fn, ms) => { timers.push({ fn, ms, at: now + ms }); },
  setTimeout: () => 0,
  clearTimeout: () => {},
  chrome: {
    runtime: { id: "x", getURL: (p) => `chrome-extension://x/${p}`,
      onMessage: { addListener: (fn) => { store.onMessage = fn; } } },
    storage: { local: { get: (d, cb) => cb(d) } },
  },
});
win.window = win;

function key(k, inside) {               // inside: el campo donde se escribe, dentro de un componente
  const e = new Event("keydown", { cancelable: true });
  Object.assign(e, { key: k, code: k });
  if (inside) e.composedPath = () => [inside, win];
  win.dispatchEvent(e);
  return e.defaultPrevented;            // true: se la quedó LinguaMiner
}
function tick(ms) {
  for (const end = now + ms; now < end;) {
    now += 50;
    if (w.onTime) w.onTime(50);
    for (const t of timers) if (t.at <= now) { t.at += t.ms; t.fn(); }
  }
}
const frame = () => {
  const find = (n) => (n.tagName === "IFRAME" ? n : n.children.map(find).find(Boolean));
  return find(doc.documentElement) || null;
};
const w = {
  moved: [], focus: [],                 // a dónde se movió la capa sin recargarla; quién tiene el teclado
  win, doc, nodes, El, FULL, tick, key, frame, location: win.location, store,
  video(over = {}) {
    const v = new El("video");
    v.calls = [];
    Object.assign(v, { currentTime: 0, duration: 100, paused: true, playbackRate: 1, readyState: 4,
      play() { v.calls.push("play"); v.paused = false; return Promise.resolve(); },
      pause() { v.calls.push("pause"); v.paused = true; } }, over);
    return v;
  },
  load() { frame().dispatchEvent(new Event("load")); },
  app(m) { ports[ports.length - 1].onmessage({ data: m }); },
  sent: (type) => ports.flatMap((p) => p.sent).filter((m) => !type || m.type === type),
  css: () => (doc.getElementById("linguaminer-hide-subs") || {}).textContent || "",
};
vm.createContext(win);
const results = [];
(async () => {
  let loaded = false;
  for (const step of sc.steps) {
    // el primer paso prepara la página; después se cargan los scripts
    results.push((await new Function("w", `return (async () => { ${step} })()`)(w)) ?? null);
    if (!loaded) {
      loaded = true;
      for (const f of sc.files) vm.runInContext(fs.readFileSync(path.join(ext, f), "utf8"), win, { filename: f });
    }
  }
  process.stdout.write(JSON.stringify(results));
})().catch((e) => { console.error(e); process.exit(1); });
