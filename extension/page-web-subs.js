// The LinguaMiner extension on any page with a player: finds the subtitles of what is
// playing. Runs inside the page (MAIN world), in the frame that has the <video>, once
// the extension's icon is clicked: the page has usually loaded by then. On Netflix it
// is page-subs.js and on Disney+ page-disney-subs.js; content.js talks to the three
// the same way.
//
// It goes by how subtitles arrive, not by which player it is. The best first:
//   1. the files the player declares: <track>, video.js, JW Player
//   2. the lists of the film (HLS, DASH), among what the page has asked for
//   3. loose files the page has asked for, in any of the usual formats
//   4. the lines the browser already holds, if they cover the film
// All of them come out as WebVTT. It only reads text, the same the page's player can
// read, and changes nothing in the page.
(() => {
  // with two copies installed, everything would be read twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-subs")) return;
  root.setAttribute("data-linguaminer-subs", "1");

  const AT_ONCE = 4;              // files at a time
  const TRIES = 3;
  const MAX_BYTES = 5e6;          // for a film, all in all
  const MAX_GUESS = 8;            // files that don't say their language
  const WAIT = 6000;              // before saying there are none: some players add them late
  const parse = JSON.parse;
  const now = () => performance.now();
  // what won't get better by asking again
  const over = (why) => Object.assign(new Error(why), { over: true });
  const list = (x) => { try { return Array.from(x || []); } catch (e) { return []; } };

  // ---------- languages ----------
  const NAMED = "ca es fr en de pt it nl ru zh ja ko ar pl sv da no nb fi el tr uk ro cs hu he hi eu gl".split(" ");
  const nameOf = (where, type = "language") => new Intl.DisplayNames([where], { type, fallback: "none" });

  // "en", "en-US", "en_us", "eng" → "en"; "" if it isn't a language
  function code(text) {
    const m = /^([a-z]{2,3})(?![a-z])/i.exec(String(text || "").trim());
    const lang = m && new Intl.Locale(m[1]).language;
    return lang && !/^(?:und|mul|mis|zxx)$/.test(lang) && nameOf("en").of(lang) ? lang : "";
  }

  // "English", "Inglés (CC)", "anglais" → "en"
  let names = null;
  function named(label) {
    if (!names) {
      names = new Map();
      for (const where of NAMED.map((c) => nameOf(c)))
        for (const c of NAMED) names.set((where.of(c) || "").toLowerCase(), c);
    }
    if (/^[a-z]{2,3}(?:[-_][a-z\d]{2,4})?$/i.test(label)) return code(label);
    return label.toLowerCase().split(/[^\p{L}]+/u).map((w) => names.get(w)).find(Boolean) || "";
  }

  // The commonest words of each one that the others don't have: a file that doesn't
  // say its language says it with them.
  const WORDS = Object.fromEntries(Object.entries({
    ca: "amb els les i per què això una molt són aquest tot ho jo també però meu ara més tinc no és el la de que hi ets estic aquí vols",
    es: "con los las y por qué esto una muy son este todo lo yo también pero mi ahora más tengo no es el la de que está estoy aquí quieres",
    fr: "je ne pas les des est et une vous dans pour c'est il mais avec tout sur nous qui ce que le la de tu moi elle",
    en: "the and you to of is that it what i'm for this not have are with be don't it's i a he she was we",
    de: "und ich nicht das die ist der sie ein zu es wir mit was den auf du er mir hier",
    pt: "com os as e por isso uma muito são este tudo eu também mas meu agora mais você em do da não é o a de que está aqui",
    it: "con gli le e per questo una molto sono tutto io anche ma mio ora più di il ho che non è la un cosa sei qui",
    nl: "het een en van ik je niet dat is de wat we zijn voor met maar dit hij ze hier",
  }).map(([lang, words]) => [lang, new Set(words.split(" "))]));
  function heard(cues) {
    const words = cues.slice(0, 400).map((c) => c.text).join(" ").slice(0, 20000)
      .toLowerCase().replace(/’/g, "'").match(/[\p{L}·']+/gu) || [];
    const [a, b] = Object.entries(WORDS).map(([lang, set]) => [words.filter((w) => set.has(w)).length, lang])
      .sort((x, y) => y[0] - x[0]);
    return a[0] >= 5 && a[0] > words.length * 0.15 && a[0] > b[0] * 1.2 ? a[1] : "";
  }

  // ---------- lines ----------
  const TIME = /(?:(\d{1,3}):)?(\d{1,2}):(\d{1,2}(?:[.,]\d{1,6})?)/.source;
  const ARROW = new RegExp(`^\\s{0,9}${TIME}\\s{0,9}-->\\s{0,9}${TIME}`);
  const secs = (h, m, s) => (h || 0) * 3600 + m * 60 + Number(s.replace(",", "."));

  function linesIn(text) {
    const cues = [];
    let cue = null;
    for (const line of text.split(/\r\n?|\n/)) {
      const m = line.includes("-->") && ARROW.exec(line.slice(0, 200));
      if (m) cues.push(cue = { start: secs(m[1], m[2], m[3]), end: secs(m[4], m[5], m[6]), text: "" });
      else if (!line.trim()) cue = null;
      else if (cue) cue.text += (cue.text && "\n") + line;
    }
    return { cues };
  }

  // In order, and once: a line on both sides of a cut comes in the two pieces, and an
  // animated one comes once per frame.
  function tidy(cues) {
    const last = new Map(), out = [];
    for (const c of cues.filter((x) => x.text.trim() && x.end >= x.start).sort((a, b) => a.start - b.start)) {
      const before = last.get(c.text);
      if (before && c.start - before.end < 0.1) before.end = Math.max(before.end, c.end);
      else { out.push(c); last.set(c.text, c); }
    }
    return out;
  }
  const stamp = (t) => new Date(Math.max(0, Math.round(t * 1000))).toISOString().slice(11, 23);
  const vtt = (cues) => `WEBVTT\n\n${cues.map((c) => `${stamp(c.start)} --> ${stamp(c.end)}\n`
    + `${c.text.split(/\r\n?|\n/).filter((l) => l.trim()).join("\n")}\n`).join("\n")}`;

  // The pictures of the time bar, the chapters and other data come in the same files.
  // What a track says it is doesn't tell: Fluid Player's subtitles say «metadata»
  // (seen on 25 Dec 2026).
  function isTalk(cues) {
    const data = /#xywh=|^\s{0,9}\[?\{\s{0,9}"|\.(?:jpe?g|png|webp|gif|avif)\s{0,9}(?:[?#]|$)/i;
    const odd = cues.filter((c) => c.end - c.start > 25 || data.test(c.text.slice(0, 500)));
    return odd.length * 2 < cues.length;
  }

  // Players that load as they go hold the next minutes and what was seen before. The
  // whole film leaves no long gap: neither at the start, nor in the middle, nor at the end.
  function whole(cues, dur) {
    const most = Math.min(480, Math.max(60, dur / 4));
    let at = 0;
    for (const c of cues) {
      if (c.start - at > most) return false;
      at = Math.max(at, c.end);
    }
    return dur - at <= most;
  }

  // ---------- reading ----------
  let open = 0;
  const queue = [];
  // like the page asks: the second time with its session, for a file on another host
  async function get(url, film, tries) {
    if (open >= AT_ONCE) await new Promise((ok) => queue.push(ok)); else open++;
    try {
      const r = await fetch(url, { credentials: tries === 2 ? "include" : "same-origin", signal: AbortSignal.timeout(20000) });
      if (!r.ok) throw new Error(r.status);
      const type = r.headers.get("content-type") || "";
      if (/^(?:video|audio|image|font)\//i.test(type) && !/mpegurl/i.test(type)) throw over("not text");
      const parts = [], reader = r.body.getReader();
      for (let p; !(p = await reader.read()).done;) {
        film.left -= p.value.length;
        if (film.left < 0) { reader.cancel().catch(() => {}); throw over("too much"); }
        parts.push(p.value);
      }
      return { text: decode(new Uint8Array(await new Blob(parts).arrayBuffer()), type), url: r.url || url };
    } finally {
      const next = queue.shift();
      if (next) next(); else open--;
    }
  }

  // UTF-8, or what the server says, or the one of the old .srt files
  function decode(bytes, type) {
    const charset = (/charset=["']?([\w-]+)/i.exec(type) || [])[1];
    const wide = { "255,254": "utf-16le", "254,255": "utf-16be" }[bytes.slice(0, 2).join()];
    for (const name of [wide || "utf-8", charset])
      try { return new TextDecoder(name, { fatal: true }).decode(bytes); } catch (e) { /* the next one */ }
    return new TextDecoder("windows-1252").decode(bytes);
  }

  // up to three times, with no hurry to ask again
  const gaveUp = (x) => !x.done && !x.busy && x.tries >= TRIES;
  function attempt(x, job) {
    if (x.done || x.busy || gaveUp(x)) return;
    x.busy = true;
    x.tries++;
    job(x).then(() => { x.done = true; }, (e) => { if (e.over) x.tries = TRIES; })
      .then(() => { setTimeout(() => { x.busy = false; }, x.done || gaveUp({ ...x, busy: false }) ? 0 : 2000); });
  }

  async function readTrack(film, t) {
    let cues;
    try {
      cues = linesIn((await get(t.url, film, t.tries)).text).cues;
    } catch (e) {
      if (!t.el) throw e;
      cues = await byBrowser(t.el);
    }
    settle(film, t, cues);
  }

  // The browser may load a file the page may not read: it is put on for a moment,
  // hidden, and then goes back to how it was.
  async function byBrowser(el) {
    const back = lend(el.track);
    try {
      for (let i = 0; i < 20 && el.readyState < 2; i++) await new Promise((ok) => setTimeout(ok, 250));
      if (el.readyState !== 2) throw new Error("not loaded");
      return held(el.track);
    } finally {
      back();
    }
  }
  function lend(text) {
    if (text.mode !== "disabled") return () => {};
    text.mode = "hidden";
    return () => { if (text.mode === "hidden") text.mode = "disabled"; };      // unless someone turned it on
  }
  const held = (text) => list(text.cues).slice(0, 20000).filter((c) => typeof c.text === "string")
    .map((c) => ({ start: c.startTime, end: c.endTime, text: c.text }));

  // what was read, if it really is the subtitles of this film
  function settle(film, t, cues) {
    cues = tidy(cues);
    if (!cues.length) throw over("empty");
    if (!isTalk(cues)) { t.not = true; return; }
    if (t.guess) t.lang = heard(cues) || t.lang;
    t.text = vtt(cues);
  }

  // ---------- the tracks of a film ----------
  const FORCED = /forced|forcé|forzad|forçad|erzwungen|\bsigns\b/i;          // only what is written in the picture
  const DEAF = /\bcc\b|\bsdh\b|closed.?caption|hearing|malentendant|sourd|sord[oa]s|h[öo]rgesch|geh[öo]rlos|doven/i;
  const AUTO = /\bauto|\basr\b|generated/i;

  // {url, lang, label, kind, rank}: what the source says. What is read stays with it.
  function track(film, id, said) {
    let t = film.tracks.get(id);
    if (!t) film.tracks.set(id, t = { n: film.tracks.size + 1, tries: 0, rank: -1, lang: "" });
    if (said.rank <= t.rank) return t;
    const label = String(said.label || "").replace(/[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "").trim().slice(0, 100);
    const lang = code(said.lang) || named(label);
    return Object.assign(t, said, { label, lang: lang || t.lang, guess: !lang,
      forced: FORCED.test(label) || /forced/i.test(said.kind), cc: /captions/i.test(said.kind) || DEAF.test(label),
      auto: AUTO.test(label), data: /metadata|chapters|thumb/i.test(`${said.kind} ${label}`) });
  }
  const score = (t) => (t.guess ? 0 : 100) + (t.auto ? 0 : 50) + (t.data ? 0 : 20) + (t.cc ? 0 : 10) + t.rank;
  const usable = (t) => !t.not && !t.forced && !t.part && !gaveUp(t) && !(t.other > now());

  // 1. what the player declares
  function declared(film) {
    return list(film.v.querySelectorAll("track")).filter((el) => el.src)
      .map((el) => track(film, el.src, { url: el.src, lang: el.srclang, label: el.label, kind: el.kind, el, rank: 3 }));
  }

  // 4. the lines the browser holds of the tracks without a file. A track that is off
  // doesn't show them: it is put on and off again before anyone notices.
  const ids = new WeakMap();
  let made = 0;
  function inMemory(film) {
    const files = new Set(list(film.v.querySelectorAll("track")).filter((el) => el.src).map((el) => el.track));
    return list(film.v.textTracks).filter((text) => !files.has(text)).map((text) => {
      if (!ids.has(text)) ids.set(text, `memory ${++made}`);
      return track(film, ids.get(text), { lang: text.language, label: text.label, kind: text.kind, held: text, rank: 0, count: -1, at: 0 });
    });
  }
  function remember(film, t) {
    if (t.text || now() - t.at < 1500) return;
    const back = lend(t.held);
    const cues = held(t.held);
    back();
    t.at = now();
    t.part = cues.length !== t.count || !cues.length || !whole(tidy(cues), film.dur);
    t.count = cues.length;
    if (!t.part) settle(film, t, cues);
  }
  // some players load the lines of a track when it is on
  function turnOn(t) {
    if (t.lent || t.count || t.held.mode !== "disabled") return;
    const back = lend(t.held);
    t.lent = true;
    setTimeout(() => { t.lent = "done"; back(); }, 8000);
  }

  // ---------- what is playing ----------
  function videosIn(place) {
    return [...place.querySelectorAll("video"),
            ...list(place.querySelectorAll("*")).flatMap((el) => (el.shadowRoot ? videosIn(el.shadowRoot) : []))];
  }
  let watched = null, videos = [], looked = -Infinity;
  function theVideo() {
    if (now() - looked > 2000 || !watched || !watched.isConnected) { videos = videosIn(document); looked = now(); }
    // there may be others: adverts, the same film in small, one that plays alone and mute
    const size = (v) => { const b = v.getBoundingClientRect(); return b.width * b.height; };
    const worth = (v) => size(v) * (v.paused ? 1 : 4) * (v.muted ? 1 : 2) * (v === watched ? 2 : 1);
    const all = videos.filter((v) => v.isConnected && (v.currentSrc || v.srcObject) && size(v) > 0);
    watched = all.reduce((a, b) => (a && worth(a) >= worth(b) ? a : b), null);
    return watched;
  }

  const films = [];               // the last ones
  let count = 0;
  function filmOf(v) {
    const src = v.currentSrc || `object ${Math.round(v.duration)}`;
    let film = films.find((f) => f.v === v && f.src === src);
    if (!film) {
      films.push(film = { id: `w${++count}`, v, src, tracks: new Map(), given: {}, left: MAX_BYTES });
      if (films.length > 6) films.shift();
    }
    film.dur = v.duration;
    if (film.dur > 0 && film.since === undefined) film.since = now();
    return film;
  }

  // After changing the video, a page may keep the tracks of the one before for a moment.
  // The same text is only good if it is the same film, in another quality.
  function ofAnother(film, t, all) {
    if (!films.some((f) => f !== film && Math.abs(f.dur - film.dur) >= 1
      && Object.values(f.given).some((x) => x.text === t.text))) return false;
    for (const x of all) if (x.rank === t.rank) x.other = now() + 5000;
    t.other = Infinity;
    return true;
  }

  // the track in that language, null while it is still looking, or {state}
  function find(film, lang) {
    const all = declared(film);
    const best = () => all.filter((t) => t.lang === lang && usable(t)).sort((a, b) => score(b) - score(a))[0];
    let t = best();
    if (!t || t.guess) {
      if (!(film.dur > 0)) return null;
      if (!best()) {
        const mine = inMemory(film);
        for (const x of mine) if (x.lang === lang || !x.lang) remember(film, x);
        all.push(...mine);
      }
      t = best();
    }
    if (t && t.text) return ofAnother(film, t, all) ? null : t;
    if (t) { attempt(t, (x) => readTrack(film, x)); return null; }
    const unknown = all.filter((x) => !x.lang && x.url && !x.text && usable(x)).slice(0, MAX_GUESS);
    for (const x of unknown) attempt(x, (y) => readTrack(film, y));
    if (unknown.length) return null;
    if (now() - film.since < WAIT) return null;

    const left = all.filter((x) => x.lang === lang && !x.not && !x.forced && !(x.other > now()));
    for (const x of left) if (x.held) turnOn(x);
    if (left.some((x) => x.lent === true)) return null;
    if (left.length) return { state: "failed" };
    return { state: "none", langs: [...new Set(all.filter((x) => x.lang && !x.not && !x.forced).map((x) => x.lang))]
      .filter((l) => l !== lang).sort() };
  }

  // content.js asks twice a second. `have`: the last answer it got
  document.addEventListener("linguaminer:want-subs", (e) => {
    try {
      const { lang, have } = parse(e.detail) || {};
      const v = typeof lang === "string" && lang ? theVideo() : null;
      if (!v) return;
      const film = filmOf(v);
      const t = film.given[lang] || find(film, lang);
      if (!t) return;
      if (t.text) film.given[lang] = t;
      const key = [film.id, lang, t.state || "ok", t.n || (t.langs || []).join("+")].join("/");
      if (key === have) return;
      const label = t.text && `${t.label || t.lang}${t.guess ? ` (${t.lang}?)` : ""}`;
      document.dispatchEvent(new CustomEvent("linguaminer:subs", { detail: JSON.stringify({ key, film: film.id, lang,
        ...(t.text ? { state: "ok", label, format: "vtt", text: t.text } : t) }) }));
    } catch (err) {
      // whatever happens here, the page doesn't notice
    }
  });
})();
