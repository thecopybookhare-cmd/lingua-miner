// LinguaMiner incrustado sobre Netflix (?embed=netflix) o Disney+ (?embed=disney).
// Lo que sigue dice Netflix, que fue la primera; vale para las dos.
//
// La extensión de LinguaMiner monta esta misma página en un iframe
// transparente encima del reproductor de Netflix. Aquí `V` no es un <video>:
// es un RemoteVideo que refleja el vídeo de Netflix (la extensión manda su
// estado cada 100 ms) y le devuelve las órdenes (reproducir, pausar, saltar).
// Así el reproductor de la app —subtítulo, popup, editor, auto-pausa, teclas—
// corre con su código de siempre. Ver docs/specs/2026-11-29-netflix-overlay-design.md.
//
// Se carga entre i18n.js y app.js: app.js usa EMBED y RemoteVideo al cargar;
// lo de aquí usa las funciones de app.js solo al ejecutarse.

// seekMs: lo que puede tardar un salto en verse (Disney+ vuelve a cargar)
const EMBED_SITES = { netflix: { name: "Netflix", seekMs: 2500 },
                      disney: { name: "Disney+", seekMs: 10000, slow: true } };
const EMBED_ID = new URLSearchParams(location.search).get("embed");
const EMBED = Object.hasOwn(EMBED_SITES, EMBED_ID || "");
const EMBED_SITE = EMBED_SITES[EMBED ? EMBED_ID : "netflix"];
let EMBED_ORIGIN = null;          // origen de la página de la extensión (el padre)

function embedPost(msg) {
  if (EMBED && EMBED_ORIGIN) window.parent.postMessage(msg, EMBED_ORIGIN);
}

class RemoteVideo extends EventTarget {
  constructor() {
    super();
    this._t = 0;
    this._dur = NaN;
    this._rate = 1;
    this._stamp = 0;
    this._confirmed = true;       // pausado, según el último estado de Netflix
    this._want = null;            // {paused, until}: una orden todavía en camino
    this._seekTo = null;
    this._seekAt = 0;
    this._from = 0;               // de dónde salió ese salto
    this._away = 0;               // estados seguidos en un tercer sitio
    this._hold = null;            // salto mínimo omitido en pausa: se finge hecho
    this.src = "";
  }

  _fire(type) { this.dispatchEvent(new Event(type)); }

  get paused() { return this._want ? this._want.paused : this._confirmed; }
  get duration() { return this._dur; }

  get currentTime() {
    if (this._seekTo !== null) return this._seekTo;
    if (this.paused) return this._t;
    // entre dos estados (100 ms) el tiempo sigue corriendo; sin pasarse
    const ahead = ((performance.now() - this._stamp) / 1000) * this._rate;
    return this._t + Math.min(0.25, Math.max(0, ahead));
  }

  set currentTime(v) {
    v = Math.max(0, Number(v) || 0);
    // La auto-pausa recoloca unas décimas al final de la línea. En Netflix
    // cada salto vuelve a cargar el vídeo, así que en pausa no se salta por
    // menos de un cuarto de segundo.
    if (this.paused && Math.abs(v - this.currentTime) < 0.25) {
      // pero la app tiene que verlo hecho: si no, tras la auto-pausa el
      // vídeo queda unas centésimas después de la línea y el subtítulo se borra
      this._hold = v;
      this._t = v;
      return;
    }
    this._hold = null;
    this._from = this.currentTime;
    this._away = 0;
    this._seekTo = v;
    this._seekAt = performance.now();
    this._t = v;
    embedPost({ type: "cmd", op: "seek", t: v });
  }

  get playbackRate() { return this._rate; }
  set playbackRate(r) {
    this._rate = Number(r) || 1;
    embedPost({ type: "cmd", op: "rate", r: this._rate });
  }

  play() {
    this._hold = null;
    this._t = this.currentTime;
    this._stamp = performance.now();
    this._want = { paused: false, until: performance.now() + 1500 };
    embedPost({ type: "cmd", op: "play" });
    return Promise.resolve();
  }

