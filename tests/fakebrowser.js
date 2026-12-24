// Un navegador de mentira para probar la interfaz en node, sin navegador.
//
// Carga los scripts de index.html, en su orden, sobre un DOM
// permisivo: getElementById da un elemento que acepta cualquier propiedad o
// método, y su atributo `hidden` de partida es el de index.html. El HTML que
// se asigna a innerHTML no se interpreta: el test lo lee tal cual.
//
// El servidor lo pone el test (respuestas reales, sacadas de la app con
// TestClient). Un GET va por su ruta («/api/settings»); lo demás, por método
// y ruta («POST /api/settings»), porque guardar no devuelve lo mismo que leer.
// Un POST sin respuesta puesta contesta un error, como un servidor que falla,
// y sale en `unanswered`: repetir la del GET hacía que la página guardara sin
// parar el idioma base del primer arranque. Las rutas de `hold` esperan a un
// paso {"reply": ruta}: así se decide en qué orden llegan. Un paso {"eval":
// código} corre dentro de la página como cuerpo de una función async; lo que
// devuelve con `return` sale en `results`.
//
// Uso: node fakebrowser.js <carpeta static> <escenario.json>  → JSON por stdout
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [STATIC, SCENARIO] = process.argv.slice(2);
const { responses, hold, steps, search = "" } = JSON.parse(fs.readFileSync(SCENARIO, "utf8"));

const html = fs.readFileSync(path.join(STATIC, "index.html"), "utf8");
const HIDDEN = new Set();
for (const m of html.matchAll(/<[a-z][^>]*\bid="([^"]+)"[^>]*>/g))
  if (/\shidden[\s>=]/.test(m[0])) HIDDEN.add(m[1]);

// cualquier propiedad existe, cualquier llamada vale; no es una promesa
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
    // lo de dentro de un elemento de index.html se da por presente
    querySelectorAll: () => [], querySelector: () => element(""),
    addEventListener() {}, removeEventListener() {},
  });
}
const ELEMENTS = new Map();
function byId(id) {
  if (!ELEMENTS.has(id)) ELEMENTS.set(id, element(id));
  return ELEMENTS.get(id);
}

const waiting = [];                 // peticiones retenidas: {route, answer}
const errors = [];
const unanswered = [];              // «POST /ruta» que el test no contestó
const route = (url, opts) => {
  const path = String(url).split("?")[0];
  const method = String((opts && opts.method) || "GET").toUpperCase();
  return method === "GET" ? path : `${method} ${path}`;
};
const sandbox = {
  console, URL, URLSearchParams, EventTarget, Intl,
  Event,                              // el de node: RemoteVideo (embed.js) los reparte de verdad
  performance: { now: () => performance.now() }, FormData: class {}, Blob: class {},
  MutationObserver: class { observe() {} disconnect() {} },
  ResizeObserver: class { observe() {} disconnect() {} },
  // los temporizadores no mantienen vivo el proceso; los intervalos de la
  // app (Anki cada 15 s, estados cada 10 min) no se disparan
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
      // el JSON se interpreta dentro de la página: sus arrays son los suyos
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

// los mismos scripts que index.html, en su orden
const SCRIPTS = [...html.matchAll(/<script src="\/([\w.-]+\.js)/g)].map((m) => m[1]);
for (const f of SCRIPTS) {
  try {
    vm.runInContext(fs.readFileSync(path.join(STATIC, f), "utf8"), sandbox, { filename: f });
  } catch (e) {
    errors.push(`${f}: ${(e && e.stack) || e}`);
  }
}

const settle = async () => {          // que terminen las promesas en marcha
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
