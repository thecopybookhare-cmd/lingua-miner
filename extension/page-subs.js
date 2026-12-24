// The LinguaMiner extension on Netflix: finds the subtitles of what is playing.
// Runs inside the page (MAIN world), next to page.js.
//
// Netflix hands its player the list of subtitle tracks as JSON. This looks at
// that list as it goes by, without changing what Netflix asks for, and reads the
// text file of the language being studied. It never touches video or audio.
//
// Netflix renames these fields every few months, so tracks are recognised by
// their shape: things with a language and a file in one of the known formats.
// What is known about that list was checked against Subadub (MIT),
// https://github.com/rsimmons/subadub.
(() => {
  // with two copies installed, everything would be read twice (see content.js)
  const root = document.documentElement;
  if (root.hasAttribute("data-linguaminer-subs")) return;
  root.setAttribute("data-linguaminer-subs", "1");

  // the text ones, best first; the ones made of pictures can't be read
  const FORMATS = [["webvtt-lssdh-ios8", "vtt"], ["imsc1.1", "ttml"],
                   ["dfxp-ls-sdh", "ttml"], ["simplesdh", "ttml"]];
  const PICTURES = "nflx-cmisc";
  const films = new Map();        // film id → [track]
  const realFetch = window.fetch.bind(window);
  const realParse = JSON.parse;

  // ---------- the list, as it goes by ----------
  const isObj = (v) => !!v && typeof v === "object";

  function firstUrl(v, depth = 0) {
    if (typeof v === "string") return v.startsWith("https://") ? v : "";
    if (!isObj(v) || depth > 3) return "";
    for (const x of Object.values(v)) {
      const url = firstUrl(x, depth + 1);
      if (url) return url;
    }
    return "";
  }

  // {url, format}, "pictures", or null if this list doesn't say
  function fileOf(track) {
    let pictures = false;
    for (const box of Object.values(track)) {
      if (!isObj(box) || Array.isArray(box)) continue;
      for (const [name, format] of FORMATS) {
        const url = firstUrl(box[name]);
        if (url) return { url, format };
      }
      if (box[PICTURES]) pictures = true;
    }
    return pictures ? "pictures" : null;
  }

  function readList(result) {
    const lists = Object.entries(result).filter(([name, v]) => Array.isArray(v)
      && v.some((t) => isObj(t) && typeof t.language === "string"
        && (fileOf(t) || /text/i.test(name))));
    if (!lists.length) return;
    const id = String(result.movieId);
    const old = films.get(id) || [];
    const tracks = [];
    for (const t of lists[0][1]) {
      if (!isObj(t) || typeof t.language !== "string" || t.isNoneTrack || t.isForcedNarrative) continue;
      const key = String(t.id ?? t.new_track_id ?? t.trackId ?? "");
      const before = old.find((x) => x.id === key) || {};
      // only some tracks bring their file, and not the same ones each time
      tracks.push({ ...before, id: key, lang: t.language, label: t.languageDescription || t.language,
                    cc: Object.values(t).includes("closedcaptions"), file: fileOf(t) || before.file || null });
    }
    if (films.size > 20) films.delete(films.keys().next().value);
    films.set(id, tracks);
  }

  JSON.parse = function (...args) {
    const value = realParse.apply(this, args);
    try {
      if (isObj(value) && isObj(value.result) && value.result.movieId) readList(value.result);
    } catch (e) {
      // whatever happens here, Netflix gets its JSON
    }
    return value;
  };

  // ---------- the player ----------
  function player() {
    try {
      const vp = window.netflix.appContext.state.playerApp.getAPI().videoPlayer;
      const ids = vp.getAllPlayerSessionIds() || [];
      return ids.length ? vp.getVideoPlayerBySessionId(ids[ids.length - 1]) : null;
    } catch (e) {
      return null;
    }
  }
  // the first of these names the player has: they changed in July 2026
  const call = (p, names, ...args) => {
    const name = p && names.find((n) => typeof p[n] === "function");
    try { return name ? p[name](...args) : undefined; } catch (e) { return undefined; }
  };
  const trackNow = (p) => call(p, ["getTextTrack", "getTimedTextTrack"]);
  const trackList = (p) => call(p, ["getTextTrackList", "getTimedTextTrackList"]) || [];
  const setTrack = (p, t) => call(p, ["setTextTrack", "setTimedTextTrack"], t);

  // what is playing: the address may be the show's, not the episode's
  function filmNow(p) {
    const el = document.querySelector("[data-videoid]");
    const ids = [call(p, ["getMovieId"]), el && el.dataset.videoid,
                 (/^\/watch\/(\d+)/.exec(location.pathname) || [])[1]];
    return String(ids.find((id) => id && films.has(String(id))) || "");
  }

  // ---------- which one ----------
  const base = (code) => String(code || "").toLowerCase().split("-")[0];

  // the one chosen in Netflix, if it is in that language; otherwise the one that
  // goes with the audio: captions copy what is said, the others translate it
  function choose(tracks, lang, p) {
    const mine = tracks.filter((t) => base(t.lang) === base(lang) && t.file !== "pictures");
    const current = trackNow(p);
    const audio = call(p, ["getAudioTrack"]) || {};
    const spoken = String(audio.bcp47 || audio.language || "").toLowerCase();
    const score = (t) => (current && String(current.trackId) === t.id ? 4 : 0)
      + (t.cc ? 2 : 0) + (t.lang.toLowerCase() === spoken ? 1 : 0);
    return mine.sort((a, b) => score(b) - score(a))[0] || null;
  }

  // ---------- its file ----------
  function load(track) {
    if (track.loading || (track.tries || 0) >= 3) return;
    track.loading = true;
    track.tries = (track.tries || 0) + 1;
    realFetch(track.file.url).then((r) => (r.ok ? r.text() : Promise.reject(new Error(r.status))))
      .then((text) => { track.text = text; }, () => {})
      // no hurry to ask again if it failed
      .then(() => { setTimeout(() => { track.loading = false; }, track.text ? 0 : 2000); });
  }

  // Netflix only gives the address of a track once its player has it on: it is
  // put on for a moment, and then the one that was there goes back.
  let swap = null;                // {film, id, back, until}
  const swapped = new Set();
  function borrow(p, film, track) {
    const key = `${film}/${track.id}`;
    if (swap || swapped.has(key)) return;
    const theirs = trackList(p).find((t) => String(t.trackId) === track.id);
    if (!theirs) return;
    swapped.add(key);
    swap = { film, id: track.id, back: trackNow(p), until: Date.now() + 10000 };
    setTrack(p, theirs);
  }
  function giveBack(p, film) {
    if (!swap) return;
    const got = (films.get(swap.film) || []).find((t) => t.id === swap.id);
    if (film === swap.film && !(got && got.file) && Date.now() < swap.until) return;
    // if someone picked another one meanwhile, theirs stays
    const now = trackNow(p);
    if (film === swap.film && swap.back && now && String(now.trackId) === swap.id) setTrack(p, swap.back);
    swap = null;
  }

  // content.js asks twice a second until it has them. `have`: the last answer it got
  document.addEventListener("linguaminer:want-subs", (e) => {
    let lang, have;
    try { ({ lang, have } = realParse(e.detail)); } catch (err) { return; }
    const p = player();
    const film = filmNow(p);
    giveBack(p, film);
    if (!film || !lang) return;                         // Netflix hasn't said yet
    const tracks = films.get(film);
    const track = choose(tracks, lang, p);
    const answer = (state, more) => {
      const key = [film, lang, state, track ? track.id : ""].join("/");
      if (key !== have) document.dispatchEvent(new CustomEvent("linguaminer:subs", {
        detail: JSON.stringify({ key, film, lang, state, ...more }) }));
    };
    if (!track) {
      const pictures = tracks.some((t) => base(t.lang) === base(lang));
      answer(pictures ? "pictures" : "none");
    } else if (track.text) {
      answer("ok", { label: track.label, format: track.file.format, text: track.text });
    } else if (track.file) {
      if ((track.tries || 0) >= 3 && !track.loading) answer("failed"); else load(track);
    } else if (swapped.has(`${film}/${track.id}`) && !swap) {
      answer("failed");
    } else {
      borrow(p, film, track);
    }
  });
})();