  pause() {
    this._t = this.currentTime;
    this._stamp = performance.now();
    this._want = { paused: true, until: performance.now() + 1500 };
    embedPost({ type: "cmd", op: "pause" });
  }

  // la web no pudo saltar: el vídeo sigue donde estaba
  seekFailed() { this._seekTo = null; }

  // lo que un <video> tiene y aquí no significa nada
  removeAttribute() {}
  load() {}
  canPlayType() { return ""; }

  // Estado que manda la extensión: {t, paused, dur, rate}. Los eventos salen
  // en el orden de un <video>: primero play/pause y seeked, después
  // timeupdate (la auto-pausa de app.js depende de ese orden).
  onState(s) {
    const now = performance.now();
    const t = Number(s.t) || 0;
    const paused = !!s.paused;
    if (Number.isFinite(s.dur) && s.dur > 0 && s.dur !== this._dur) {
      this._dur = s.dur;
      this._fire("loadedmetadata");
      this._fire("durationchange");
    }
    if (s.rate) this._rate = s.rate;
    let seeked = false;
    if (this._seekTo !== null) {
      // Donde un salto puede tardar: ni sigue donde estaba ni llega, así que se
      // cambió por otro (su barra). Tres veces seguidas, por si es de paso.
      const gone = (now - this._seekAt) / 1000 * Math.max(1, this._rate);
      const still = t > this._from - 1.5 && t < this._from + gone + 1.5;
      this._away = EMBED_SITE.slow && !still ? this._away + 1 : 0;
      if (Math.abs(t - this._seekTo) < 0.6 || this._away >= 3 || now - this._seekAt > EMBED_SITE.seekMs) {
        this._seekTo = null;
        seeked = true;
      }
    } else if (Math.abs(t - this.currentTime) > 1.5) {
      seeked = true;               // un salto que no pidió la app (la barra de Netflix)
    }
    if (this._hold !== null && !(paused && Math.abs(t - this._hold) < 0.5)) this._hold = null;
    if (this._seekTo === null) this._t = this._hold !== null ? this._hold : t;
    this._stamp = now;
    if (this._want && (paused === this._want.paused || now > this._want.until)) this._want = null;
    const changed = paused !== this._confirmed;
    this._confirmed = paused;
    if (changed && !this._want) this._fire(paused ? "pause" : "play");
    if (seeked) this._fire("seeked");
    if (!this.paused || changed || seeked) this._fire("timeupdate");
  }
}

// ---------- el resto solo existe incrustado ----------
let NF_CAPTURING = false;         // asbplayer está grabando una línea: sin auto-pausa
let EMBED_RECTS = [], EMBED_LAST_ZONES = "", EMBED_LAST_KEYS = "", EMBED_RELEASED = 0;
let EMBED_PX = -1, EMBED_PY = -1;      // último sitio del puntero dentro de la capa
let EMBED_EP = "", EMBED_TITLE = "", EMBED_RETRY = null;
let EMBED_OLD = null, EMBED_OLD_UNTIL = 0;   // sesión del episodio anterior

function embedNote(key, ...args) {
  const el = document.getElementById("embed-note");
  if (!el) return;
  el.textContent = key ? t(key, ...args) : "";
  el.hidden = !key;
}

