// The LinguaMiner extension on Disney+: finds the subtitles of what is playing.
// Runs inside the page (MAIN world), next to page-disney.js. On Netflix it is
// page-subs.js.
//
// Disney+ hands its player, as JSON, the address of a list (HLS) with the subtitle
// tracks. Each track is another list, of WebVTT files of about five minutes each
// (25 Dec 2026: 21 for a film). This looks at that address as it goes by, without
// changing what Disney+ asks for, and reads the text of the language being studied.
// It never touches video or audio.
(() => {
  // with two copies installed, everything would be read twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-subs")) return;
  root.setAttribute("data-linguaminer-subs", "1");

  const AT_ONCE = 4;              // files at a time
  const TRIES = 3;
  const films = [];               // {id, urls, tracks, main, total}, the oldest first
  const realFetch = window.fetch.bind(window);
  const realParse = JSON.parse;

  // ---------- the address, as it goes by ----------
  function listsIn(value) {
    const found = new Set(), todo = [value];
    for (let i = 0; i < todo.length && i < 20000; i++) {
      const v = todo[i];
      if (typeof v === "string") { if (/^https:\/\/[^?#]+\.m3u8(?:[?#]|$)/.test(v)) found.add(v); }
      else if (v && typeof v === "object") todo.push(...Object.values(v));
    }
    return [...found];
  }

  let count = 0;
  JSON.parse = function (...args) {
    const value = realParse.apply(this, args);
    try {
      const urls = typeof args[0] === "string" && args[0].includes(".m3u8") ? listsIn(value) : [];
      if (urls.length && !films.some((f) => f.urls[0] === urls[0])) {
        films.push({ id: `d${++count}`, urls });
        if (films.length > 5) films.shift();
      }
    } catch (e) {
      // whatever happens here, Disney+ gets its JSON
    }
    return value;
  };

  // ---------- reading ----------
  async function get(url) {
    const r = await realFetch(url, { cache: "no-store", signal: AbortSignal.timeout(20000) });
    if (!r.ok) throw new Error(r.status);
    return r.text();
  }

  // a film's list or a track's text: up to three times, with no hurry to ask again
  const gaveUp = (x) => !x.done && !x.busy && (x.tries || 0) >= TRIES;
  function attempt(x, job) {
    if (x.done || x.busy || gaveUp(x)) return;
    x.busy = true;
    x.tries = (x.tries || 0) + 1;
    job(x).then(() => { x.done = true; }, () => {})
      .then(() => { setTimeout(() => { x.busy = false; }, x.done ? 0 : 2000); });
  }

  function tracksIn(text, url) {
    const tracks = [];
    for (const line of text.split(/\r?\n/)) {
      if (!line.startsWith("#EXT-X-MEDIA:")) continue;
      const a = Object.fromEntries([...line.matchAll(/([A-Z0-9-]+)=(?:"([^"]*)"|([^,]*))/g)]
        .map((m) => [m[1], m[2] ?? m[3]]));
      // «forced»: only the signs that show in the picture
      if (a.TYPE !== "SUBTITLES" || !a.URI || a.FORCED === "YES" || /--forced--/.test(a.NAME)) continue;
      tracks.push({ id: `${a.LANGUAGE}/${a.NAME}`, lang: a.LANGUAGE || "", label: a.NAME || a.LANGUAGE,
                    cc: /describes-music-and-sound/.test(a.CHARACTERISTICS) || /\[CC\]/.test(a.NAME),
                    url: new URL(a.URI, url).href });
    }
    return tracks;
  }

  // The list is cut where the logo in front and the dubbing cards at the end join
  // the film; each piece counts its own time. The film is the longest.
  function filesIn(text, url) {
    const pieces = [{ files: [], dur: 0 }];
    let len = 0;
    for (const line of text.split(/\r?\n/).map((l) => l.trim())) {
      const piece = pieces[pieces.length - 1];
      if (line === "#EXT-X-DISCONTINUITY") pieces.push({ files: [], dur: 0 });
      else if (line.startsWith("#EXTINF:")) len = parseFloat(line.slice(8)) || 0;
      else if (line && !line.startsWith("#")) {
        piece.files.push({ at: piece.dur, url: new URL(line, url).href });
        piece.dur += len;
      }
    }
    const main = pieces.reduce((a, b) => (b.dur > a.dur ? b : a));
    return { files: main.files, main: main.dur, total: pieces.reduce((n, p) => n + p.dur, 0),
             whole: /^#EXT-X-ENDLIST/m.test(text) };      // without it, it is still being written: live
  }

  // the list of a film, and how long it is by one of its tracks
  async function readFilm(film, lang, spoken) {
    let text = "", url = "";
    for (url of film.urls) {
      text = await get(url).catch(() => "");
      if (/^#EXT-X-MEDIA:.*TYPE=SUBTITLES/m.test(text)) break;
    }
    if (!text) throw new Error("no list");
    film.tracks = tracksIn(text, url);
    const track = choose(film.tracks, lang, spoken) || film.tracks[0];
    if (!track) return;
    track.list = filesIn(await get(track.url), track.url);
    film.main = track.list.main;
    film.total = track.list.total;
  }

  async function readTrack(track) {
    track.list = track.list || filesIn(await get(track.url), track.url);
    if (!track.list.whole) { track.tries = TRIES; throw new Error("live"); }
    const left = track.list.files.filter((f) => f.text === undefined);
    let failed = false;
    await Promise.all(Array.from({ length: AT_ONCE }, async () => {
      for (let f; !failed && (f = left.shift());)
        try { f.text = await get(f.url); } catch (e) { failed = true; }
    }));
    if (failed) throw new Error("a file is missing");
    track.text = join(track.list.files);
    track.list.files = [];
    if (!track.text) { track.tries = TRIES; throw new Error("empty"); }
  }

  // ---------- many files, one text ----------
  const TIME = /(?:(\d+):)?(\d{1,2}):(\d{1,2}[.,]\d+)/.source;
  const CUE = new RegExp(`^\\s*${TIME}\\s+-->\\s+${TIME}`);
  const secs = (h, m, s) => (h || 0) * 3600 + m * 60 + Number(s.replace(",", "."));

  function cuesIn({ at, text }) {
    const cues = [];
    let cue = null;
    for (const line of text.split(/\r\n?|\n/)) {
      const m = CUE.exec(line);
      if (m) cues.push(cue = { start: secs(m[1], m[2], m[3]), end: secs(m[4], m[5], m[6]), text: [] });
      else if (!line.trim()) cue = null;
      else if (cue) cue.text.push(line);
    }
    return { at, cues };
  }

  function join(files) {
    const read = files.map(cuesIn);
    // The times are the film's, but some files count from their own start: then the
    // last one's fall before its place.
    const last = read.filter((f) => f.cues.length).pop();
    if (!last) return "";
    const own = last.cues[last.cues.length - 1].start < last.at;
    const stamp = (t) => new Date(Math.max(0, Math.round(t * 1000))).toISOString().slice(11, 23);
    const out = new Set();         // a line on both sides of a cut comes in the two files
    for (const f of read) {
      const by = own ? f.at : 0;
      for (const c of f.cues)
        if (c.text.length) out.add(`${stamp(c.start + by)} --> ${stamp(c.end + by)}\n${c.text.join("\n")}\n`);
    }
    return out.size ? `WEBVTT\n\n${[...out].join("\n")}` : "";
  }

  // ---------- which one ----------
  const base = (code) => String(code || "").toLowerCase().split("-")[0];

  // the one that goes with the audio: captions copy what is said, the others translate it
  function choose(tracks, lang, spoken) {
    const score = (t) => (t.cc ? 2 : 0) + (t.lang.toLowerCase() === spoken ? 1 : 0);
    return tracks.filter((t) => base(t.lang) === base(lang)).sort((a, b) => score(b) - score(a))[0] || null;
  }

  // page-disney.js knows which player is the good one
  let heard = null;
  document.addEventListener("linguaminer:clock", (e) => { heard = e.detail; });
  function clock() {
    heard = null;
    document.dispatchEvent(new CustomEvent("linguaminer:ask-clock"));
    try { return realParse(heard); } catch (e) { return null; }
  }

  // Nothing says which film each list is of, and the next episode's comes before
  // this one ends: it is the one that lasts what the player says.
  let now = { film: null, dur: 0, path: "", odd: 0 };
  function playing(dur, lang, spoken) {
    if (now.film && Math.abs(dur - now.dur) < 1) return now.film;
    for (const f of films) attempt(f, () => readFilm(f, lang, spoken));
    if (films.some((f) => !f.done && !gaveUp(f))) return null;        // still reading
    const off = (f) => Math.min(Math.abs(f.total - dur), Math.abs(f.main - dur));
    const film = films.filter((f) => f.main > dur * 0.8 && f.main < dur + 30)
      .sort((a, b) => off(a) - off(b) || films.indexOf(b) - films.indexOf(a))[0];
    if (!film) return null;
    // the player changed before the address: content.js would take it for the previous one
    if (now.film && film !== now.film && location.pathname === now.path) {
      now.odd = now.odd || Date.now();
      if (Date.now() - now.odd < 5000) return null;
    }
    now = { film, dur, path: location.pathname, odd: 0 };
    return film;
  }

  // content.js asks twice a second until it has them. `have`: the last answer it got
  document.addEventListener("linguaminer:want-subs", (e) => {
    let lang, have;
    try { ({ lang, have } = realParse(e.detail)); } catch (err) { return; }
    const time = clock();
    if (!lang || !time || !time.dur) return;            // its player doesn't know yet
    const spoken = String(time.spoken || "").toLowerCase();
    const film = playing(time.dur, lang, spoken);
    if (!film) return;
    const track = choose(film.tracks, lang, spoken);
    const answer = (state, more) => {
      const key = [film.id, lang, state, track ? track.id : ""].join("/");
      if (key !== have) document.dispatchEvent(new CustomEvent("linguaminer:subs", {
        detail: JSON.stringify({ key, film: film.id, lang, state, ...more }) }));
    };
    if (!track) answer("none");
    else if (track.text) answer("ok", { label: track.label, format: "vtt", text: track.text });
    else if (gaveUp(track)) answer("failed");
    else attempt(track, readTrack);
  });
})();
