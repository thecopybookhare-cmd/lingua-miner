// A fake browser for testing the interface in node, without a browser.
//
// Loads the scripts of index.html, in their order, on a permissive
// DOM: getElementById returns an element that accepts any property or
// method, and its initial `hidden` attribute is the one in index.html. HTML
// assigned to innerHTML is not parsed: the test reads it as is.
//
// The test provides the server (real responses, taken from the app with
// TestClient). A GET goes by its path ("/api/settings"); everything else, by
// method and path ("POST /api/settings"), because saving doesn't return what
// reading does. A POST with no response set answers with an error, like a
// failing server, and shows up in `unanswered`: repeating the GET one made the
// page save the base language of the first launch over and over. The paths in
// `hold` wait for a {"reply": path} step: that sets the order they arrive in.
// An {"eval": code} step runs inside the page as the body of an async
// function; what it hands back with `return` shows up in `results`.
//
// Usage: node fakebrowser.js <static folder> <scenario.json>  → JSON on stdout
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [STATIC, SCENARIO] = process.argv.slice(2);
const { responses, hold, steps, search = "" } = JSON.parse(fs.readFileSync(SCENARIO, "utf8"));

const html = fs.readFileSync(path.join(STATIC, "index.html"), "utf8");
const HIDDEN = new Set();
for (const m of html.matchAll(/<[a-z][^>]*\bid="([^"]+)"[^>]*>/g))
  if (/\shidden[\s>=]/.test(m[0])) HIDDEN.add(m[1]);

// any property exists, any call works; it is not a promise
function anything() {
  const store = new Map();
  return new Proxy(function () {}, {
    get(_t, k) {
      if (store.has(k)) return store.get(k);
      if (k === Symbol.iterator) return function* () {};
      if (k === Symbol.toPrimitive) return (hint) => (hint === "number" ? 0 : "");
      if (k === "then") return undefined;
      if (k === "length") return 0;
      const v = anything();
      store.set(k, v);
      return v;
    },
    set(_t, k, v) { store.set(k, v); return true; },
    apply: () => anything(),
    construct: () => anything(),
  });
}

function element(id) {
  return Object.assign(anything(), {
    id, hidden: HIDDEN.has(id), value: "", checked: false, disabled: false,
    textContent: "", innerHTML: "", title: "", children: [], dataset: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    style: { setProperty() {} },
    // whatever is inside an element of index.html is taken as present
    querySelectorAll: () => [], querySelector: () => element(""),
    addEventListener() {}, removeEventListener() {},
  });
}
const ELEMENTS = new Map();
function byId(id) {
  if (!ELEMENTS.has(id)) ELEMENTS.set(id, element(id));
  return ELEMENTS.get(id);
}

const waiting = [];                 // held requests: {route, answer}
const errors = [];
const unanswered = [];              // "POST /path" that the test did not answer
const route = (url, opts) => {
  const path = String(url).split("?")[0];
  const method = String((opts && opts.method) || "GET").toUpperCase();
  return method === "GET" ? path : `${method} ${path}`;
};
const sandbox = {
  console, URL, URLSearchParams, EventTarget, Intl, TextEncoder, TextDecoder, btoa, atob,
  Event,                              // node's one: RemoteVideo (embed.js) really dispatches them
  performance: { now: () => performance.now() }, FormData: class {}, Blob: class {},
  MutationObserver: class { observe() {} disconnect() {} },
  ResizeObserver: class { observe() {} disconnect() {} },
  // timers don't keep the process alive; the app's intervals (Anki every
  // 15 s, states every 10 min) don't fire
  setTimeout: (f, ms, ...a) => setTimeout(f, ms, ...a).unref(),
  clearTimeout, setInterval: () => 0, clearInterval() {},
  requestAnimationFrame: () => 0, cancelAnimationFrame() {},
  location: { search, hostname: "127.0.0.1", protocol: "http:",
    origin: "http://127.0.0.1:8977", href: "http://127.0.0.1:8977/" },
  navigator: { languages: ["es-ES"], language: "es-ES", userAgent: "node" },
  localStorage: {
    m: new Map(),
    getItem(k) { return this.m.has(k) ? this.m.get(k) : null; },
    setItem(k, v) { this.m.set(k, String(v)); },
    removeItem(k) { this.m.delete(k); },
  },
  innerWidth: 1280, innerHeight: 800,
  history: { pushState() {}, replaceState() {}, back() {}, state: null },
  matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }),
  addEventListener() {}, removeEventListener() {},
  getSelection: () => ({ toString: () => "" }),
  document: {
    getElementById: byId,
    querySelectorAll: () => [], querySelector: () => null,
    addEventListener() {}, removeEventListener() {},
    createElement: () => element(""),
    body: element("body"), documentElement: element("html"),
  },
  fetch(url, opts) {
    return new Promise((resolve) => {
      const r = route(url, opts);
      let body = responses[r];
      if (body === undefined && r.includes(" ")) {
        unanswered.push(r);
        body = { error: "sin respuesta en la prueba", error_key: "err.test" };
      }
      // the JSON is parsed inside the page: its arrays are the page's own
      const answer = () => resolve({
        ok: true, status: 200, json: async () => parse(JSON.stringify(body ?? {})),
      });
      if (hold.includes(r)) waiting.push({ route: r, answer });
      else answer();
    });
  },
};
sandbox.window = sandbox;
sandbox.parent = sandbox;
vm.createContext(sandbox);
const parse = vm.runInContext("JSON.parse", sandbox);
process.on("unhandledRejection", (e) => errors.push(String((e && e.stack) || e)));

// the same scripts as index.html, in their order
const SCRIPTS = [...html.matchAll(/<script src="\/([\w.-]+\.js)/g)].map((m) => m[1]);
for (const f of SCRIPTS) {
  try {
    vm.runInContext(fs.readFileSync(path.join(STATIC, f), "utf8"), sandbox, { filename: f });
  } catch (e) {
    errors.push(`${f}: ${(e && e.stack) || e}`);
  }
}

const settle = async () => {          // let the promises in flight finish
  for (let i = 0; i < 30; i++) await new Promise((r) => setImmediate(r));
};

(async () => {
  const results = [];
  await settle();
  for (const step of steps) {
    if (step.reply) {
      const i = waiting.findIndex((w) => w.route === step.reply);
      if (i < 0) errors.push(`nadie pidió ${step.reply}`);
      else waiting.splice(i, 1)[0].answer();
    } else {
      try {
        const run = vm.runInContext(`(async () => {\n${step.eval}\n})()`, sandbox);
        results.push(await run);
      } catch (e) {
        errors.push(`eval: ${(e && e.stack) || e}`);
        results.push(null);
      }
    }
    await settle();
  }
  process.stdout.write(JSON.stringify({ results, errors, unanswered }));
  process.exit(0);
})();
