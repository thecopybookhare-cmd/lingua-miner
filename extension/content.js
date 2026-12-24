// La extensión de LinguaMiner: content script (mundo aislado de la web donde
// se ve la serie: Netflix o Disney+; lo propio de cada una está en NETFLIX y DISNEY).
//
// Monta encima del reproductor un iframe transparente con LinguaMiner (a
// través de overlay.html, una página de la extensión), le pasa el estado del
// <video> y las teclas, y ejecuta sus órdenes: reproducir, pausar, saltar,
// pantalla completa, copiar. No toca el vídeo más allá de eso: el
// audio y la imagen de las tarjetas los graba asbplayer.
// Ver docs/specs/2026-11-29-netflix-overlay-design.md.
(() => {
  // con dos copias instaladas (la de la carpeta y la de la tienda) se queda la
  // primera que llega: si no, saldrían dos capas y cada tecla contaría doble
  const ROOT = document.documentElement;
  if (ROOT.hasAttribute("data-linguaminer")) return;
  ROOT.setAttribute("data-linguaminer", chrome.runtime.id);

  const OVERLAY = chrome.runtime.getURL("overlay.html");
  const EXT_ORIGIN = new URL(OVERLAY, location.href).origin;

  // ---------- lo propio de cada web ----------
  const inPath = (re) => (re.exec(location.pathname) || [])[1] || "";
  const oneLine = (txt) => (txt || "").replace(/\s+/g, " ").trim();
  const ask = (name, detail) => document.dispatchEvent(new CustomEvent(`linguaminer:${name}`, { detail }));

  // el ancestro más externo del vídeo que ocupa toda la ventana: ahí dentro
  // el iframe se ve también en la pantalla completa de Netflix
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
      return oneLine((el && (el.innerText || el.textContent)) || document.title);
    },
    video: () => document.querySelector("video"),
    clock: (v) => ({ t: v.currentTime, dur: v.duration }),
    play: (v) => { v.play().catch(() => {}); },
    pause: (v) => v.pause(),
    subsCss: ".player-timedtext { display: none !important; }",
    home: outermost,
    fullscreen: '[data-uia="control-fullscreen-enter"]',
    ad: () => false,
  };

  let disneyClock = null;
  const DISNEY = {
    id: "disney",
    name: "Disney+",
    // /play/<id>, casi siempre con el idioma delante: /es-419/play/<id>
    episode: () => inPath(/^\/(?:[a-z]{2,3}(?:-[a-z0-9]{2,4})?\/)?(?:play|video)\/([\w-]+)/i),
    title: () => oneLine(document.title.replace(/\s*\|\s*Disney\+.*$/i, "")),
    // hay otro <video> delante, vacío o con lo último que puso (page-disney.js elige igual)
    video() {
      const all = [...document.querySelectorAll("disney-web-player video")].filter((v) => v.readyState > 0);
      return all.find((v) => v.classList.contains("hive-video")) || all.find((v) => !v.paused) || all[0] || null;
    },
    // la hora de la película la sabe su reproductor: contesta page-disney.js
    clock() { disneyClock = null; ask("ask-clock"); return disneyClock; },
    play: () => ask("play"),
    pause: () => ask("pause"),
    subsCss: "timed-text-override-region, .hive-subtitle-renderer-wrapper { display: none !important; }",
    // el vídeo y los controles van en ramas distintas: dentro de la del vídeo,
    // la capa quedaría debajo de los controles
    home: () => document.body,
    fullscreen: "",                // su botón solo existe con los controles a la vista
    // la etiqueta de los anuncios está siempre; con un anuncio, tiene algo dentro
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
          on: "LinguaMiner: subtítulos visibles", off: "LinguaMiner: subtítulos ocultos" },
    ca: { offline: `Obre LinguaMiner per veure'n els subtítols sobre ${SITE.name}`,
          on: "LinguaMiner: subtítols visibles", off: "LinguaMiner: subtítols amagats" },
    en: { offline: `Open LinguaMiner to see its subtitles on ${SITE.name}`,
          on: "LinguaMiner: subtitles shown", off: "LinguaMiner: subtitles hidden" },
  };
  const LANG = (navigator.language || "en").slice(0, 2);
  const S = STR[LANG] || STR.en;

  let lmPort = 8977;
  let enabled = true;
  let frame = null, port = null, video = null;
  let watchId = "", live = false, retryAt = 0;
  let offlineShown = false;     // «Abre LinguaMiner…» ya salió y la app sigue cerrada
  let zones = [], modal = false, keys = new Set(), fsKey = "f";
  let ad = false;               // hay un anuncio: nada de LinguaMiner a la vista
  let clocked = false;          // se sabe la hora: sin ella no hay línea que enseñar
  let moved = false;            // la capa está en la pantalla completa de la web

  chrome.storage.local.get({ port: 8977 }, (v) => { lmPort = Number(v && v.port) || 8977; });

  const post = (m) => { if (port) port.postMessage(m); };
  const keyName = (e) => (e.key && e.key.length === 1 ? e.key.toLowerCase() : e.key);
  const inside = (x, y) => zones.some((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h);
  const editable = (el) => !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName || ""));

  function stop(e) {
    e.preventDefault();
    e.stopImmediatePropagation();
  }

  function note(text) {
    const el = document.createElement("div");
    el.textContent = text;
    // Aspecto de lo que flota en la app (bloque oscuro de tokens de static/style.css:
    // --pop, --ink, --pop-line, --shadow-pop). Aquí no existen los tokens: van escritos.
    el.style.cssText = "position:fixed;top:16px;left:50%;transform:translateX(-50%);"
      + "z-index:2147483001;box-sizing:border-box;width:max-content;max-width:min(420px,calc(100vw - 32px));"
      + "background:#2C2C2E;color:#F5F5F7;border:1px solid #48484A;"
      + "border-radius:10px;padding:8px 14px;"
      + "font:600 13px/1.4 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;"
      + "box-shadow:0 8px 24px rgba(0,0,0,.5);pointer-events:none";
    (document.fullscreenElement || document.body || document.documentElement).appendChild(el);
    setTimeout(() => el.remove(), 4000);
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

  // los subtítulos de la web se esconden solo mientras los nuestros los sustituyen
  const active = () => live && clocked && !ad;
  const showOurs = () => hideSiteSubs(active());

  function sendState() {
    if (!video) return;
    const now = SITE.clock(video);
    if (!now) return;                    // su reproductor aún no lo sabe
    if (!clocked) { clocked = true; showOurs(); }
    // con un anuncio, la película está parada
    post({ type: "state", t: now.t, paused: video.paused || ad,
           dur: now.dur, rate: video.playbackRate });
  }

  function sendEpisode() {
    post({ type: "episode", id: watchId, title: SITE.title() });
  }

  // Durante un anuncio la capa desaparece entera: ni subtítulos, ni teclas, ni
  // ratón, y los subtítulos de la web vuelven a verse.
  function setAd(on) {
    if (on === ad) return;
    ad = on;
    if (frame) {
      frame.style.visibility = on ? "hidden" : "";
      frame.style.pointerEvents = "none";
      // tras un clic en la capa el teclado está dentro de ella: las teclas
      // seguirían llegando a la app, que ya no se ve
      if (on) { frame.blur(); window.focus(); }
    }
    showOurs();
    sendState();
  }

  function onApp(d) {
    if (!d || typeof d !== "object") return;
    if (d.type !== "offline") offlineShown = false;     // la app está abierta
    switch (d.type) {
      case "zones":
        zones = Array.isArray(d.rects) ? d.rects : [];
        modal = !!d.modal;
        // la línea nueva apareció bajo el puntero quieto: ya es de LinguaMiner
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
      case "waiting":                      // otro episodio: aún no hay líneas suyas
        live = false;
        showOurs();
        break;
      case "offline":
        unmount();
        retryAt = Date.now() + 15000;
        // se reintenta cada 15 s, pero se dice una sola vez
        if (!offlineShown) { offlineShown = true; note(S.offline); }
        break;
      case "cmd":
        command(d);
        break;
    }
  }

  function command(d) {
    if (d.op === "fullscreen") { toggleFullscreen(); return; }
    if (d.op === "copy") { navigator.clipboard.writeText(String(d.text || "")).catch(() => {}); return; }
    if (!video) return;
    if (ad) {                              // el anuncio no se toca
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

  // Lo que está a pantalla completa. Si es algo de dentro de un componente, el
  // navegador nombra al componente, y ahí la capa no se vería.
  function fullscreenEl() {
    let el = document.fullscreenElement;
    while (el && el.shadowRoot && el.shadowRoot.fullscreenElement) el = el.shadowRoot.fullscreenElement;
    return el;
  }
  function within(el, node) {
    for (let n = node; n; n = n.parentNode || n.host) if (n === el) return true;
    return false;
  }
  // sin recargar la app donde el navegador sabe (Chrome 133); si no, vuelve sola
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
    // cada carga (también al moverlo a la pantalla completa, que lo recarga)
    // estrena canal: el de antes murió con la página anterior
    frame.addEventListener("load", () => {
      if (port) port.close();
      live = false;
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
    hideSiteSubs(false);
  }

  function bindVideo(v) {
    if (v === video) return;
    video = v;
    for (const ev of ["play", "pause", "seeked", "durationchange", "loadedmetadata", "ratechange"])
      v.addEventListener(ev, sendState);
  }

  // cada 500 ms: ¿estamos viendo algo?, ¿cambió el episodio?, ¿hay vídeo?
  setInterval(() => {
    const id = SITE.episode();
    if (!enabled || !id) { if (frame) unmount(); return; }
    if (frame && !frame.isConnected) unmount();   // la web rehízo el reproductor
    setAd(SITE.ad());
    const v = SITE.video();
    // entre episodios Netflix quita el <video> un momento: la capa se queda,
    // porque recargarla le haría olvidar que el episodio cambió
    if (!v) return;
    bindVideo(v);
    if (!frame) {
      if (Date.now() < retryAt) return;
      mount();
    }
    const fs = fullscreenEl();
    if (fs && !within(fs, frame)) { moveFrame(fs); moved = true; }
    else if (!fs && moved) { moveFrame(SITE.home(v)); moved = false; }
    if (id !== watchId) { watchId = id; sendEpisode(); }
  }, 500);

  // el tiempo, 10 veces por segundo mientras reproduce; en pausa, cada segundo
  let pausedTick = 0;
  setInterval(() => {
    if (!video || !port || ad) return;
    if (!video.paused || ++pausedTick % 10 === 0) sendState();
  }, 100);

  document.addEventListener("linguaminer:seek-failed", () => post({ type: "seek-failed" }));

  // ---------- ratón: el iframe solo recibe lo que es de LinguaMiner ----------
  let lastX = -1, lastY = -1, swallow = false;
  const grab = () => { if (frame) frame.style.pointerEvents = "auto"; };
  const released = () => frame && !ad && frame.style.pointerEvents === "none";
  // la franja de arriba: ahí baja la barra de comprensión de la app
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
        // Un clic sobre la línea sin mover antes el ratón (la línea apareció
        // bajo el puntero quieto): le llegaría a Netflix y pausaría. Se lo
        // queda LinguaMiner, que lo hace en la palabra que hay ahí.
        if (released() && inside(lastX, lastY)) {
          swallow = true;
          grab();
          post({ type: "click-at", x: lastX, y: lastY });
        } else if (modal && !inside(lastX, lastY)) {
          // con un popup fijado, el editor o la lista abiertos, un clic fuera
          // los cierra (como en la app) y no llega a Netflix
          swallow = true;
          post({ type: "outside-click" });
        }
      }
      if (swallow) stop(e);
    }, true);
  }

  // ---------- teclado: las teclas de LinguaMiner antes que las de Netflix ----------
  // (y que las de asbplayer, que escucha en document: esto es window, en captura)
  // composedPath: el campo donde se escribe, aunque esté dentro de un componente
  const ours = (e) => port && active() && !e.ctrlKey && !e.metaKey && !e.altKey
    && !e.isComposing && !editable(e.composedPath()[0] || e.target);
  window.addEventListener("keydown", (e) => {
    if (!ours(e)) return;
    const k = keyName(e);
    if (k === fsKey) { stop(e); toggleFullscreen(); return; }   // aquí, con el gesto del usuario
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

  // el icono de la extensión enciende y apaga los subtítulos de LinguaMiner
  chrome.runtime.onMessage.addListener((m, _sender, reply) => {
    if (!m || m.type !== "toggle") return;
    enabled = !enabled;
    if (!enabled) unmount();
    else retryAt = 0;
    note(enabled ? S.on : S.off);
    reply({ enabled });
  });
})();
