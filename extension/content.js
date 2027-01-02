// The LinguaMiner extension: content script (isolated world of the site where the
// show plays: Netflix or Disney+; what is specific to each is in NETFLIX and DISNEY.
// On any other page it arrives after a click on the icon, with web-site.js).
//
// It mounts a transparent iframe with LinguaMiner over the player (through
// overlay.html, an extension page), passes it the state of the <video> and the
// keys, and carries out its commands: play, pause, seek, fullscreen, copy, and
// recording the line of a card (record.js). It also passes it the subtitles that
// page-subs.js, page-disney-subs.js or page-web-subs.js reads.
(() => {
  // with two copies installed (the folder one and the store one) the first to
  // arrive stays: otherwise there would be two overlays and each key would count
  // twice
  const ROOT = document.documentElement;
  if (ROOT.hasAttribute("data-linguaminer")) return;
  ROOT.setAttribute("data-linguaminer", chrome.runtime.id);

  const OVERLAY = chrome.runtime.getURL("overlay.html");
  const EXT_ORIGIN = new URL(OVERLAY, location.href).origin;

  // ---------- what is specific to each site ----------
  const inPath = (re) => (re.exec(location.pathname) || [])[1] || "";
  // the text of each part on its own: Netflix leaves no space between the show, «E9»
  // and the episode's name
  const words = (n) => (n.childNodes.length ? [...n.childNodes].map(words).join(" ") : n.textContent);
  const oneLine = (txt) => (txt || "").replace(/\s+/g, " ").trim();
  const ask = (name, detail) => document.dispatchEvent(new CustomEvent(`linguaminer:${name}`, { detail }));

  // the outermost ancestor of the video that fills the whole window: inside it the
  // iframe also shows in Netflix's fullscreen
  function outermost(v) {
    let best = document.body;
    for (let el = v.parentElement; el && el !== document.body; el = el.parentElement) {
      const r = el.getBoundingClientRect();
      if (r.width >= innerWidth - 2 && r.height >= innerHeight - 2) best = el;
    }
    return best || document.documentElement;
  }

  const NETFLIX = {
    id: "netflix",
    name: "Netflix",
    episode: () => inPath(/^\/watch\/(\d+)/),
    title() {
      const el = document.querySelector('[data-uia="video-title"]');
      return oneLine((el && words(el)) || document.title);
    },
    video: () => document.querySelector("video"),
    clock: (v) => ({ t: v.currentTime, dur: v.duration }),
    play: (v) => { v.play().catch(() => {}); },
    pause: (v) => v.pause(),
    seek: (_v, t) => ask("seek", Math.round(t * 1000)),
    subsCss: ".player-timedtext { display: none !important; }",
    home: outermost,
    fullscreen: '[data-uia="control-fullscreen-enter"]',
    ad: () => false,
  };

  let disneyClock = null;
  const DISNEY = {
    id: "disney",
    name: "Disney+",
    // /play/<id>, almost always with the language in front: /es-419/play/<id>
    episode: () => inPath(/^\/(?:[a-z]{2,3}(?:-[a-z0-9]{2,4})?\/)?(?:play|video)\/([\w-]+)/i),
    title: () => oneLine(document.title.replace(/\s*\|\s*Disney\+.*$/i, "")),
    // there is another <video> in front, empty or with the last thing it played
    // (page-disney.js picks the same way)
    video() {
      const all = [...document.querySelectorAll("disney-web-player video")].filter((v) => v.readyState > 0);
      return all.find((v) => v.classList.contains("hive-video")) || all.find((v) => !v.paused) || all[0] || null;
    },
    // the film time is known by its player: page-disney.js answers
    clock() { disneyClock = null; ask("ask-clock"); return disneyClock; },
    play: () => ask("play"),
    pause: () => ask("pause"),
    seek: (_v, t) => ask("seek", Math.round(t * 1000)),
    subsCss: "timed-text-override-region, .hive-subtitle-renderer-wrapper { display: none !important; }",
    // the video and the controls are on different branches: inside the video's one,
    // the overlay would end up underneath the controls
    home: () => document.body,
    fullscreen: "",                // its button only exists with the controls in view
    // the ad label is always there; during an ad, it has something inside
    ad() {
      const badge = document.querySelector("ad-badge-overlay");
      const kids = badge && badge.shadowRoot ? [...badge.shadowRoot.children] : [];
      return kids.some((el) => el.tagName !== "STYLE" && el.getBoundingClientRect().width > 0);
    },
  };
  document.addEventListener("linguaminer:clock", (e) => {
    try { disneyClock = JSON.parse(e.detail); } catch (err) { disneyClock = null; }
  });

  const WEB = typeof LMSite === "object" ? LMSite : null;       // any other page: web-site.js
  const SITE = WEB || (location.hostname === "www.disneyplus.com" ? DISNEY : NETFLIX);

  const STR = {
    es: { offline: `Abre LinguaMiner para ver sus subtítulos sobre ${SITE.name}`,
          on: "LinguaMiner: subtítulos visibles", off: "LinguaMiner: subtítulos ocultos",
          click: "Para guardar la voz y la imagen de esta frase, pulsa el icono de LinguaMiner en la barra de Chrome, o {key} (en pantalla completa). Solo hace falta una vez cada vez que entras.",
          hear: "Para escuchar un trozo de la película y poner a tiempo los subtítulos, pulsa el icono de LinguaMiner en la barra de Chrome, o {key}. Solo hace falta una vez cada vez que entras.",
          again: "Permiso dado. Pulsa el icono de LinguaMiner una vez más para empezar.",
          wait: "Dale al play: LinguaMiner aparecerá sobre el vídeo.",
          slow: "El vídeo aún no ha cargado. LinguaMiner aparecerá en cuanto empiece.",
          asking: "El vídeo es de {host}. Chrome te pregunta si LinguaMiner puede leer esa web: hace falta para ponerse encima.",
          denied: "Sin permiso para {host}, LinguaMiner no puede ponerse sobre su vídeo. Pulsa el icono si cambias de idea.",
          more: "El vídeo es de {host}. Pulsa el icono de LinguaMiner otra vez.",
          jumps: "Al cargar, el reproductor ha pasado a otra web, y Chrome no dice a cuál. Pulsa el icono de LinguaMiner otra vez.",
          askingAll: "Al cargar, el reproductor ha pasado a otra web, y Chrome no dice a cuál. Por eso te pide permiso para todas. LinguaMiner solo mira la web donde pulsas su icono.",
          deniedAll: "Sin ese permiso, LinguaMiner no puede ponerse sobre este vídeo. Pulsa el icono si cambias de idea.",
          live: "Es una emisión en directo: LinguaMiner necesita un vídeo con principio y final.",
          blocked: "Esta página no deja poner nada sobre su vídeo. Puedes probar a pegar su enlace en LinguaMiner." },
    ca: { offline: `Obre LinguaMiner per veure'n els subtítols sobre ${SITE.name}`,
          on: "LinguaMiner: subtítols visibles", off: "LinguaMiner: subtítols amagats",
          click: "Per desar la veu i la imatge d'aquesta frase, prem la icona de LinguaMiner a la barra del Chrome, o {key} (a pantalla completa). Només cal una vegada cada cop que hi entres.",
          hear: "Per escoltar un tros de la pel·lícula i posar a temps els subtítols, prem la icona de LinguaMiner a la barra del Chrome, o {key}. Només cal una vegada cada cop que hi entres.",
          again: "Permís donat. Prem la icona de LinguaMiner una vegada més per començar.",
          wait: "Prem play: LinguaMiner apareixerà sobre el vídeo.",
          slow: "El vídeo encara no s'ha carregat. LinguaMiner apareixerà quan comenci.",
          asking: "El vídeo és de {host}. El Chrome et pregunta si LinguaMiner pot llegir aquest web: cal per posar-s'hi a sobre.",
          denied: "Sense permís per a {host}, LinguaMiner no es pot posar sobre el seu vídeo. Prem la icona si canvies d'idea.",
          more: "El vídeo és de {host}. Prem la icona de LinguaMiner una altra vegada.",
          jumps: "En carregar-se, el reproductor ha passat a un altre web, i el Chrome no diu a quin. Prem la icona de LinguaMiner una altra vegada.",
          askingAll: "En carregar-se, el reproductor ha passat a un altre web, i el Chrome no diu a quin. Per això et demana permís per a tots. LinguaMiner només mira el web on prems la seva icona.",
          deniedAll: "Sense aquest permís, LinguaMiner no es pot posar sobre aquest vídeo. Prem la icona si canvies d'idea.",
          live: "És una emissió en directe: LinguaMiner necessita un vídeo amb principi i final.",
          blocked: "Aquesta pàgina no deixa posar res sobre el seu vídeo. Pots provar d'enganxar-ne l'enllaç a LinguaMiner." },
    en: { offline: `Open LinguaMiner to see its subtitles on ${SITE.name}`,
          on: "LinguaMiner: subtitles shown", off: "LinguaMiner: subtitles hidden",
          click: "To save this line's voice and picture, click the LinguaMiner icon in Chrome's toolbar, or press {key} (in full screen). You only need to do it once per visit.",
          hear: "To listen to a bit of the film and put the subtitles on time, click the LinguaMiner icon in Chrome's toolbar, or press {key}. You only need to do it once per visit.",
          again: "Allowed. Click the LinguaMiner icon once more to start.",
          wait: "Press play: LinguaMiner will appear over the video.",
          slow: "The video hasn't loaded yet. LinguaMiner will appear as soon as it starts.",
          asking: "The video is from {host}. Chrome is asking whether LinguaMiner can read that site: it needs to, to go over the video.",
          denied: "Without permission for {host}, LinguaMiner can't go over its video. Click the icon if you change your mind.",
          more: "The video is from {host}. Click the LinguaMiner icon again.",
          jumps: "On loading, the player went on to another site, and Chrome doesn't say which. Click the LinguaMiner icon again.",
          askingAll: "On loading, the player went on to another site, and Chrome doesn't say which. That's why it asks about all of them. LinguaMiner only looks at the site where you click its icon.",
          deniedAll: "Without that permission, LinguaMiner can't go over this video. Click the icon if you change your mind.",
          live: "This is a live broadcast: LinguaMiner needs a video with a start and an end.",
          blocked: "This page doesn't let anything go over its video. You can try pasting its link in LinguaMiner." },
  };
  const LANG = (navigator.language || "en").slice(0, 2);
  const S = STR[LANG] || STR.en;

  let lmPort = 8977;
  let enabled = !SITE.asked;    // any other page: when the click arrives here
  let frame = null, port = null, video = null;
  let watchId = "", live = false, retryAt = 0;
  let offlineShown = false;     // "Open LinguaMiner…" already shown and the app is still closed
  let zones = [], modal = false, keys = new Set(), fsKey = "f";
  let ad = false;               // there is an ad: nothing from LinguaMiner in view
  let clocked = false;          // the time is known: without it there is no line to show
  let moved = false;            // the overlay is in the site's fullscreen

  chrome.storage.local.get({ port: 8977 }, (v) => { lmPort = Number(v && v.port) || 8977; });

  // to background.js
  const tell = async (type, more) => {
    try { return await chrome.runtime.sendMessage({ ...more, dest: "background", type }); } catch (e) { return null; }
  };
  // where a pointer is inside the overlay, which on other pages only covers the video
  function spot(e) {
    if (!WEB || !frame) return { x: e.clientX, y: e.clientY, in: true };
    const r = frame.getBoundingClientRect(), a = WEB.area(video);
    return { x: e.clientX - r.left, y: e.clientY - r.top,
             in: e.clientX >= a.x && e.clientX <= a.x + a.w && e.clientY >= a.y && e.clientY <= a.y + a.h };
  }

  const post = (m) => { if (port) port.postMessage(m); };
  const keyName = (e) => (e.key && e.key.length === 1 ? e.key.toLowerCase() : e.key);
  const inside = (x, y) => zones.some((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h);
  const editable = (el) => !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName || ""));

  function stop(e) {
    e.preventDefault();
    e.stopImmediatePropagation();
  }

  // ms: 0, until whoever asked for it takes it away
  function note(text, ms = 4000) {
    const el = document.createElement("div");
    el.textContent = text;
    // Look of what floats in the app (dark block of tokens from static/style.css:
    // --pop, --ink, --pop-line, --shadow-pop). The tokens don't exist here: the
    // values are written out.
    el.style.cssText = "position:fixed;top:16px;left:50%;transform:translateX(-50%);"
      + "z-index:2147483001;box-sizing:border-box;width:max-content;max-width:min(420px,calc(100vw - 32px));"
      + "background:#2C2C2E;color:#F5F5F7;border:1px solid #48484A;"
      + "border-radius:10px;padding:8px 14px;"
      + "font:600 13px/1.4 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;"
      + "box-shadow:0 8px 24px rgba(0,0,0,.5);pointer-events:none";
    // (on any page, the overlay is always where it can be seen; inside a <video>, nothing is)
    const full = document.fullscreenElement && ((WEB && frame && frame.parentNode) || document.fullscreenElement);
    (full || document.body || document.documentElement).appendChild(el);
    if (ms) setTimeout(() => el.remove(), ms);
    return el;
  }

  function hideSiteSubs(on) {
    if (WEB && video) { WEB.hideTracks(video, on); inRoots(video, "linguaminer-hide-subs", on && WEB.subsCss); return; }
    let st = document.getElementById("linguaminer-hide-subs");
    if (on && !st) {
      st = document.createElement("style");
      st.id = "linguaminer-hide-subs";
      st.textContent = SITE.subsCss;
      document.documentElement.appendChild(st);
    } else if (!on && st) {
      st.remove();
    }
  }

  // the site's subtitles are hidden only while ours replace them
  const active = () => live && clocked && !ad;
  // With only a part of them (web), also while there is no line of ours: read as the page
  // draws them, the first time each one is only there.
  let part = false, showing = false, recording = false;
  const showOurs = () => hideSiteSubs(active() && (!part || showing || recording));

  function sendState() {
    if (!video) return;
    const now = SITE.clock(video);
    if (!now) return;                    // its player doesn't know yet
    if (!clocked) { clocked = true; showOurs(); }
    // during an ad, the film is stopped
    post({ type: "state", t: now.t, paused: video.paused || ad,
           dur: now.dur, rate: video.playbackRate });
  }

  function sendEpisode() {
    title = SITE.title();
    const more = WEB ? WEB.more() : null;
    known = JSON.stringify(more);
    post({ type: "episode", id: watchId, title, ...more });
  }
  // the page goes on asking for things after the video appears
  let known = "";
  function sendMore() {
    const more = WEB.more(), now = JSON.stringify(more);
    if (now === known) return;
    known = now;
    post({ type: "more", id: watchId, ...more });
  }
  // The title can arrive late: Netflix only writes it while its controls show, and
  // on changing episode it leaves the previous one for a moment.
  let title = "";
  function sendTitle() {
    const now = SITE.title();
    if (!now || now === title || now === SITE.name) return;
    title = now;
    post({ type: "title", id: watchId, title });
  }

  // During an ad the whole overlay disappears: no subtitles, no keys, no mouse,
  // and the site's subtitles show again.
  function setAd(on) {
    if (on === ad) return;
    ad = on;
    if (frame) {
      frame.style.visibility = on ? "hidden" : "";
      take(false);
      // after a click on the overlay the keyboard is inside it: keys would keep
      // reaching the app, which is no longer visible
      if (on) { frame.blur(); window.focus(); }
    }
    showOurs();
    sendState();
  }

  function onApp(d) {
    if (!d || typeof d !== "object") return;
    heard = true;
    if (d.type !== "offline") offlineShown = false;     // the app is open
    switch (d.type) {
      case "zones":
        zones = Array.isArray(d.rects) ? d.rects : [];
        modal = !!d.modal;
        // the new line appeared under the still pointer: it is already LinguaMiner's
        if (frame && !ad) take(frame.style.pointerEvents === "auto" || inside(lastX, lastY));
        break;
      case "keys":
        keys = new Set((d.list || []).map((k) => (k.length === 1 ? k.toLowerCase() : k)));
        fsKey = String(d.fsKey || "f").toLowerCase();
        break;
      case "release":
        take(false);
        break;
      case "session":
        live = true;
        showOurs();
        break;
      case "waiting":                      // another episode: no lines of its own yet
        live = false;
        showOurs();
        break;
      case "offline":
        unmount();
        retryAt = Date.now() + 15000;
        // it retries every 15 s, but says so only once
        if (!offlineShown) { offlineShown = true; note(S.offline); }
        break;
      case "blocked":                      // the app is open, and the page doesn't let it in
        blocked();
        break;
      case "showing":                      // there is a line on the overlay, or none
        showing = !!d.on;
        showOurs();
        break;
      case "want":
        if (d.lang !== lang) { lang = String(d.lang || ""); subsKey = ""; }
        askSubs();
        break;
      case "cmd":
        command(d);
        break;
      case "want-media":                   // what the page asked for, for the person's choice
        if (WEB) post({ type: "media", id: watchId, media: WEB.media() });
        break;
      case "key-back":                     // pressed over the overlay, and not LinguaMiner's
        keyBack(d);
        break;
    }
  }

  // ---------- the subtitles page-subs.js and page-disney-subs.js read ----------
  let lang = "";                // the language being studied: the app says it
  let film = "", oldFilm = "";  // what they say is playing, now and before
  let since = 0;                // when the episode changed
  let subsKey = "";             // its last answer, so that it doesn't repeat it
  // On other pages, if not even the overlay's own page answers: the page stops it.
  let heard = false;
  function blocked() {
    unmount();
    retryAt = Infinity;                  // until the next click
    note(S.blocked, 8000);
  }

  function askSubs() {
    const detail = JSON.stringify({ lang, have: subsKey });
    if (!lang || (WEB && (ad || !video))) return;          // an ad has its own
    // on other pages, from the video itself: there may be several
    if (WEB) video.dispatchEvent(new CustomEvent("linguaminer:want-subs", { detail, bubbles: true, composed: true }));
    else ask("want-subs", detail);
  }
  document.addEventListener("linguaminer:subs", (e) => {
    let d;
    try { d = JSON.parse(e.detail); } catch (err) { return; }
    // The address changes before the player does: for a moment, what is playing is
    // still the previous episode. (It can also never match: the address of a show.)
    // On other pages it only counts for a moment, in case both have the same name.
    const old = d.film === oldFilm && d.film !== watchId && (!WEB || (d.film && Date.now() - since < 5000));
    if (!port || d.lang !== lang || old) return;
    if (WEB && (ad || (d.state !== "ok" && WEB.hold()))) return;      // it is asked again
    film = d.film;
    subsKey = d.key;
    if (WEB && d.state === "ok") { part = !!d.partial; showOurs(); }
    post({ type: "subs", id: watchId, lang, state: d.state, label: d.label,
           format: d.format, text: d.text, langs: d.langs, partial: d.partial, missed: d.missed, has: d.has });
  });

  // ---------- the line of a card ----------
  // where the picture is in the window, without the black bars, from 0 to 1, and the
  // shape of the window
  // On other pages the video may be in a frame of the tab, and what is recorded is the
  // whole tab. null: there is no picture.
  async function picture() {
    if (!WEB) return pictureIn({ x: 0, y: 0, w: innerWidth, h: innerHeight });
    if (LMVideo.sound(video)) return null;
    const at = await LMVideo.where();
    return at && pictureIn(at);
  }
  function pictureIn(tab) {
    const b = video.getBoundingClientRect();
    const k = video.videoWidth && video.videoHeight
      ? Math.min(b.width / video.videoWidth, b.height / video.videoHeight) : 0;
    const w = k ? video.videoWidth * k : b.width, h = k ? video.videoHeight * k : b.height;
    const cut = (n) => Math.min(1, Math.max(0, n));
    const left = (tab.x + b.left + (b.width - w) / 2) / tab.w, top = (tab.y + b.top + (b.height - h) / 2) / tab.h;
    const x = cut(left), y = cut(top);
    return { x, y, w: cut(w / tab.w + (WEB ? left : x)) - x || 1, h: cut(h / tab.h + (WEB ? top : y)) - y || 1,
             ratio: tab.w / tab.h };
  }

  // a style where the video is: the page and each component it is inside
  function inRoots(v, id, css) {
    const roots = new Set([document.documentElement]);
    for (let el = v; el; el = el.parentElement || (el.getRootNode && el.getRootNode().host)) {
      const root = el.getRootNode ? el.getRootNode() : document;
      if (root.host) roots.add(root);
    }
    for (const root of roots) {
      const old = [...root.children].find((x) => x.id === id);
      if (old && css) continue;
      if (old) old.remove();
      if (!css) continue;
      const st = document.createElement("style");
      st.id = id;
      st.textContent = css;
      root.appendChild(st);
    }
  }

  // Nothing but the video in the window: on every seek the player shows its controls
  // and the title, and they stayed in the card's picture. The rule names what holds
  // the video, so it also covers whatever the player adds meanwhile, and what other
  // extensions hang from <html>.
  function alone(v, on) {
    for (let el = v; el; el = el.parentElement || (el.getRootNode && el.getRootNode().host)) {
      if (on) el.setAttribute("data-linguaminer-video", ""); else el.removeAttribute("data-linguaminer-video");
    }
    inRoots(v, "linguaminer-only-video", on && "[data-linguaminer-video] > :not([data-linguaminer-video])"
      + `${WEB ? ", video::-webkit-media-controls" : ""} { opacity: 0 !important; }`);
    if (WEB && frame) frame.style.opacity = on ? "0" : "";      // it isn't inside what holds the video
  }

  // the shortcut in manifest.json, as each keyboard names it
  const KEY = /Mac/.test(navigator.platform) ? "⌥⇧L" : "Alt+Shift+L";

  async function record(d) {
    const v = video;
    let sign = null;
    const io = {
      clock: () => (ad || video !== v ? null : SITE.clock(v)),
      ready: () => v.readyState >= 3 && !v.seeking,
      paused: () => v.paused,
      play: () => SITE.play(v),
      pause: () => SITE.pause(v),
      seek: (t) => SITE.seek(v, t),
      rate(r) { const before = v.playbackRate; v.playbackRate = r; return before; },
      crop: async () => { const at = await picture(); return at && { ...at, width: Number(d.width) || 0 }; },
      alone: (on) => alone(v, on),
      ask(state) {
        if (sign) sign.remove();
        sign = state ? note(S[state].replace("{key}", KEY), 0) : null;
      },
    };
    recording = true;
    showOurs();
    const got = v && !ad ? await LMRecord.line(io, Number(d.start) || 0, Number(d.end) || 0, !!d.wait)
      : { error: "no-video" };
    recording = false;
    showOurs();
    post({ type: "recorded", id: d.id, ...got });
  }

  // What is playing, for the app to put the subtitles on time. Only on other pages, and
  // only the sound: nothing is hidden and the film isn't moved.
  async function hear(d) {
    const v = video;
    // the app does it by itself, and not the person: nothing is asked for, and the film goes on as it is
    if (d.quiet && (!v || v.paused || v.playbackRate !== 1)) { post({ type: "heard", id: d.id, error: "later" }); return; }
    let sign = null;
    const io = {
      clock: () => (ad || video !== v ? null : SITE.clock(v)),
      paused: () => v.paused,
      play: () => SITE.play(v),
      pause: () => SITE.pause(v),
      rate(r) { const before = v.playbackRate; v.playbackRate = r; return before; },
      quiet: () => v.muted || !v.volume,
      left: (n) => post({ type: "hearing", id: d.id, left: n }),
      ask(state) {
        if (sign) sign.remove();
        sign = state ? note(S[state === "click" ? "hear" : state].replace("{key}", KEY), 0) : null;
      },
    };
    const got = v && !ad ? await LMRecord.hear(io, Math.min(40, Number(d.secs) || 40), !d.quiet) : { error: "no-video" };
    post({ type: "heard", id: d.id, ...got });
  }

  let stopped = 0;              // when the app last asked for a pause
  function command(d) {
    if (d.op === "record") { record(d); return; }
    if (d.op === "hear") { if (WEB) hear(d); return; }
    if (d.op === "fullscreen") { toggleFullscreen(); return; }
    if (d.op === "copy") { navigator.clipboard.writeText(String(d.text || "")).catch(() => {}); return; }
    if (!video) return;
    if (ad) {                              // the ad is not touched
      if (d.op === "seek") post({ type: "seek-failed" });
      return;
    }
    if (d.op === "play") SITE.play(video);
    else if (d.op === "pause") { stopped = Date.now(); SITE.pause(video); }
    else if (d.op === "rate") video.playbackRate = Number(d.r) || 1;
    else if (d.op === "seek") SITE.seek(video, Number(d.t) || 0);
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
    if (WEB) { if (video) WEB.full(video); return; }
    const btn = SITE.fullscreen && document.querySelector(SITE.fullscreen);
    if (btn) { btn.click(); return; }
    const el = (frame && frame.parentElement) || document.documentElement;
    if (el.requestFullscreen) el.requestFullscreen().catch(() => {});
  }

  // What is fullscreen. If it is something inside a component, the browser names
  // the component, and the overlay would not show there.
  function fullscreenEl() {
    let el = document.fullscreenElement;
    while (el && el.shadowRoot && el.shadowRoot.fullscreenElement) el = el.shadowRoot.fullscreenElement;
    return el;
  }
  function within(el, node) {
    for (let n = node; n; n = n.parentNode || n.host) if (n === el) return true;
    return false;
  }
  // without reloading the app where the browser can (Chrome 133); otherwise it
  // comes back by itself
  function moveFrame(to) {
    if (to.moveBefore) to.moveBefore(frame, null); else to.appendChild(frame);
  }

  // pass: on any other page, the overlay only listens to who brings one from
  // background.js, good once. The page can also put overlay.html in a frame, read this
  // one's address or speak to it first; what it can't is read a message to the extension.
  function mount(pass) {
    frame = document.createElement("iframe");
    frame.src = `${OVERLAY}#port=${lmPort}&site=${SITE.id}`;
    frame.allow = "clipboard-write; autoplay";
    frame.setAttribute("aria-hidden", "true");
    // Chrome paints a white sheet behind a frame that isn't as light or dark as what is
    // in it, and "normal" is whatever the page's <meta name="color-scheme"> says
    frame.style.cssText = "position:fixed;inset:0;width:100%;height:100%;border:0;margin:0;"
      + "padding:0;background:transparent!important;z-index:2147483000;pointer-events:none;"
      + "color-scheme:only light!important";
    // every load (also on moving it to fullscreen, which reloads it) opens a new
    // channel: the previous one died with the previous page
    frame.addEventListener("load", async () => {
      if (port) port.close();
      live = false;
      subsKey = "";                      // the new page knows nothing yet
      lineSaid = 0;
      part = showing = false;
      const ch = new MessageChannel();
      port = ch.port1;
      port.onmessage = (e) => onApp(e.data);
      const hello = { type: "lm-hello" };
      if (WEB) {
        hello.pass = pass || ((await tell("pass")) || {}).pass;
        pass = "";
        if (port !== ch.port1) return;   // it loaded again, or it is gone
      }
      frame.contentWindow.postMessage(hello, EXT_ORIGIN, [ch.port2]);
      sendEpisode();
      sendState();
    });
    if (ad) frame.style.visibility = "hidden";
    SITE.home(video).appendChild(frame);
    if (!WEB) return;
    WEB.place(frame, video);
    heard = false;
    const mine = frame;
    setTimeout(() => { if (frame === mine && !heard) blocked(); }, 12000);
  }

  let asking = false;
  async function mountHere(id) {
    if (asking) return;
    asking = true;
    const got = await tell("pass");
    asking = false;
    if (!got || !got.pass || !enabled || !video || frame) return;
    watchId = id;                        // the first thing the overlay asks for
    mount(got.pass);
  }

  function unmount() {
    hideSiteSubs(false);
    if (port) { port.close(); port = null; }
    if (frame) { frame.remove(); frame = null; }
    if (WEB) WEB.putAway();
    clocked = moved = false;
    zones = []; modal = false; keys = new Set(); live = false; watchId = "";
    film = oldFilm = subsKey = "";
  }

  function bindVideo(v) {
    if (v === video) return;
    if (WEB && video) hideSiteSubs(false);
    video = v;
    if (WEB) showOurs();
    for (const ev of ["play", "pause", "seeked", "durationchange", "loadedmetadata", "ratechange"])
      v.addEventListener(ev, sendState);
  }

  // every 500 ms: are we watching something?, did the episode change?, is there
  // a video?
  const watching = setInterval(() => {
    // The extension was reloaded or turned off: this script stays in the tab, but its
    // page is dead, and Chrome paints it grey over the film. Reloading the tab brings
    // LinguaMiner back.
    if (!chrome.runtime || !chrome.runtime.id) {
      clearInterval(watching);
      unmount();
      video = null;
      ROOT.removeAttribute("data-linguaminer");
      return;
    }
    if (WEB && !enabled) return;
    const id = SITE.episode();
    if (WEB && WEB.live() !== liveSaid) { liveSaid = !liveSaid; if (liveSaid) note(S.live, 6000); }
    if (!enabled || !id) { if (frame) unmount(); return; }
    if (frame && !frame.isConnected) unmount();   // the site rebuilt the player
    setAd(SITE.ad());
    const v = SITE.video();
    // between episodes Netflix removes the <video> for a moment: the overlay stays,
    // because reloading it would make it forget that the episode changed
    if (!v) return;
    bindVideo(v);
    if (!frame) {
      if (Date.now() < retryAt) return;
      if (WEB) { mountHere(id); return; }
      mount();
    }
    if (WEB) stay(v);
    else {
      const fs = fullscreenEl();
      if (fs && !within(fs, frame)) { moveFrame(fs); moved = true; }
      else if (!fs && moved) { moveFrame(SITE.home(v)); moved = false; }
    }
    if (id !== watchId) { watchId = id; oldFilm = film; since = Date.now(); subsKey = ""; part = false; sendEpisode(); } else sendTitle();
    if (WEB) sendMore();
    askSubs();
  }, 500);

  // ---------- any other page: over the video, wherever it goes ----------
  let liveSaid = false, lineSaid = 0;
  function stay(v) {
    showOurs();                                    // the player may show them again
    if (frame.parentNode !== WEB.home(v)) moveFrame(WEB.home(v));
    WEB.place(frame, v);
    const { line } = WEB.room(v);
    if (line !== lineSaid) { lineSaid = line; post({ type: "line", bottom: line }); }
  }
  if (WEB) {
    const again = () => { if (frame && video) WEB.place(frame, video); };
    window.addEventListener("scroll", again, true);
    window.addEventListener("resize", again);
    document.addEventListener("fullscreenchange", () => { if (frame && video) stay(video); });
    // Pages that stop the video when they lose the keyboard: if LinguaMiner has it, which
    // is on the video too, and didn't ask for a pause, it goes on.
    let left = 0;
    window.addEventListener("blur", () => { left = Date.now(); });
    window.addEventListener("pause", (e) => {
      if (e.target !== video || Date.now() - left > 300) return;
      setTimeout(() => {
        if (frame && document.activeElement === frame && Date.now() - stopped > 1000 && !video.ended) WEB.play(video);
      }, 150);
    }, true);
    // a subtitle file dropped on the video: Chrome would open it instead of the page
    const brings = (e) => e.isTrusted && frame && e.dataTransfer && [...e.dataTransfer.types].includes("Files") && spot(e).in;
    window.addEventListener("dragover", (e) => { if (brings(e)) { stop(e); e.dataTransfer.dropEffect = "copy"; } }, true);
    window.addEventListener("drop", async (e) => {
      if (!brings(e)) return;
      stop(e);
      const f = e.dataTransfer.files[0];
      if (f) post({ type: "file", name: f.name, bytes: await f.arrayBuffer() });
    }, true);
    // the whole tab knows the title better than the frame of a player, and has its page
    const outer = async () => { const t = await tell("tab"); if (t) WEB.outer = t; };
    if (window !== window.top) { outer(); setInterval(() => { if (frame) outer(); }, 5000); }
    // the page goes on to another one: background.js looks for the video there
    window.addEventListener("pagehide", () => {
      const around = [...(location.ancestorOrigins || [])];
      if (enabled && frame) tell("gone", { site: around.length ? around[around.length - 1] : self.origin });
    });
    LMVideo.on = () => (frame ? "on" : wasOn && !enabled && WEB.video() ? "off" : "");
  }
  let wasOn = false;                     // the person turned it off here

  // There was no video when the icon was clicked: it is looked for until there is one.
  // Many players only arrive on pressing play, some in a frame of another site.
  let waiting = 0, missing = "";          // missing: what only a click solves, and whose it is
  const click = (m) => (m.host === undefined ? "" : `${m.what} ${m.host}`);
  async function look() {
    if (Date.now() > waiting) return;
    if (!document.hidden) {
      const r = await tell("look");
      if (r && r.found) { waiting = 0; return; }
      // another server of the page was chosen, or that player is gone
      if (r && click(r) !== missing) { missing = click(r); say(r.what, r.host); }
    }
    setTimeout(look, 2000);
  }
  // How long each notice stays: the question, until it is answered; what asks for a click,
  // enough to find the icon; the rest, what it takes to read it.
  const HOLD = { asking: 0, askingAll: 0, more: 60000, jumps: 60000 };
  let said = null;
  function say(what, host) {
    if (said) said.remove();
    const text = S[what] && S[what].replace("{host}", host || "");
    said = text ? note(text, HOLD[what] ?? Math.max(7000, text.length * 90)) : null;
  }
  function fromBackground(m) {
    if (m.type === "start") {
      say(""); waiting = 0; enabled = true; retryAt = 0;
      setTimeout(() => { if (enabled && !frame && !WEB.live() && !WEB.video()) say("slow"); }, 5000);
    } else if (m.type === "rest") {               // the video is in another frame
      say(""); waiting = 0; enabled = wasOn = false; unmount();
    } else if (m.type === "say") {
      say(m.what, m.host);
    } else if (m.type === "wait") {
      missing = click(m);
      if (m.what) say(m.what, m.host); else if (!m.quiet) say("wait");
      const idle = Date.now() > waiting;
      waiting = Date.now() + 15 * 60000;
      if (idle) setTimeout(look, 2000);
    }
  }

  // the time, 10 times a second while playing; paused, every second
  let pausedTick = 0;
  setInterval(() => {
    if (!video || !port || ad) return;
    if (!video.paused || ++pausedTick % 10 === 0) sendState();
  }, 100);

  document.addEventListener("linguaminer:seek-failed", () => post({ type: "seek-failed" }));

  // ---------- mouse: the iframe only receives what belongs to LinguaMiner ----------
  let lastX = -1, lastY = -1, swallow = false;
  const released = () => frame && !ad && frame.style.pointerEvents === "none";
  function take(on) {
    if (!frame) return;
    frame.style.pointerEvents = on ? "auto" : "none";
    if (WEB) WEB.above(on || modal);         // with the editor open, the keyboard is in it
  }
  // the strip at the top: the app's comprehension bar drops down there
  const TOP_BAND = 90;
  let atTop = false;
  const setTop = (on) => { if (on !== atTop) { atTop = on; post({ type: "top", on }); } };
  window.addEventListener("pointermove", (e) => {
    const p = spot(e);
    lastX = p.x; lastY = p.y;
    if (released() && inside(lastX, lastY)) take(true);
    setTop(p.in && lastY >= 0 && lastY < TOP_BAND);
  }, true);
  document.documentElement.addEventListener("mouseleave", () => setTop(false));
  window.addEventListener("blur", () => setTop(false));
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "dblclick"]) {
    window.addEventListener(type, (e) => {
      if (!e.isTrusted || !frame || ad) return;      // the page can make up a click, a key or a drop
      if (type === "pointerdown") {
        const p = spot(e);
        swallow = false;
        lastX = p.x; lastY = p.y;
        // A click on the line without moving the mouse first (the line appeared under
        // the still pointer): it would reach Netflix and pause it. LinguaMiner
        // takes it, and applies it to the word that is there.
        if (released() && inside(lastX, lastY)) {
          swallow = true;
          take(true);
          post({ type: "click-at", x: lastX, y: lastY });
        } else if (modal && !inside(lastX, lastY)) {
          // with a pinned popup, the editor or the list open, a click outside closes
          // them (as in the app) and doesn't reach Netflix (what is outside the video, yes)
          swallow = p.in;
          post({ type: "outside-click" });
        }
      }
      if (swallow) stop(e);
    }, true);
  }

  // ---------- keyboard: LinguaMiner's keys before Netflix's ----------
  // (and before asbplayer's, which listens on document: this is window, in capture)
  // composedPath: the field being typed in, even if it is inside a component
  const ours = (e) => e.isTrusted && port && active() && (!WEB || WEB.using()) && !e.ctrlKey && !e.metaKey && !e.altKey
    && !e.isComposing && !editable(e.composedPath()[0] || e.target);
  window.addEventListener("keydown", (e) => {
    if (!ours(e)) return;
    const k = keyName(e);
    if (WEB) {
      pressed.add(k);
      if (e.defaultPrevented && (k === fsKey || keys.has(k))) { takeKeys(); return; }
    }
    if (k === fsKey) { stop(e); toggleFullscreen(); return; }   // here, with the user's gesture
    if (!keys.has(k)) return;
    stop(e);
    post({ type: "key", key: e.key, code: e.code, shiftKey: e.shiftKey,
           altKey: e.altKey, ctrlKey: e.ctrlKey, metaKey: e.metaKey });
  }, true);
  window.addEventListener("keyup", (e) => {
    if (!ours(e)) return;
    const k = keyName(e);
    if (WEB && !pressed.delete(k) && (k === fsKey || keys.has(k))) takeKeys();
    if (k === fsKey || keys.has(k)) stop(e);
  }, true);

  // LinguaMiner arrives late to other pages, and some take the keys before anybody else
  // (window, in capture): they did their thing with this one, and it never got here, or
  // already used. From then on, with the video in use, the keyboard is in the overlay,
  // and what isn't LinguaMiner's comes back (embed-web.js).
  const pressed = new Set();
  let jealous = false;
  function takeKeys() {
    jealous = true;
    if (!frame || ad || !active() || !WEB.using() || editable(document.activeElement)) return;
    frame.focus();
  }
  if (WEB) window.addEventListener("pointerup", () => { if (jealous) setTimeout(takeKeys, 0); }, true);
  function keyBack(d) {
    const v = WEB && video;
    if (!v) return;
    for (const type of ["keydown", "keyup"])
      v.dispatchEvent(new KeyboardEvent(type, { key: String(d.key || ""), code: String(d.code || ""), keyCode: Number(d.keyCode) || 0,
        shiftKey: !!d.shiftKey, bubbles: true, cancelable: true, composed: true }));
  }

  // the extension icon turns the LinguaMiner subtitles on and off
  chrome.runtime.onMessage.addListener((m, _sender, reply) => {
    if (WEB && m) fromBackground(m);
    if (!m || m.type !== "toggle") return;
    enabled = !enabled;
    wasOn = !enabled;
    if (!enabled) unmount();
    else retryAt = 0;
    note(enabled ? S.on : S.off);
    reply({ enabled });
  });
})();