// Antes de una tarjeta: asbplayer graba la línea (la reproduce una vez) y
// devuelve su audio y su imagen. null si no pudo; la tarjeta sale igual.
// asbplayer graba la pestaña tal como se ve: mientras graba, la capa entera
// se esconde (clase nf-rec). En la prueba real, la línea con las palabras
// marcadas y el aviso «Grabando…» salían en la imagen de la tarjeta.
async function nfCapture(i) {
  if (!SESSION) return null;
  NF_CAPTURING = true;
  document.documentElement.classList.add("nf-rec");
  embedReport();                  // suelta el puntero: lo que se ve es Netflix
  try {
    const r = await api("/api/asbplayer/capture", {
      method: "POST",
      body: JSON.stringify({ session_id: SESSION.id, segment_index: i }),
    });
    if (!r || r.error) { toast(errMsg(r, t("err.asb_offline")), "err"); return null; }
    const seg = SEGS[r.segment_index];
    if (seg) { seg.audio_file = r.audio_file; seg.image_file = r.image_file; }
    // asbplayer grabó la ventana entera: la tarjeta irá a pocos fps. Después
    // de los avisos de la tarjeta, que si no lo taparían enseguida.
    if (r.image_warning)
      setTimeout(() => toast(t("ts.big_image", r.image_warning), "err", null, 10000), 3000);
    return r;
  } catch (e) {
    return null;
  } finally {
    NF_CAPTURING = false;
    document.documentElement.classList.remove("nf-rec");
  }
}

async function embedOpen() {
  clearTimeout(EMBED_RETRY);
  const again = (ms) => { EMBED_RETRY = setTimeout(embedOpen, ms); };
  let r = null;
  try {
    r = await api("/api/asbplayer/open", {
      method: "POST",
      body: JSON.stringify({ site: EMBED_ID, title: EMBED_TITLE }),
    });
  } catch (e) {
    embedNote("embed.lm_offline");          // el servidor se reinicia o se cerró
    again(3000);
    return;
  }
  if (!r || r.error) {
    const offline = !r || r.error_key === "err.asb_offline";
    embedNote(offline ? "embed.asb_offline" : "embed.waiting_subs", ASB_PICK, EMBED_SITE.name);
    again(offline ? 3000 : 2000);
    return;
  }
  // episodio nuevo: asbplayer tarda un momento en cargar su pista
  if (r.session_id === EMBED_OLD && Date.now() < EMBED_OLD_UNTIL) {
    embedNote("embed.waiting_subs", ASB_PICK, EMBED_SITE.name);
    again(2000);
    return;
  }
  EMBED_OLD = null;
  embedNote("");
  if (SESSION?.id !== r.session_id || !SEGS.length) await openSession(r.session_id);
  // la línea de donde está Netflix ahora: con el vídeo en pausa no llegaría
  // otro timeupdate hasta reproducir o saltar
  V.dispatchEvent(new Event("timeupdate"));
  embedPost({ type: "session", title: SESSION?.title || "" });
}

function embedEpisode(d) {
  const id = String(d.id || "");
  if (id && id === EMBED_EP) return;
  const first = !EMBED_EP;
  EMBED_EP = id;
  EMBED_TITLE = String(d.title || "");
  if (!first && SESSION) {
    EMBED_OLD = SESSION.id;
    // En Disney+ la pista se elige a mano, sin prisa, y su archivo lleva el
    // nombre del episodio: la misma sesión es siempre la del anterior.
    EMBED_OLD_UNTIL = EMBED_SITE.slow ? Infinity : Date.now() + 60000;
    // sus líneas ya no valen: mientras, los subtítulos de la web
    closeCard();
    closePopup();
    SEG_GEN++;                    // una traducción en camino es de la lista vieja
    SEGS = [];
    CUR = -1;
    renderOverlay();
    embedPost({ type: "waiting" });
  }
  embedOpen();
}

const EMBED_ZONES = ["overlay-ca", "overlay-es", "word-pop", "card-panel", "side-panel",
  "help-view", "conj-view", "toast", "embed-note", "nf-bar"];

// ---------- la barra de comprensión: baja al llevar el ratón arriba ----------
// content.js avisa («top») cuando el puntero entra o sale de la franja de
// arriba de Netflix. Visible, la barra es zona de la app: el puntero sobre ella
// ya no es de Netflix, y lo sigue el pointermove de initEmbed.
const NFB_BAND = 90;              // px: la franja de arriba (la misma que content.js)
const NFB_HIDE_MS = 1000;
let NFB_TIMER = null;
let NFB_WANT = false;             // el ratón está arriba: si aún no hay datos, baja al tenerlos

