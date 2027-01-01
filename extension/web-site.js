// The LinguaMiner extension on any page that isn't Netflix or Disney+: what content.js
// needs to know of it (the same as NETFLIX and DISNEY there, and a few things more).
//
// It arrives with content.js, after the click on the icon, only where the video is.
// There is no player to talk to: everything is done on the <video> itself.
var LMSite = LMSite || (() => {
  const { AD_SECS } = LMVideo;
  const AWAY_MS = 3000;            // without a video, between one and the next
  const BAR = 360;                 // over a page with only sound: the height of the overlay

  // ---------- which film ----------
  // a frame the page itself wrote has no address: it is the one of whoever wrote it
  function address() {
    let w = window;
    try {
      while (!/^https?:/.test(w.location.href) && w !== w.parent) w = w.parent;
      return w.location.href;
    } catch (e) { return document.referrer; }
  }
  // The link to give for this video: the page's or, if the player is another site's,
  // the player's, which is the one that knows the film.
  function link() {
    try { return window.top.location.href; } catch (e) { return address(); }
  }

  // the same video with another way of getting to it is still the same
  const NOISE = /^(utm_\w+|fbclid|gclid|dclid|msclkid|yclid|igshid|mc_[ce]id|_ga|_gl|autoplay|expires|signature|nonce|cb|_)$/i;
  function clean(href) {
    let u;
    try { u = new URL(href); } catch (e) { return href; }
    const some = [...u.searchParams].filter(([k]) => !NOISE.test(k));
    // «t=94»: the second to begin at or, in a forum, which conversation it is. It is the
    // second if something else says which film: another number, or a name in the path
    const named = !/\.\w{2,5}$/.test(u.pathname) && (/\d|[^/-]-[^/-]/.test(u.pathname) || some.some(([k]) => !/^(t|start)$/.test(k)));
    const second = named ? /^(\d+h)?(\d+m)?(\d+(\.\d+)?s?)?$/ : /^(\d+h)?(\d+m)?(\d+s)?$/;
    const kept = some.filter(([k, v]) => !(/^(t|start)$/.test(k) && second.test(v) && v));
    const route = /^#[!/]/.test(u.hash) ? u.hash : "";
    return u.origin + u.pathname.replace(/;(?:threadId|jsessionid)=[^/]*$/i, "").replace(/\/$/, "") + "?" + kept.map((p) => p.join("=")).sort().join("&") + route;
  }
  function hash(text) {
    let a = 0x811c9dc5, b = 0x1000193;
    for (let i = 0; i < text.length; i++) {
      a = Math.imul(a ^ text.charCodeAt(i), 0x01000193);
      b = Math.imul(b ^ text.charCodeAt(i), 0x5bd1e995);
    }
    return (a >>> 0).toString(36) + (b >>> 0).toString(36);
  }

  const near = (a, b) => Math.abs(a - b) <= Math.max(3, a * 0.02);
  const film = { v: null, src: "", secs: 0, url: "", id: "", since: 0, from: 0, seen: 0 };
  let before = { v: null, secs: 0, at: 0 };       // the last one that got its name
  let ids = [];                    // the ones of this visit: {base, secs, id}
  let away = 0, live = 0, candidate = "";
  let ad = false;                  // an ad, or something that isn't known yet what it is

  function name(url, v, secs) {
    const at = LMVideo.place(v);
    const base = hash(clean(url)) + (at ? `-${at + 1}` : "");
    const old = ids.find((x) => x.base === base && near(x.secs, secs));
    if (old) return old.id;
    // a short one may be the ad before the film, which is the one the address is for
    const id = secs < AD_SECS ? `${base}-s${Math.round(secs)}`
      : ids.some((x) => x.base === base && x.secs >= AD_SECS) ? `${base}-d${Math.round(secs)}` : base;
    ids = [...ids.slice(-50), { base, secs, id }];
    return id;
  }

  // Every half second. The name stays while the same video goes on, even if the address
  // changes (a page that goes on to another with the video in a corner), and a new one
  // has to hold for two turns.
  function episode() {
    const v = LMVideo.best(film.v), at = Date.now();
    if (!v) {
      away = away || at;
      if (at - away > AWAY_MS) { keep(); Object.assign(film, { v: null, src: "", secs: 0, id: "" }); }
      return film.id;
    }
    away = 0;
    live = LMVideo.live(v) ? live || at : 0;
    if (live) return at - live > AWAY_MS ? "" : film.id;
    const secs = LMVideo.secs(v), url = address();
    if (film.id && v === film.v && v.currentSrc === film.src && near(secs, film.secs)
        && !(url !== film.url && at - film.since < 5000)) {
      film.secs = secs;
      film.seen = performance.now();
      ad = LMVideo.covered(v);
      count(v);
      return film.id;
    }
    const now = `${LMVideo.place(v)} ${v.currentSrc} ${Math.round(secs)} ${url}`;
    if (!secs || now !== candidate) {
      candidate = secs ? now : "";
      ad = !!film.id;
      return film.id;
    }
    // an ad in the middle: in the film's own <video>, over it, or in its place
    const instead = v === film.v || !film.v || LMVideo.above(v, film.v) || !LMVideo.big(film.v);
    if (film.id && url === film.url && instead && LMVideo.isAd(secs, film.secs)) { ad = true; return film.id; }
    // what was asked for when the one before began is of that one, unless it was an ad
    // or it is still there: another video of the same page
    keep();
    const from = before.secs >= AD_SECS && (v === before.v || url !== film.url) ? before.at + 5000 : film.from;
    before = { v, secs, at: performance.now() };
    Object.assign(film, { id: name(url, v, secs), v, src: v.currentSrc, secs, url, since: at, from });
    ad = false;
    return film.id;
  }

  // ---------- its frames per second ----------
  // Subtitles made for the film at another speed drift, and that is known by its frames:
  // each one says at what second of the film it goes. They are looked at for a few
  // seconds, while it plays, until it is known.
  const SPEEDS = [24000 / 1001, 24, 25, 30000 / 1001, 30, 50, 60000 / 1001, 60];
  const LOOK = 12, LOOKS = 5;      // seconds each time, and times at most
  const pace = { id: "", on: false, looks: 0, fps: 0 };
  // The speed whose frames fall on all of these seconds, wherever they begin: 1 is all of
  // them. 0 if there is none: a video whose frames don't go at a steady pace.
  function speed(times) {
    const fits = SPEEDS.map((fps) => {
      let x = 0, y = 0;
      for (const t of times) { x += Math.cos(2 * Math.PI * t * fps); y += Math.sin(2 * Math.PI * t * fps); }
      return Math.hypot(x, y) / times.length;
    });
    const best = Math.max(...fits);
    // the frames of 25 also fall on those of 50: the first one that fits as well
    return times.length < 60 || best < 0.97 ? 0 : SPEEDS[fits.findIndex((f) => f > best - 0.01)];
  }
  function count(v) {
    if (pace.id !== film.id) Object.assign(pace, { id: film.id, looks: 0, fps: 0 });
    if (pace.on || pace.fps || pace.looks >= LOOKS || !film.id || ad || !v.requestVideoFrameCallback) return;
    pace.on = true;
    const id = film.id;
    let times = [];
    const frame = (_now, { mediaTime: t }) => {
      if (film.id !== id || film.v !== v || ad) { pace.on = false; return; }
      if (times.length && Math.abs(t - times[times.length - 1]) > 1) times = [];      // it jumped
      times.push(t);
      if (t - times[0] < LOOK) { v.requestVideoFrameCallback(frame); return; }
      Object.assign(pace, { on: false, looks: pace.looks + 1, fps: speed(times) });
    };
    v.requestVideoFrameCallback(frame);
  }

  // ---------- its title ----------
  const host = (url) => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return ""; } };
  const NAME = host(link()) || location.hostname;
  const plain = (s) => s.toLowerCase().normalize("NFD").replace(/[^a-z0-9]/g, "");
  function tidy(text) {
    const s = (text || "").replace(/\s+/g, " ").replace(/^\s*(\(\d+\+?\)|[▶►⏵])\s*/, "").trim();
    // «The film - Its site»: the site is already said
    return s.replace(/\s+[|–—·-]\s+([^|–—·]+)$/, (all, end) => (plain(end) && plain(NAME).includes(plain(end)) ? "" : all));
  }
  let outer = {};                  // the title and the address of the tab, for a player in a frame
  function title() {
    const own = tidy(document.title);
    const says = own && !/^(video|v[ií]deo|media)?\s*(player|embed(ded)?|reproductor|iframe)?$/i.test(own) && plain(own) !== plain(NAME);
    return (window === window.top || says ? own : tidy(outer.title)) || NAME;
  }

  // ---------- what the page already asked for ----------
  // The addresses that look like the film itself: the newest first, lists before files,
  // and no pieces. They stay here until the person asks for something with them.
  const seen = new Map(), alike = {}, kept = new Map();      // address → when; and by film
  const isFile = (u) => { try { return /\.(mp4|webm|m4a|mp3)$/i.test(new URL(u).pathname); } catch (e) { return false; } };
  // Many players give their lists a name of their own: it is known by what the browser
  // says they are, by the ending somewhere in the address, or by the usual names.
  const LISTS = /\.(?:m3u8|mpd)(?![a-z\d])|\/(?:manifest|playlist|master)(?:[/?(]|$)/i;
  const typed = new Set();         // the ones only the browser says
  const isList = (u) => LISTS.test(u) || typed.has(u);
  const shape = (u) => u.split("?")[0].replace(/\d+/g, "#");
  function ask({ name: u, startTime, contentType }) {
    if (!/^https?:/.test(u)) return;
    if (/mpegurl|dash\+xml/i.test(contentType) && typed.size < 400) typed.add(u);
    if (!isFile(u) && !isList(u)) return;
    const s = shape(u);
    if (!seen.has(u) && !isList(u)) alike[s] = (alike[s] || 0) + 1;
    seen.delete(u);                // the last time it was asked for
    if (alike[s] >= 3) { for (const x of seen.keys()) if (shape(x) === s) seen.delete(x); return; }
    seen.set(u, startTime);
    if (seen.size > 400) seen.delete(seen.keys().next().value);
  }
  try {
    new PerformanceObserver((l) => l.getEntries().forEach(ask)).observe({ type: "resource", buffered: true });
  } catch (e) { /* only what the video itself says */ }

  const MOST = 8;
  function keep() {                // for when it comes back to this film: it won't ask again
    // the last thing asked for may be the next one's list, already
    if (film.id) kept.set(film.id, media(film.seen - 2000));
    if (kept.size > 50) kept.delete(kept.keys().next().value);
  }
  function media(until = Infinity) {
    const now = [...seen].filter(([, at]) => at >= film.from && at <= until).map(([u]) => u).reverse();
    const own = film.v && /^https?:/.test(film.v.currentSrc) ? [film.v.currentSrc] : [];
    const all = [...new Set([...now, ...(kept.get(film.id) || [])])], lists = all.filter(isList), room = MOST - own.length;
    // the first one is usually the one with all the versions
    const some = lists.length > room ? [...lists.slice(0, room - 1), lists.at(-1)] : lists;
    return [...new Set([...own, ...some, ...all.filter((u) => !isList(u))])].slice(0, MOST);
  }
  let locked = null;               // the <video> that asked for a key
  window.addEventListener("encrypted", (e) => { locked = e.target; }, true);
  const more = () => ({ page: link(), tab: window === window.top ? link() : String(outer.url || ""), duration: film.secs,
    locked: !!film.v && locked === film.v, fps: pace.id === film.id ? pace.fps : 0 });

  // ---------- the site's own subtitles ----------
  // out of sight and still there: page-web-subs.js may be reading them from the screen.
  // At once: a player that fades its lines left each one half seen under ours for a moment.
  // (#subtitles-container is TED's; the one of the <video> is what Chrome itself draws, for a
  // player that turns its track on again each time it is turned off below)
  const CSS = `.vjs-text-track-display, .jw-captions, .jw-text-track-container, .plyr__captions, .shaka-text-container,
    .mejs__captions-layer, .mejs-captions-layer, .bmpui-ui-subtitle-overlay, .vp-captions, .ytp-caption-window-container,
    .fp-captions, .fp-subtitle, .art-subtitle, .dplayer-subtitle, .vds-captions, .clappr-subtitle, .oo-tts-layer, .ttml-rendering-div,
    .flowplayer .fp-cue, .html5-captions, .player-timedtext, media-controller #subtitles-container,
    video::-webkit-media-text-track-container, [data-linguaminer-line] { opacity: 0 !important; transition: none !important; }`;
  const shown = new Set();         // the tracks that were showing
  function hideTracks(v, on) {
    if (on) {
      for (const t of v.textTracks || []) if (t.mode === "showing") { t.mode = "hidden"; shown.add(t); }
      return;
    }
    for (const t of shown) if (t.mode === "hidden") t.mode = "showing";
    shown.clear();
  }

  // ---------- where the overlay goes ----------
  const style = (el, css) => { for (const k in css) if (el.style.getPropertyValue(k) !== css[k]) el.style.setProperty(k, css[k], "important"); };
  let last = null;                 // while the player hides it, for an ad, it stays where it was
  function area(v) {
    if (LMVideo.sound(v)) {
      const h = Math.min(BAR, innerHeight);
      return { x: 0, y: innerHeight - h, w: innerWidth, h };
    }
    const r = LMVideo.box(v);
    if (!r.width && last) return last;
    // larger than the window, it is cut by it
    const w = Math.min(r.width, innerWidth), h = Math.min(r.height, innerHeight);
    return last = { x: w < r.width ? 0 : r.left, y: h < r.height ? 0 : r.top, w, h };
  }
  const fills = (a) => a.w >= innerWidth - 2 && a.h >= innerHeight - 2;

  // A dialog leaves out everything that isn't inside it, and so does what is in fullscreen:
  // outside, the overlay is seen but the mouse goes through it.
  function home(v) {
    for (let el = v; el; el = LMVideo.up(el)) {
      if (el.matches(":fullscreen")) return el === v ? sheet() : el;
      if (el.localName === "dialog" && el.matches(":modal")) return el;
    }
    return document.documentElement;
  }
  // Nothing fits in a <video> that is in fullscreen by itself. Above it, only a modal dialog
  // gets the mouse, and then the video doesn't: so the overlay goes in a dialog, which is
  // modal while it is LinguaMiner's turn (above) and lets everything through the rest.
  let layer = null;
  function sheet() {
    if (layer && layer.isConnected) return layer;
    layer = document.createElement("dialog");
    layer.setAttribute("popover", "manual");
    layer.setAttribute("data-linguaminer-sheet", "");
    layer.autofocus = true;                  // the keys, for the page: not for the frame
    layer.addEventListener("cancel", (e) => e.preventDefault());
    style(layer, { position: "fixed", inset: "0", width: "100%", height: "100%", "max-width": "none", "max-height": "none",
      margin: "0", padding: "0", border: "0", outline: "0", background: "transparent", overflow: "hidden" });
    const css = document.createElement("style");
    css.textContent = "[data-linguaminer-sheet]::backdrop { background: none !important; }";
    layer.appendChild(css);
    document.documentElement.appendChild(layer);
    return layer;
  }
  function above(on) {
    if (!layer || !layer.isConnected || on === layer.open) return;
    if (on) { layer.hidePopover(); layer.showModal(); } else { layer.close(); layer.showPopover(); }
  }
  function putAway() { if (layer) layer.remove(); layer = null; }
  // A word's notes and the card editor don't fit over a small video: the overlay goes on
  // above it and to its sides (what it doesn't draw there is still the page's), and the
  // app is told how high the line goes, to leave it on the video.
  const WIDTH = 560, HEIGHT = 460, LINE = 0.13;
  function room(v = film.v) {
    const a = area(v), w = Math.max(a.w, Math.min(WIDTH, innerWidth)), h = Math.max(a.h, Math.min(HEIGHT, innerHeight));
    if (LMVideo.sound(v) || (w === a.w && h === a.h)) return { ...a, line: 0 };
    const x = Math.max(Math.min(0, a.x), Math.min(a.x + (a.w - w) / 2, innerWidth - w));
    const y = Math.max(a.y + a.h - h, -scrollY);         // there is nothing above the page
    return { x, y, w, h, line: Math.round(y + h - (a.y + a.h) + a.h * LINE) };
  }
  // Over the video and nothing else: the page goes on around it. In fullscreen, in the
  // layer Chrome has for what goes above everything, which also covers a <video>.
  const at = { x: 0, y: 0 };
  function place(frame, v) {
    const full = !!document.fullscreenElement, held = !!layer && frame.parentNode === layer;
    if (!held) putAway();
    else if (!layer.open && !layer.matches(":popover-open")) layer.showPopover();
    if ((full && !held) !== frame.hasAttribute("popover")) {
      if (full && !held) { frame.setAttribute("popover", "manual"); frame.showPopover(); }
      else { frame.hidePopover(); frame.removeAttribute("popover"); }
    }
    const a = room(v), bar = full || fills(a) || LMVideo.sound(v);
    style(frame, { position: bar ? "fixed" : "absolute", inset: "auto", width: `${a.w}px`, height: `${a.h}px`,
      "max-width": "none", "max-height": "none", "min-width": "0", "min-height": "0", display: "block",
      margin: "0", padding: "0", border: "0", background: "transparent", transform: "none", overflow: "hidden" });
    for (let i = 0; i < 2; i++) {      // wherever the page's own styles count from
      style(frame, { left: `${at.x}px`, top: `${at.y}px` });
      const r = frame.getBoundingClientRect();
      if (Math.abs(r.left - a.x) < 0.6 && Math.abs(r.top - a.y) < 0.6) break;
      at.x += a.x - r.left;
      at.y += a.y - r.top;
    }
  }

  // ---------- is it the video they are using? ----------
  // The keys are the page's until then: in a long article with a video, the arrows
  // move the article.
  let hands = true, over = false;
  function on(e) {
    if (!film.v) return false;
    const a = area(film.v), target = e.composedPath ? e.composedPath()[0] : e.target;
    if (e.clientX >= a.x && e.clientX <= a.x + a.w && e.clientY >= a.y && e.clientY <= a.y + a.h) return true;
    // or its controls, in a bar under it: something that holds both and is hardly larger
    for (let el = LMVideo.up(film.v); el; el = LMVideo.up(el)) {
      const r = LMVideo.box(el);
      if (r.width > a.w + 60 || r.height > a.h + 90) return false;
      if (el.contains(target)) return true;
    }
    return false;
  }
  window.addEventListener("pointermove", (e) => { over = on(e); }, true);
  window.addEventListener("pointerdown", (e) => { hands = over = on(e); }, true);
  window.addEventListener("play", (e) => { if (e.target === film.v) hands = true; }, true);
  function using() {
    if (!film.v) return false;
    const a = area(film.v);
    return fills(a) || ((hands || over) && a.y < innerHeight && a.y + a.h > 0);
  }

  // Its own button if it has one: the player gets its controls along. If nothing
  // happens, the video alone.
  function full(v) {
    const says = /full.?screen/i;
    for (let el = LMVideo.up(v), n = 0; el && el !== document.documentElement && n < 12; el = LMVideo.up(el), n++) {
      const b = [...el.querySelectorAll("button, [role=button]")].find((x) =>
        says.test(`${x.getAttribute("class") || ""} ${x.getAttribute("aria-label") || ""} ${x.title || ""} ${x.id || ""}`));
      if (!b) continue;
      b.click();
      setTimeout(() => { if (!document.fullscreenElement) alone(v); }, 400);
      return;
    }
    alone(v);
  }
  const alone = (v) => { if (v.requestFullscreen) v.requestFullscreen().catch(() => {}); };

  return {
    id: "web",
    name: NAME,
    asked: true,                   // it starts with a click, not by itself
    episode, title, media: () => media(), more, place, area, room, home, above, putAway, using, full, hideTracks,
    video: () => film.v,
    clock: (v) => ({ t: v.currentTime, dur: LMVideo.secs(v) }),
    play: (v) => { v.play().catch(() => {}); },
    pause: (v) => v.pause(),
    seek: (v, t) => { v.currentTime = t; },
    ad: () => ad,
    live: () => !!live && Date.now() - live > AWAY_MS,
    // A short video without subtitles may be the ad: say so only if it stops, or goes on.
    // Most ads last less than 45 seconds, and the app waits 20 for an answer.
    hold: () => film.secs < AD_SECS && film.v && !film.v.paused && !film.v.ended
      && Date.now() - film.since < (film.secs < 45 ? 17000 : 8000),
    subsCss: CSS,
    fullscreen: "",
    set outer(t) { outer = t; },
  };
})();
