// The real extension (content.js and each site's page part) on a fake Netflix
// or Disney+ page. The bare minimum of a browser: events, querySelector from
// a table, and setInterval by hand (tick).
//
// Usage: node fakestream.js <extension folder> <scenario.json>
// The scenario: {host, path, title, files: [...], steps: ["code", ...]}.
// Each step sees `w` (the page) and returns something that can go to JSON.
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
  removeAttribute(k) { delete this.attrs[k]; }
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
  get childNodes() { return this.children; }
  get isConnected() {
    for (let n = this; n; n = n.parentElement || n.host) if (n === doc.documentElement) return true;
    return false;
  }
  getBoundingClientRect() { return this.box; }
}

const FULL = { left: 0, top: 0, width: 1000, height: 600 };
const doc = new EventTarget();
const nodes = {};                       // selector → element or list
const all = (sel) => [].concat(nodes[sel] || []);
Object.assign(doc, {
  title: sc.title || "",
  documentElement: new El("html"),
  body: new El("body"),
  fullscreenElement: null,
  createElement: (t) => {
    const e = new El(t);
    if (t === "iframe") e.contentWindow = { postMessage: (m, o, ports) => { e.port = ports[0]; w.hellos.push([m, o]); } };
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
const ports = [];                       // what content.js sends to the app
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
  CustomEvent: class extends Event { constructor(t, o) { super(t, o); this.detail = o && o.detail; } },
  MessageChannel: Channel,
  setInterval: (fn, ms) => timers.push({ fn, ms, at: now + ms }),
  clearInterval: (id) => { timers[id - 1].at = Infinity; },
  setTimeout: () => 0,
  clearTimeout: () => {},
  chrome: {
    runtime: { id: "x", getURL: (p) => `chrome-extension://x/${p}`,
      onMessage: { addListener: (fn) => { store.onMessage = fn; } } },
    storage: { local: { get: (d, cb) => cb(d) } },
  },
});
win.window = win;
// what arrives here is the person's, unless the test says that the page made it up
const give = win.dispatchEvent.bind(win);
win.dispatchEvent = (e) => give(Object.defineProperty(e, "isTrusted", { value: !e.madeUp }));

function key(k, inside) {               // inside: the field being typed in, inside a component
  const e = new Event("keydown", { cancelable: true });
  Object.assign(e, { key: k, code: k });
  if (inside) e.composedPath = () => [inside, win];
  win.dispatchEvent(e);
  return e.defaultPrevented;            // true: LinguaMiner kept it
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
  moved: [], focus: [], hellos: [],                 // where the overlay was moved without reloading it; who has the keyboard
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
  css: (id = "linguaminer-hide-subs") => (doc.getElementById(id) || {}).textContent || "",
};
vm.createContext(win);
const results = [];
(async () => {
  let loaded = false;
  for (const step of sc.steps) {
    // the first step prepares the page; then the scripts are loaded
    results.push((await new Function("w", `return (async () => { ${step} })()`)(w)) ?? null);
    if (!loaded) {
      loaded = true;
      for (const f of sc.files) vm.runInContext(fs.readFileSync(path.join(ext, f), "utf8"), win, { filename: f });
    }
  }
  process.stdout.write(JSON.stringify(results));
})().catch((e) => { console.error(e); process.exit(1); });
