// The LinguaMiner extension: content script (isolated world of the site where the
// show plays: Netflix or Disney+; what is specific to each is in NETFLIX and DISNEY).
//
// It mounts a transparent iframe with LinguaMiner over the player (through
// overlay.html, an extension page), passes it the state of the <video> and the
// keys, and carries out its commands: play, pause, seek, fullscreen, copy, and
// recording the line of a card (record.js). On Netflix it also passes it the
// subtitles that page-subs.js reads.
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
    subsCss: ".player-timedtext { display: none !important; }",
    reads: true,                   // page-subs.js brings its subtitles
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

  const SITE = location.hostname === "www.disneyplus.com" ? DISNEY : NETFLIX;

  const STR = {
    es: { offline: `Abre LinguaMiner para ver sus subtítulos sobre ${SITE.name}`,
          on: "LinguaMiner: subtítulos visibles", off: "LinguaMiner: subtítulos ocultos",
          click: "Para guardar la voz y la imagen de esta frase, pulsa el icono de LinguaMiner en la barra de Chrome, o {key} (en pantalla completa). Solo hace falta una vez cada vez que entras.",
          again: "Permiso dado. Pulsa el icono de LinguaMiner una vez más para empezar." },
    ca: { offline: `Obre LinguaMiner per veure'n els subtítols sobre ${SITE.name}`,
          on: "LinguaMiner: subtítols visibles", off: "LinguaMiner: subtítols amagats",
          click: "Per desar la veu i la imatge d'aquesta frase, prem la icona de LinguaMiner a la barra del Chrome, o {key} (a pantalla completa). Només cal una vegada cada cop que hi entres.",
          again: "Permís donat. Prem la icona de LinguaMiner una vegada més per començar." },
    en: { offline: `Open LinguaMiner to see its subtitles on ${SITE.name}`,
          on: "LinguaMiner: subtitles shown", off: "LinguaMiner: subtitles hidden",
          click: "To save this line's voice and picture, click the LinguaMiner icon in Chrome's toolbar, or press {key} (in full screen). You only need to do it once per visit.",
          again: "Allowed. Click the LinguaMiner icon once more to start." },
  };
  const LANG = (navigator.language || "en").slice(0, 2);
  const S = STR[LANG] || STR.en;

  let lmPort = 8977;
  let enabled = true;
  let frame = null, port = null, video = null;
  let watchId = "", live = false, retryAt = 0;
  let offlineShown = false;     // "Open LinguaMiner…" already shown and the app is still closed
  let zones = [], modal = false, keys = new Set(), fsKey = "f";
  let ad = false;               // there is an ad: nothing from LinguaMiner in view
  let clocked = false;          // the time is known: without it there is no line to show
  let moved = false;            // the overlay is in the site's fullscreen

  chrome.storage.local.get({ port: 8977 }, (v) => { lmPort = Number(v && v.port) || 8977; });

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
    (document.fullscreenElement || document.body || document.documentElement).appendChild(el);
    if (ms) setTimeout(() => el.remove(), ms);
    return el;
  }

  function hideSiteSubs(on) {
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
  const showOurs = () => hideSiteSubs(active());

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
    post({ type: "episode", id: watchId, title });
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
      frame.style.pointerEvents = "none";
      // after a click on the overlay the keyboard is inside it: keys would keep
      // reaching the app, which is no longer visible
      if (on) { frame.blur(); window.focus(); }
    }
    showOurs();
    sendState();
  }

  function onApp(d) {
    if (!d || typeof d !== "object") return;
    if (d.type !== "offline") offlineShown = false;     // the app is open
    switch (d.type) {
      case "zones":
        zones = Array.isArray(d.rects) ? d.rects : [];
        modal = !!d.modal;
        // the new line appeared under the still pointer: it is already LinguaMiner's
        if (frame && !ad && frame.style.pointerEvents === "none" && inside(lastX, lastY))
          frame.style.pointerEvents = "auto";
        break;
      case "keys":
        keys = new Set((d.list || []).map((k) => (k.length === 1 ? k.toLowerCase() : k)));
        fsKey = String(d.fsKey || "f").toLowerCase();
        break;
      case "release":
        if (frame) frame.style.pointerEvents = "none";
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
      case "want":
        if (d.lang !== lang) { lang = String(d.lang || ""); subsKey = ""; }
        askSubs();
        break;
      case "cmd":
        command(d);
        break;
    }
  }

  // ---------- the subtitles page-subs.js reads ----------
  let lang = "";                // the language being studied: the app says it
  let film = "", oldFilm = "";  // what page-subs.js says is playing, now and before
  let subsKey = "";             // its last answer, so that it doesn't repeat it
  function askSubs() {
    if (SITE.reads && lang) ask("want-subs", JSON.stringify({ lang, have: subsKey }));
  }
  document.addEventListener("linguaminer:subs", (e) => {
    let d;
    try { d = JSON.parse(e.detail); } catch (err) { return; }
    // The address changes before the player does: for a moment, what is playing is
    // still the previous episode. (It can also never match: the address of a show.)
    if (!port || d.lang !== lang || (d.film === oldFilm && d.film !== watchId)) return;
    film = d.film;
    subsKey = d.key;
    post({ type: "subs", id: watchId, lang, state: d.state, label: d.label,
           format: d.format, text: d.text });
  });

  // ---------- the line of a card ----------
  // where the picture is in the window, without the black bars, from 0 to 1, and the
  // shape of the window
  function picture() {
    const b = video.getBoundingClientRect();
    const k = video.videoWidth && video.videoHeight
      ? Math.min(b.width / video.videoWidth, b.height / video.videoHeight) : 0;
    const w = k ? video.videoWidth * k : b.width, h = k ? video.videoHeight * k : b.height;
    const cut = (n) => Math.min(1, Math.max(0, n));
    const x = cut((b.left + (b.width - w) / 2) / innerWidth), y = cut((b.top + (b.height - h) / 2) / innerHeight);
    return { x, y, w: cut(w / innerWidth + x) - x || 1, h: cut(h / innerHeight + y) - y || 1,
             ratio: innerWidth / innerHeight };
  }

  // Nothing but the video in the window: on every seek the player shows its controls
  // and the title, and they stayed in the card's picture. The rule names what holds
  // the video, so it also covers whatever the player adds meanwhile.
  function alone(v, on) {
    const roots = new Set();
    for (let el = v; el; el = el.parentElement || (el.getRootNode && el.getRootNode().host)) {
      if (el === document.documentElement) break;
      if (on) el.setAttribute("data-linguaminer-video", ""); else el.removeAttribute("data-linguaminer-video");
      const root = el.getRootNode ? el.getRootNode() : document;
      roots.add(root.host ? root : document.documentElement);
    }
    for (const root of roots) {
      const old = [...root.children].find((x) => x.id === "linguaminer-only-video");
      if (old) old.remove();
      if (!on) continue;
      const st = document.createElement("style");
      st.id = "linguaminer-only-video";
      st.textContent = "[data-linguaminer-video] > :not([data-linguaminer-video]) { opacity: 0 !important; }";
      root.appendChild(st);
    }
  }

  async function record(d) {
    const v = video;
    let sign = null;
    const io = {
      clock: () => (ad || video !== v ? null : SITE.clock(v)),
      ready: () => v.readyState >= 3 && !v.seeking,
      paused: () => v.paused,
      play: () => SITE.play(v),
      pause: () => SITE.pause(v),
      seek: (t) => ask("seek", Math.round(t * 1000)),
      rate(r) { const before = v.playbackRate; v.playbackRate = r; return before; },
      crop: picture,
      alone: (on) => alone(v, on),
      ask(state) {
        if (sign) sign.remove();
        // the shortcut in manifest.json, as each keyboard names it
        const key = /Mac/.test(navigator.platform) ? "⌥⇧L" : "Alt+Shift+L";
        sign = state ? note(S[state].replace("{key}", key), 0) : null;
      },
    };
    const got = v && !ad ? await LMRecord.line(io, Number(d.start) || 0, Number(d.end) || 0, !!d.wait)
      : { error: "no-video" };
    post({ type: "recorded", id: d.id, ...got });
  }

  function command(d) {
    if (d.op === "record") { record(d); return; }
    if (d.op === "fullscreen") { toggleFullscreen(); return; }
    if (d.op === "copy") { navigator.clipboard.writeText(String(d.text || "")).catch(() => {}); return; }
    if (!video) return;
    if (ad) {                              // the ad is not touched
      if (d.op === "seek") post({ type: "seek-failed" });
      return;
    }
    if (d.op === "play") SITE.play(video);
    else if (d.op === "pause") SITE.pause(video);
    else if (d.op === "rate") video.playbackRate = Number(d.r) || 1;
    else if (d.op === "seek") ask("seek", Math.round((Number(d.t) || 0) * 1000));
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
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

  function mount() {
    frame = document.createElement("iframe");
    frame.src = `${OVERLAY}#port=${lmPort}&site=${SITE.id}`;
    frame.allow = "clipboard-write; autoplay";
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = "position:fixed;inset:0;width:100%;height:100%;border:0;margin:0;"
      + "padding:0;background:transparent;z-index:2147483000;pointer-events:none;"
      + "color-scheme:normal";
    // every load (also on moving it to fullscreen, which reloads it) opens a new
    // channel: the previous one died with the previous page
    frame.addEventListener("load", () => {
      if (port) port.close();
      live = false;
      subsKey = "";                      // the new page knows nothing yet
      const ch = new MessageChannel();
      port = ch.port1;
      port.onmessage = (e) => onApp(e.data);
      frame.contentWindow.postMessage({ type: "lm-hello" }, EXT_ORIGIN, [ch.port2]);
      sendEpisode();
      sendState();
    });
    if (ad) frame.style.visibility = "hidden";
    SITE.home(video).appendChild(frame);
  }

  function unmount() {
    if (port) { port.close(); port = null; }
    if (frame) { frame.remove(); frame = null; }
    clocked = moved = false;
    zones = []; modal = false; keys = new Set(); live = false; watchId = "";
    film = oldFilm = subsKey = "";
    hideSiteSubs(false);
  }

  function bindVideo(v) {
    if (v === video) return;
    video = v;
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
    const id = SITE.episode();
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
      mount();
    }
    const fs = fullscreenEl();
    if (fs && !within(fs, frame)) { moveFrame(fs); moved = true; }
    else if (!fs && moved) { moveFrame(SITE.home(v)); moved = false; }
    if (id !== watchId) { watchId = id; oldFilm = film; subsKey = ""; sendEpisode(); } else sendTitle();
    askSubs();
  }, 500);

  // the time, 10 times a second while playing; paused, every second
  let pausedTick = 0;
  setInterval(() => {
    if (!video || !port || ad) return;
    if (!video.paused || ++pausedTick % 10 === 0) sendState();
  }, 100);

  document.addEventListener("linguaminer:seek-failed", () => post({ type: "seek-failed" }));

  // ---------- mouse: the iframe only receives what belongs to LinguaMiner ----------
  let lastX = -1, lastY = -1, swallow = false;
  const grab = () => { if (frame) frame.style.pointerEvents = "auto"; };
  const released = () => frame && !ad && frame.style.pointerEvents === "none";
  // the strip at the top: the app's comprehension bar drops down there
  const TOP_BAND = 90;
  let atTop = false;
  const setTop = (on) => { if (on !== atTop) { atTop = on; post({ type: "top", on }); } };
  window.addEventListener("pointermove", (e) => {
    lastX = e.clientX; lastY = e.clientY;
    if (released() && inside(lastX, lastY)) grab();
    setTop(lastY >= 0 && lastY < TOP_BAND);
  }, true);
  document.documentElement.addEventListener("mouseleave", () => setTop(false));
  window.addEventListener("blur", () => setTop(false));
  for (const type of ["pointerdown", "mousedown", "pointerup", "mouseup", "click", "dblclick"]) {
    window.addEventListener(type, (e) => {
      if (!frame || ad) return;
      if (type === "pointerdown") {
        swallow = false;
        lastX = e.clientX; lastY = e.clientY;
        // A click on the line without moving the mouse first (the line appeared under
        // the still pointer): it would reach Netflix and pause it. LinguaMiner
        // takes it, and applies it to the word that is there.
        if (released() && inside(lastX, lastY)) {
          swallow = true;
          grab();
          post({ type: "click-at", x: lastX, y: lastY });
        } else if (modal && !inside(lastX, lastY)) {
          // with a pinned popup, the editor or the list open, a click outside closes
          // them (as in the app) and doesn't reach Netflix
          swallow = true;
          post({ type: "outside-click" });
        }
      }
      if (swallow) stop(e);
    }, true);
  }

  // ---------- keyboard: LinguaMiner's keys before Netflix's ----------
  // (and before asbplayer's, which listens on document: this is window, in capture)
  // composedPath: the field being typed in, even if it is inside a component
  const ours = (e) => port && active() && !e.ctrlKey && !e.metaKey && !e.altKey
    && !e.isComposing && !editable(e.composedPath()[0] || e.target);
  window.addEventListener("keydown", (e) => {
    if (!ours(e)) return;
    const k = keyName(e);
    if (k === fsKey) { stop(e); toggleFullscreen(); return; }   // here, with the user's gesture
    if (!keys.has(k)) return;
    stop(e);
    post({ type: "key", key: e.key, code: e.code, shiftKey: e.shiftKey,
           altKey: e.altKey, ctrlKey: e.ctrlKey, metaKey: e.metaKey });
  }, true);
  window.addEventListener("keyup", (e) => {
    if (!ours(e)) return;
    const k = keyName(e);
    if (k === fsKey || keys.has(k)) stop(e);
  }, true);

  // the extension icon turns the LinguaMiner subtitles on and off
  chrome.runtime.onMessage.addListener((m, _sender, reply) => {
    if (!m || m.type !== "toggle") return;
    enabled = !enabled;
    if (!enabled) unmount();
    else retryAt = 0;
    note(enabled ? S.on : S.off);
    reply({ enabled });
  });
})();