function nfBarInside(x, y) {
  const bar = document.getElementById("nf-bar");
  if (!bar || !bar.classList.contains("show") || x < 0) return false;
  const r = bar.getBoundingClientRect();
  return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
}

function nfBarHover(on) {
  const bar = document.getElementById("nf-bar");
  if (!bar) return;
  clearTimeout(NFB_TIMER);
  NFB_WANT = on;
  if (on) { if (!bar.hidden) bar.classList.add("show"); return; }
  NFB_TIMER = setTimeout(() => {
    if (!nfBarInside(EMBED_PX, EMBED_PY)) bar.classList.remove("show");
  }, NFB_HIDE_MS);
}

// El puntero sobre la capa (una zona de la app) no lo ve content.js. Pasa al
// bajar la barra: su zona cruza un instante bajo el puntero quieto y la capa
// se queda con él; el siguiente movimiento solo llega aquí. Aquí la barra
// solo se mantiene (sobre ella, o aún arriba) o se esconde: bajarla es cosa de
// content.js, con el puntero sobre Netflix. Si no, bajaba también al pasar
// por arriba de la lista (G), del editor o de la ayuda, y les quitaba clics.
function nfBarFollow(x, y) {
  const want = nfBarInside(x, y) || (NFB_WANT && y < NFB_BAND);
  if (want !== NFB_WANT) nfBarHover(want);
}

function embedRect(el) {
  if (!el || el.hidden) return null;
  // escondida arriba no cuenta: si no, robaría clics a la barra de Netflix
  if (el.id === "nf-bar" && !el.classList.contains("show")) return null;
  const cs = getComputedStyle(el);
  if (cs.display === "none" || cs.visibility === "hidden") return null;
  const r = el.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) };
}

function embedZones() {
  // grabando (nf-rec): no se ve nada de la app, así que nada atrapa el ratón
  if (document.documentElement.classList.contains("nf-rec")) return { rects: [], modal: false };
  const rects = EMBED_ZONES.map((id) => embedRect(document.getElementById(id))).filter(Boolean);
  const open = (id) => !document.getElementById(id).hidden;
  const modal = !!((POP && PINNED && open("word-pop")) || open("card-panel")
    || open("side-panel") || open("help-view") || open("conj-view"));
  return { rects, modal };
}

function embedKeys() {
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  const list = new Set([...Object.values(km), " ", "ArrowLeft", "ArrowRight", "ArrowUp",
    "ArrowDown", "1", "2", "3", "4", "5", "[", "]", "k", "?", "Escape"]);
  if (!document.getElementById("card-panel").hidden) list.add("Enter");
  return { list: [...list], fsKey: km.fullscreen || "f" };
}

function embedReport() {
  if (!EMBED_ORIGIN) return;
  const z = embedZones();
  EMBED_RECTS = z.rects;
  const zs = JSON.stringify(z);
  if (zs !== EMBED_LAST_ZONES) {
    EMBED_LAST_ZONES = zs;
    embedPost({ type: "zones", ...z });
    // se cerró lo que había bajo el puntero quieto: el próximo clic es de Netflix
    if (EMBED_PX >= 0 && !embedInside(EMBED_PX, EMBED_PY)) embedRelease();
  }
  const k = embedKeys();
  const ks = JSON.stringify(k);
  if (ks !== EMBED_LAST_KEYS) { EMBED_LAST_KEYS = ks; embedPost({ type: "keys", ...k }); }
}

function embedInside(x, y) {
  return EMBED_RECTS.some((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h);
}

// el puntero salió de lo que es de la app: que los clics vuelvan a Netflix
function embedRelease() {
  const now = performance.now();
  if (now - EMBED_RELEASED < 100) return;
  EMBED_RELEASED = now;
  // sin la capa, el puntero ya no pasa por aquí: su última posición caduca
  EMBED_PX = EMBED_PY = -1;
  embedPost({ type: "release" });
}

// La extensión que necesita esta versión de la app. Tras actualizar
// LinguaMiner, Chrome sigue con el content.js de antes hasta que se recarga la
// extensión: sin esto, lo nuevo (la barra de comprensión) no aparecería y
// nadie sabría por qué. Solo sube a una versión que la Chrome Web Store ya
// publicó (app/config.py; lo vigila tests/test_store.py). Los mensajes que la
// app no conoce los ignora, así que una extensión más nueva no estorba.
const EXT_MIN = "1.44.0";
let EMBED_EXT_WARNED = false;

function verLess(a, b) {
  const pa = a.split(".").map((n) => parseInt(n, 10) || 0);
  const pb = b.split(".").map((n) => parseInt(n, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) < (pb[i] || 0);
  }
  return false;
}

// install: cómo se instaló. Vacío en las extensiones de antes de la tienda,
// que eran todas de la carpeta.
function embedCheckExt(ext, install) {
  if (EMBED_EXT_WARNED || (ext && !verLess(ext, EXT_MIN))) return;
  EMBED_EXT_WARNED = true;
  const folder = !install || install === "development";
  toast(t(folder ? "embed.ext_old" : "embed.ext_old_store"), "err", { label: t("embed.copy_ext"), fn: () => {
    const text = "chrome://extensions";
    if (!document.hasFocus()) embedPost({ type: "cmd", op: "copy", text });
    else navigator.clipboard?.writeText(text).catch(() => embedPost({ type: "cmd", op: "copy", text }));
    toast(t("ts.copied"), "ok");
  } });
}

function embedOnMessage(e) {
  if (e.source !== window.parent) return;
  const d = e.data;
  if (!d || typeof d !== "object") return;
  if (d.type === "hello") {
    EMBED_ORIGIN = e.origin;                 // desde aquí, solo a ese origen
    EMBED_LAST_ZONES = EMBED_LAST_KEYS = "";
    embedReport();
    embedCheckExt(String(d.ext || ""), String(d.install || ""));
    return;
  }
  if (!EMBED_ORIGIN || e.origin !== EMBED_ORIGIN) return;
  switch (d.type) {
    case "state":
      V.onState(d);
      break;
    case "key":
      document.dispatchEvent(new KeyboardEvent("keydown", {
        key: String(d.key || ""), code: String(d.code || ""), shiftKey: !!d.shiftKey,
        altKey: !!d.altKey, ctrlKey: !!d.ctrlKey, metaKey: !!d.metaKey,
        bubbles: true, cancelable: true,
      }));
      break;
    case "episode":
      embedEpisode(d);
      break;
    case "click-at": {
      // un clic que cayó en Netflix pero era sobre la línea (ver content.js)
      const el = document.elementFromPoint(Number(d.x) || 0, Number(d.y) || 0);
      if (el) el.click();
      break;
    }
    case "top":
      nfBarHover(!!d.on);
      break;
    case "outside-click":
      closePopup();
      document.getElementById("help-view").hidden = true;
      document.getElementById("conj-view").hidden = true;
      break;
    case "seek-failed":
      V.seekFailed();
      toast(t("embed.no_seek", EMBED_SITE.name), "err");
      break;
  }
}

function initEmbed() {
  document.body.classList.add("embed");
  window.addEventListener("message", embedOnMessage);
  for (const type of ["pointermove", "pointerdown"]) {
    document.addEventListener(type, (e) => {
      EMBED_PX = e.clientX;
      EMBED_PY = e.clientY;
      if (type === "pointermove") nfBarFollow(e.clientX, e.clientY);
      if (type === "pointermove" && !embedInside(e.clientX, e.clientY)) embedRelease();
    }, true);
  }
  document.documentElement.addEventListener("mouseleave", embedRelease);
  setInterval(embedReport, 200);
  // «estoy viva»: la página de la extensión contesta con hello. No lleva
  // datos, así que puede ir a cualquier origen.
  window.parent.postMessage({ type: "alive" }, "*");
}

if (EMBED) {
  document.documentElement.classList.add("embed");
  document.addEventListener("DOMContentLoaded", initEmbed);
}
