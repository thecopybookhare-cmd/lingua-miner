// LinguaMiner embedded over Netflix (?embed=netflix), Disney+ (?embed=disney) or the
// video of any other page (?embed=web; the rest of it, in embed-web.js).
// What follows says Netflix, which was the first; it holds for all.
//
// The LinguaMiner extension mounts this same page in a transparent iframe on top
// of the Netflix player. Here `V` is not a <video>: it is a RemoteVideo that
// mirrors the Netflix video (the extension sends its state every 100 ms) and
// sends the commands back to it (play, pause, seek).
// So the app's player (subtitle, popup, editor, auto-pause, keys) runs with its
// usual code. See docs/architecture.md.
//
// Loaded between i18n.js and app.js: app.js uses EMBED and RemoteVideo on load;
// the code here uses app.js functions only when run.

// seekMs: how long a seek may take to show (Disney+ loads again)
// subsMs: how long the extension may take to read the subtitles (Disney+'s come in
// many files)
const EMBED_SITES = { netflix: { name: "Netflix", seekMs: 2500, subsMs: 12000 },
                      disney: { name: "Disney+", seekMs: 10000, subsMs: 30000, slow: true },
                      web: { name: "", seekMs: 6000, subsMs: 20000 } };      // name: the page's
const EMBED_LOADING_MS = 10000;   // and if the film stands still meanwhile: it is loading
const EMBED_ID = new URLSearchParams(location.search).get("embed");
const EMBED = Object.hasOwn(EMBED_SITES, EMBED_ID || "");
const EMBED_SITE = EMBED_SITES[EMBED ? EMBED_ID : "netflix"];
let EMBED_ORIGIN = null;          // origin of the extension page (the parent)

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
    this._confirmed = true;       // paused, per Netflix's latest state
    this._want = null;            // {paused, until}: a command still on its way
    this._seekTo = null;          // where the app wants it: what currentTime says meanwhile
    this._going = null;           // the seek the site is doing now: on its way there, or to an earlier one
    this._seekAt = -Infinity;     // when that one was asked for
    this._from = 0;               // where the film was then
    this._again = false;          // it can be asked for once more
    this._was = null;             // what the last state said
    this._away = 0;               // states in a row at a third place
    this._hold = null;            // tiny seek skipped while paused: faked as done
    this._floor = null;           // where the last seek went: just before it is still it
    this.src = "";
  }

  _fire(type) { this.dispatchEvent(new Event(type)); }

  get paused() { return this._want ? this._want.paused : this._confirmed; }
  get duration() { return this._dur; }
  get seeking() { return this._seekTo !== null; }

  get currentTime() {
    if (this._seekTo !== null) return this._seekTo;
    if (this.paused) return this._t;
    // between two states (100 ms) time keeps running; without overshooting
    const ahead = ((performance.now() - this._stamp) / 1000) * this._rate;
    return this._t + Math.min(0.25, Math.max(0, ahead));
  }

  set currentTime(v) {
    v = Math.max(0, Number(v) || 0);
    // Auto-pause repositions by a few tenths at the end of the line. On Netflix
    // every seek loads the video again, so when paused there is no seek for
    // less than a quarter of a second.
    // Parked at the end of a line (rest), the film isn't really there: it has to go.
    if (this.paused && this._hold === null && Math.abs(v - this.currentTime) < 0.25) {
      // but the app has to see it done: otherwise, after auto-pause the video
      // stays a few hundredths past the line and the subtitle is cleared
      this._hold = v;
      this._t = v;
      return;
    }
    this._hold = this._floor = null;
    const from = this.currentTime;
    this._seekTo = v;
    this._t = v;
    // One seek at a time. "Next" twice in a row asked for the second with the first half
    // done: some players lose it, and the old line came back. The last one asked for
    // goes when the film gets there.
    if (this._going === null) this._go(from, performance.now() - this._seekAt < EMBED_SITE.seekMs);
  }

  _go(from, again) {
    this._from = from;
    this._again = again;            // right behind another, it may have been lost
    this._away = 0;
    this._going = this._seekTo;
    this._seekAt = performance.now();
    embedPost({ type: "cmd", op: "seek", t: this._going });
  }

  // Auto-pause: for the app the film is at v, the end of the line, and it isn't moved.
  rest(v) { this._hold = this._t = v; }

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

  // The site couldn't seek: the video stays where it was, unless it was asked for another
  // meanwhile. true: it stays.
  seekFailed() {
    const more = this._going !== null && this._going !== this._seekTo;
    this._going = null;
    if (more) this._go(this._from, false); else this._seekTo = null;
    return !more;
  }

  // what a <video> has and means nothing here
  removeAttribute() {}
  load() {}
  canPlayType() { return ""; }

  // State sent by the extension: {t, paused, dur, rate}. Events come out in a
  // <video>'s order: first play/pause and seeked, then timeupdate (app.js's
  // auto-pause depends on that order).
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
    if (this._going !== null) {
      // Where a seek may take a while: it neither stays where it was nor arrives, so
      // it was swapped for another (their bar). Three in a row, in case it's passing.
      const gone = (now - this._seekAt) / 1000 * Math.max(1, this._rate);
      const still = t > this._from - 1.5 && t < this._from + gone + 1.5;
      this._away = EMBED_SITE.slow && !still ? this._away + 1 : 0;
      const near = Math.abs(t - this._going) < 0.6, loading = !paused && t === this._was;
      const late = now - this._seekAt > (loading ? Math.max(EMBED_LOADING_MS, EMBED_SITE.seekMs) : EMBED_SITE.seekMs);
      const swapped = this._away >= 3, over = near || late;
      if (!swapped && over && this._going !== this._seekTo) this._go(t, true);   // now, the last one asked for
      else if (!swapped && over && !near && this._again) this._go(t, false);     // that one was lost
      else if (swapped || over) {
        if (near) this._floor = this._seekTo;
        this._seekTo = this._going = null;
        seeked = true;
      }
    } else if (Math.abs(t - this.currentTime) > 1.5) {
      seeked = true;               // a seek the app didn't ask for (Netflix bar)
    }
    // the order to stop takes a moment to arrive, and meanwhile the film goes on
    const stopping = !!this._want?.paused && !paused && now <= this._want.until;
    if (this._hold !== null && !stopping && !(paused && Math.abs(t - this._hold) < 1)) this._hold = null;
    // The site may land a little before the target, or not have left yet: with 0.08 s
    // between two lines that was still the previous one, and "next" repeated it. Going
    // past the target isn't the end of it: the film goes on until the seek lands.
    if (this._floor !== null && (t < this._floor - 1 || now - this._seekAt > EMBED_SITE.seekMs)) this._floor = null;
    if (this._seekTo === null) this._t = this._hold ?? Math.max(t, this._floor ?? 0);
    this._was = t;
    this._stamp = now;
    if (this._want && (paused === this._want.paused || now > this._want.until)) this._want = null;
    const changed = paused !== this._confirmed;
    this._confirmed = paused;
    if (changed && !this._want) this._fire(paused ? "pause" : "play");
    if (seeked) this._fire("seeked");
    if (!this.paused || changed || seeked) this._fire("timeupdate");
  }
}

// ---------- the rest only exists embedded ----------
let NF_CAPTURING = false;         // asbplayer is recording a line: no auto-pause
let EMBED_RECTS = [], EMBED_LAST_ZONES = "", EMBED_LAST_KEYS = "", EMBED_RELEASED = 0;
let EMBED_PX = -1, EMBED_PY = -1;      // last pointer position inside the overlay
let EMBED_EP = "", EMBED_TITLE = "", EMBED_RETRY = null;
let EMBED_OLD = null, EMBED_OLD_UNTIL = 0;   // previous episode's session
let EMBED_CAN = new Set();             // what the extension does on its own: "subs", "record", "hear"
let EMBED_SUBS = null, EMBED_SUBS_UNTIL = 0;  // the subtitles it read, and until when to wait for them
let EMBED_LAST_LANG = "";
let EMBED_ALIAS = null;                       // {ep, lang, said}: what the page calls its lines, if it is wrong
let NF_RECORDING = null;               // {id, done}: the line it is recording
let NF_FAIL = null;                    // why the last recording didn't come out

function embedNote(key, ...args) {
  const el = document.getElementById("embed-note");
  if (!el) return;
  el.textContent = key ? t(key, ...args) : "";
  el.hidden = !key;
}

// Before a card: the extension records the line (plays it once), or asbplayer if
// the extension can't, and the audio and image come back. null if neither could;
// the card is made anyway.
// The tab is recorded as it looks: meanwhile the whole overlay is hidden (class
// nf-rec). In the real test, the line with the marked words and the
// "Recording…" notice ended up in the card's image.
const nfAsb = (i) => api("/api/asbplayer/capture", {
  method: "POST",
  body: JSON.stringify({ session_id: SESSION.id, segment_index: i }),
});

// the extension's own recording: {audio, image, from, until} or {error}.
// wait: if Chrome doesn't allow it yet, ask for the click on the icon
function nfOwn(seg, wait) {
  const id = String(performance.now());
  return new Promise((done) => {
    // two clicks and Chrome's question (25 s each), the seek (10 s) and the line:
    // past that, it isn't coming
    const late = setTimeout(() => done({ error: "slow" }), 95000 + (seg.end - seg.start) * 1000);
    NF_RECORDING = { id, done: (r) => { clearTimeout(late); done(r); } };
    embedPost({ type: "cmd", op: "record", id, wait, start: filmAt(seg.start), end: filmAt(seg.end),
      width: SETTINGS?.picture_width });
  }).finally(() => { NF_RECORDING = null; });
}

// Whoever uses asbplayer and hasn't allowed the extension to record goes on as
// before, without being asked anything, as long as asbplayer does it.
async function nfRecord(i) {
  if (!EMBED_CAN.has("record")) return nfAsb(i);
  const seg = SEGS[i], sid = SESSION.id;
  const alone = EMBED_ID === "web";            // asbplayer isn't on other pages
  let got = await nfOwn(seg, alone);
  if (["not-allowed", "taken"].includes(got.error) && !alone) {
    const r = await nfAsb(i);
    if (r && !r.error) return r;
    if (got.error !== "taken") got = await nfOwn(seg, true);
  }
  if (got.error) {
    const key = { "not-allowed": "err.rec_allow", taken: "err.rec_taken", slow: "err.rec_slow" }[got.error] || "err.rec_failed";
    return { error: t(key), error_key: key };
  }
  const form = new FormData();
  for (const [k, v] of Object.entries({ session_id: sid, segment_index: i, seg_start: seg.start,
    start: got.from, end: got.until })) form.append(k, v);
  if (got.audio) form.append("audio", embedFile(got.audio, "audio/webm"), "line.webm");
  if (got.image) form.append("image", embedFile(got.image, "image/webp"), "line.webp");
  return api("/api/streaming/clip", { method: "POST", body: form });
}

function embedFile(base64, type) {
  const raw = atob(base64);
  return new Blob([Uint8Array.from(raw, (c) => c.charCodeAt(0))], { type });
}

async function nfCapture(i) {
  if (!SESSION) return null;
  NF_CAPTURING = true;
  NF_FAIL = null;
  document.documentElement.classList.add("nf-rec");
  embedReport();                  // releases the pointer: what's seen is Netflix
  try {
    const r = await nfRecord(i);
    if (!r || r.error) { NF_FAIL = r; toast(errMsg(r, t("err.asb_offline")), "err"); return null; }
    const seg = SEGS[r.segment_index];
    if (seg) { seg.audio_file = r.audio_file; seg.image_file = r.image_file; }
    // asbplayer recorded the whole window: the card will run at low fps. After the
    // card's notices, which would otherwise cover it at once.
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

// A card was saved without its voice: why, and a button that records the line again
// for that same card. It stays a good while: nobody was looking for a notice.
// card: {card_id, paraula, sid, start}
function nfNoVoice(card, fail = NF_FAIL) {
  const why = fail?.error_key === "err.asb_offline" ? t("ts.nf_offline") : errMsg(fail, t("err.rec_failed"));
  toast(why, "err", { label: t("ts.rec_again"), fn: () => nfAgain(card) }, 20000);
}

async function nfAgain(card) {
  const i = SESSION?.id === card.sid ? SEGS.findIndex((s) => s.start === card.start) : -1;
  if (i < 0) { toast(t("ts.nf_gone"), "err"); return; }
  // recorded already, but Anki was closed: it only has to reach the card
  if (!SEGS[i].audio_file && !(await nfCapture(i))) { nfNoVoice(card); return; }
  const r = await api(`/api/cards/${card.card_id}/record-again`, { method: "POST" }).catch(() => null);
  if (!r || r.error) { nfNoVoice(card, r); return; }
  toast(t("ts.card_voiced", card.paraula), "ok");
  refreshAnki();
}

// A page can have its lines down as a language that isn't the one they are in. Once the
// video has changed to theirs (other-language.js), they go on being asked for by the name
// the page gives them: by the other one it has none, or has others.
function embedAlias() {
  const a = EMBED_ALIAS;
  return a && a.ep === EMBED_EP && a.lang === SETTINGS?.language ? a : null;
}
const embedSaid = () => embedAlias()?.said || SETTINGS?.language || "";
const embedIsIn = (said) => (embedAlias()?.said === said ? embedAlias().lang : said);

function embedRenamed(sid, lang) {
  if (SESSION?.id === sid && SESSION.srt_source === EMBED_ID) EMBED_ALIAS = { ep: EMBED_EP, lang, said: embedSaid() };
}

// The subtitles the extension read, turned into this episode's session.
// undefined: it didn't bring them, and asbplayer is asked.
async function embedOwnSubs() {
  const d = EMBED_SUBS;
  const r = await api("/api/streaming/open", {
    method: "POST",
    body: JSON.stringify({ site: EMBED_ID, episode: EMBED_EP, title: EMBED_TITLE,
      lang: embedIsIn(d.lang), format: d.format, text: d.text }),
  });
  if (r.error_key === "err.subs_lang") {      // the language changed in another window
    SETTINGS = await api("/api/settings");
    EMBED_SUBS = null;
  }
  return r.error ? undefined : r;
}

// The title can arrive after the subtitles (see content.js).
function embedTitle(d) {
  if (String(d.id || "") !== EMBED_EP) return;
  EMBED_TITLE = String(d.title || "");
  // with asbplayer, the name is the one of its subtitles
  if (!SESSION || (SESSION.srt_source !== EMBED_ID && EMBED_ID !== "web") || SESSION.title === EMBED_TITLE) return;
  SESSION.title = EMBED_TITLE;
  embedPost({ type: "session", title: EMBED_TITLE });
  api("/api/streaming/title", {
    method: "POST",
    body: JSON.stringify({ site: EMBED_ID, episode: EMBED_EP, title: EMBED_TITLE }),
  }).catch(() => {});
}

function embedSubs(d) {
  if (String(d.id || "") !== EMBED_EP) return;         // the previous episode's
  if (embedAlias() && d.lang !== embedSaid()) return;  // asked for before knowing what it calls them
  EMBED_SUBS = d;
  embedOpen();
}

// what to say when there are no lines and asbplayer isn't there either
function embedWhy() {
  if (!EMBED_CAN.has("subs")) return ["embed.asb_offline", ASB_PICK, EMBED_SITE.name];
  const code = SETTINGS?.language;
  const name = (SETTINGS?.languages || []).find((l) => l.code === code)?.name || code || "";
  const key = { none: "embed.subs_none", pictures: "embed.subs_pictures" }[EMBED_SUBS?.state];
  return [key || "embed.subs_failed", name, EMBED_SITE.name];
}

async function embedOpen() {
  if (EMBED_ID === "web") { await webOpen(); return; }
  clearTimeout(EMBED_RETRY);
  const again = (ms) => { EMBED_RETRY = setTimeout(embedOpen, ms); };
  const ep = EMBED_EP;
  let r = null;
  if (EMBED_CAN.has("subs")) {
    if (!EMBED_SUBS && Date.now() < EMBED_SUBS_UNTIL) {
      embedNote("embed.reading_subs", EMBED_SITE.name);
      again(1000);
      return;
    }
    if (EMBED_SUBS?.state === "ok") {
      try {
        r = await embedOwnSubs();
      } catch (e) {
        embedNote("embed.lm_offline");
        again(3000);
        return;
      }
      if (EMBED_EP !== ep) return;            // another episode started meanwhile
      if (r) {
        await embedShow(r.session_id);
        // opened another day, it kept the title it had then
        if (EMBED_TITLE && EMBED_TITLE !== EMBED_SITE.name) embedTitle({ id: ep, title: EMBED_TITLE });
        return;
      }
    }
  }
  try {
    r = await api("/api/asbplayer/open", {
      method: "POST",
      body: JSON.stringify({ site: EMBED_ID, title: EMBED_TITLE }),
    });
  } catch (e) {
    embedNote("embed.lm_offline");          // the server is restarting or was closed
    again(3000);
    return;
  }
  if (!r || r.error) {
    const offline = !r || r.error_key === "err.asb_offline";
    embedNote(...(offline ? embedWhy() : ["embed.waiting_subs", ASB_PICK, EMBED_SITE.name]));
    again(offline ? 3000 : 2000);
    return;
  }
  // new episode: asbplayer takes a moment to load its track
  if (r.session_id === EMBED_OLD && Date.now() < EMBED_OLD_UNTIL) {
    embedNote("embed.waiting_subs", ASB_PICK, EMBED_SITE.name);
    again(2000);
    return;
  }
  EMBED_OLD = null;
  await embedShow(r.session_id);
}

// The film whose session is open: until the next one's opens, SESSION is still that of the
// episode before.
let EMBED_FILM = null;                 // {ep, sid, at} and, left half-way, what leftNext() says
const EMBED_SETTLE_MS = 5000;          // and the player may still say the time of that one

// Is the time V says that of the film in SESSION? An ad in the film's own player is much
// shorter (the session may only know when the last line ends).
function embedPlays() {
  const f = EMBED_FILM;
  if (BEST_JOB?.tape) return false;     // it is where the lines being recorded are (best.js)
  return !!f && f.ep === EMBED_EP && f.sid === SESSION?.id && V.duration > (SESSION.duration_secs || 0) * 0.9;
}
const embedKnows = () => embedPlays() && Date.now() - EMBED_FILM.at >= EMBED_SETTLE_MS;

// ---------- left half-way, and the site starts it from 0 ----------
// It is asked once, small, whether to go on from there. And until it is known what they
// do, that place isn't saved over: closing the page at once keeps it.
const LEFT_WAIT_MS = 3000;     // near the start this long: the site isn't going back by itself
const LEFT_SHOWN = 20;         // seconds of film the offer stays. Paused, it isn't in the way
const LEFT_SEEN = 120;         // having watched this much, they are seeing it again

// f.left: the place, in seconds; 0, nothing to keep, the place saved follows the film.
// f.offer: "" not asked yet, "on", "off" asked already. f.seen: seconds of film watched.
// t: where the film is; now: the clock; sure: that time is this film's; busy: something
// else is being asked.
function leftNext(f, t, now, { rate = 1, sure = true, busy = false } = {}) {
  const step = t - (f.was ?? t);
  const jump = step < -1.5 || step > 1.5 + (now - f.clock) / 1000 * rate;    // a hidden tab says it less often
  const near = t < Math.min(60, f.left / 2);
  f.was = t;
  f.clock = now;
  if (!near || f.still === undefined) f.still = now;
  if (!sure) return;
  if (!jump && step > 0) f.seen += step;
  if (f.offer === "on") {
    if (busy) f.shown = f.seen;
    if (jump || f.seen - f.shown >= LEFT_SHOWN) f.offer = "off";
  } else if (!f.offer && now - f.still >= LEFT_WAIT_MS) {
    f.offer = "on";
    f.shown = f.seen;
  }
  if (t >= f.left || f.seen >= LEFT_SEEN) f.left = 0;
}

function embedLeft() {
  const f = EMBED_FILM, box = $("embed-left"), film = embedPlays();
  const busy = ["embed-ask", "sync-box", "embed-note"].some((id) => !$(id).hidden);
  if (f?.left && film && !V.seeking) {
    if (halfWay({ ...SESSION, duration_secs: V.duration }))
      leftNext(f, V.currentTime, Date.now(), { rate: V.playbackRate, sure: embedKnows(), busy });
    else f.left = 0;
  }
  const on = film && f.left > 0 && f.offer === "on" && !busy;
  if (box.hidden === !on) return;
  box.hidden = !on;
  if (on) $("el-text").textContent = V.duration < 600 ? t("embed.left_at", fmtTime(f.left))
    : t("embed.left_min", Math.max(1, Math.floor(f.left / 60)));
}

// If the site can't go there the place is still kept: it is let go on arriving.
function leftGo() {
  const at = EMBED_FILM.left;
  EMBED_FILM.offer = "off";
  embedLeft();
  V.currentTime = at;
  setCur(SegMap.at(SEGS, lineAt(at), -1));
}

async function embedShow(sid) {
  const ep = EMBED_EP;
  embedNote("");
  if (SESSION?.id !== sid || !SEGS.length) await openSession(sid);
  if (EMBED_FILM?.ep !== ep || EMBED_FILM.sid !== sid)
    EMBED_FILM = { ep, sid, at: Date.now(), left: SESSION?.film_pos || 0, offer: "", seen: 0 };
  // the line where Netflix is now: with the video paused no other timeupdate
  // would arrive until playing or seeking
  V.dispatchEvent(new Event("timeupdate"));
  embedPost({ type: "session", title: SESSION?.title || "" });
}

function embedEpisode(d) {
  const id = String(d.id || "");
  if (id && id === EMBED_EP) return;
  const first = !EMBED_EP;
  EMBED_EP = id;
  EMBED_TITLE = String(d.title || "");
  EMBED_SUBS = null;
  EMBED_SUBS_UNTIL = Date.now() + EMBED_SITE.subsMs;
  if (EMBED_ID === "web") webEpisode(d);
  if (!first && SESSION) {
    EMBED_OLD = SESSION.id;
    // On Disney+ the track is chosen by hand, at leisure, and its file carries the
    // episode's name: the same session is always the previous one's.
    EMBED_OLD_UNTIL = EMBED_SITE.slow ? Infinity : Date.now() + 60000;
    // its lines are no longer valid: meanwhile, the site's subtitles
    stopDict();
    closeCard();
    closePopup();
    $("other-lang").hidden = true;
    SEG_GEN++;                    // a translation on its way is from the old list
    SEGS = [];
    CUR = -1;
    renderOverlay();
    embedPost({ type: "waiting" });
  }
  embedOpen();
}

const EMBED_ZONES = ["overlay-ca", "overlay-es", "word-pop", "card-panel", "side-panel",
  "help-view", "conj-view", "toast", "embed-note", "embed-ask", "embed-left", "nf-bar", "sync-box", "best-note", "best-tape",
  "dict-box", "other-lang"];

// ---------- the comprehension bar: comes down when the mouse goes to the top ----------
// content.js reports ("top") when the pointer enters or leaves the strip at the
// top of Netflix. Visible, the bar is the app's area: the pointer over it no
// longer belongs to Netflix, and initEmbed's pointermove follows it.
const NFB_BAND = 90;              // px: the top strip (same as content.js)
const NFB_HIDE_MS = 1000;
let NFB_TIMER = null;
let NFB_WANT = false;             // mouse is at the top: if no data yet, drop when it arrives

function nfBarInside(x, y) {
  const bar = document.getElementById("nf-bar");
  if (!bar || !bar.classList.contains("show") || x < 0) return false;
  const r = bar.getBoundingClientRect();
  return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
}

// the notices come out under it, not over its buttons; how tall it is depends on the window
function nfBarShow(bar) {
  bar.classList.add("show");
  document.body.style.setProperty("--nf-end", `${bar.offsetTop + bar.offsetHeight}px`);
}

function nfBarHover(on) {
  const bar = document.getElementById("nf-bar");
  if (!bar) return;
  clearTimeout(NFB_TIMER);
  NFB_WANT = on;
  if (on) { if (!bar.hidden) nfBarShow(bar); return; }
  NFB_TIMER = setTimeout(() => {
    // still on it (pressing a button also says "it left"): look again later, because it can
    // go in one quick move, or out of the window, and nobody would say so
    if (nfBarInside(EMBED_PX, EMBED_PY)) nfBarHover(false);
    else bar.classList.remove("show");
  }, NFB_HIDE_MS);
}

// content.js doesn't see the pointer over the overlay (an app area). It happens
// when the bar comes down: its area passes for an instant under the still
// pointer and the overlay keeps it; the next movement only arrives here. Here the
// bar is only kept (over it, or still at the top) or hidden: bringing it down is
// content.js's business, with the pointer over Netflix. Otherwise it also came
// down when passing over the top of the list (G), the editor or the help, and
// took clicks from them.
function nfBarFollow(x, y) {
  const want = nfBarInside(x, y) || (NFB_WANT && y < NFB_BAND);
  if (want !== NFB_WANT) nfBarHover(want);
}

function embedRect(el) {
  if (!el || el.hidden) return null;
  // hidden at the top doesn't count: otherwise it'd steal clicks from Netflix's bar
  if (el.id === "nf-bar" && !el.classList.contains("show")) return null;
  const cs = getComputedStyle(el);
  if (cs.display === "none" || cs.visibility === "hidden") return null;
  const r = el.getBoundingClientRect();
  if (!r.width || !r.height) return null;
  return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) };
}

function embedZones() {
  // recording (nf-rec): nothing of the app is visible, so nothing traps the mouse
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
  if (syncKey()) list.add(syncKey());
  if (!document.getElementById("card-panel").hidden) list.add("Enter");
  const writing = dictKeys(list);
  return { list: [...list], fsKey: writing ? "none" : km.fullscreen || "f" };
}

function embedReport() {
  if (!EMBED_ORIGIN) return;
  if (EMBED_ID === "web") webShowing();
  const z = embedZones();
  EMBED_RECTS = z.rects;
  const zs = JSON.stringify(z);
  if (zs !== EMBED_LAST_ZONES) {
    EMBED_LAST_ZONES = zs;
    embedPost({ type: "zones", ...z });
    // what was under the still pointer closed: the next click is Netflix's
    if (EMBED_PX >= 0 && !embedInside(EMBED_PX, EMBED_PY)) embedRelease();
  }
  const k = embedKeys();
  const ks = JSON.stringify(k);
  if (ks !== EMBED_LAST_KEYS) { EMBED_LAST_KEYS = ks; embedPost({ type: "keys", ...k }); }
  // the extension looks for the subtitles in the language being studied
  const lang = embedSaid();
  if (EMBED_CAN.has("subs") && lang && lang !== EMBED_LAST_LANG) {
    EMBED_LAST_LANG = lang;
    embedPost({ type: "want", lang });
  }
}

function embedInside(x, y) {
  return EMBED_RECTS.some((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h);
}

// the pointer left what belongs to the app: let clicks go back to Netflix
function embedRelease() {
  const now = performance.now();
  if (now - EMBED_RELEASED < 100) return;
  EMBED_RELEASED = now;
  // without the overlay the pointer no longer passes here: its last position expires
  EMBED_PX = EMBED_PY = -1;
  embedPost({ type: "release" });
}

// The extension this version of the app needs. After updating LinguaMiner,
// Chrome keeps the old content.js until the extension is reloaded: without this,
// the new part (the comprehension bar) wouldn't appear and nobody would know why.
// It only goes up to a version the Chrome Web Store has already published
// (app/config.py; tests/test_store.py checks it), or, until there is a first one, to
// that of the folder that comes with the app. Messages the app doesn't know
// are ignored, so a newer extension does no harm.
const EXT_MIN = "2.0.0";
let EMBED_EXT_WARNED = false;

function verLess(a, b) {
  const pa = a.split(".").map((n) => parseInt(n, 10) || 0);
  const pb = b.split(".").map((n) => parseInt(n, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) < (pb[i] || 0);
  }
  return false;
}

// install: how it was installed. Empty in extensions from before the store,
// which were all from the folder.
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
    EMBED_ORIGIN = e.origin;                 // from here on, only to that origin
    EMBED_LAST_ZONES = EMBED_LAST_KEYS = EMBED_LAST_LANG = "";
    EMBED_CAN = new Set(Array.isArray(d.can) ? d.can : []);
    embedReport();
    embedCheckExt(String(d.ext || ""), String(d.install || ""));
    return;
  }
  if (!EMBED_ORIGIN || e.origin !== EMBED_ORIGIN) return;
  switch (d.type) {
    case "state":
      V.onState(d);
      embedLeft();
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
    case "title":
      embedTitle(d);
      break;
    case "subs":
      embedSubs(d);
      break;
    case "line":                    // over a small video, how high the line goes
      document.documentElement.style.setProperty("--embed-sub-bottom", d.bottom > 0 ? `${Number(d.bottom)}px` : "13%");
      break;
    case "more":                    // the page asked for something else meanwhile
      if (String(d.id || "") === EMBED_EP) webMore(d);
      break;
    case "media":
      webMedia(d);
      break;
    case "file":                    // dropped on the video
      if (d.bytes instanceof ArrayBuffer) webFile(String(d.name || ""), d.bytes);
      break;
    case "recorded":
      if (NF_RECORDING && d.id === NF_RECORDING.id) NF_RECORDING.done(d);
      break;
    case "hearing":
      if (SYNC_EAR && d.id === SYNC_EAR.id) SYNC_EAR.left(Number(d.left) || 0);
      break;
    case "heard":
      if (SYNC_EAR && d.id === SYNC_EAR.id) SYNC_EAR.done(d);
      break;
    case "click-at": {
      // a click that landed on Netflix but was on the line (see content.js)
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
      if (V.seekFailed()) toast(t("embed.no_seek", EMBED_SITE.name), "err");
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
  $("el-go").onclick = leftGo;
  $("el-close").onclick = () => { EMBED_FILM.left = 0; embedLeft(); };
  setInterval(embedReport, 200);
  // "I'm alive": the extension page replies with hello. It carries no data, so it
  // can go to any origin.
  window.parent.postMessage({ type: "alive" }, "*");
}

if (EMBED) {
  document.documentElement.classList.add("embed");
  document.addEventListener("DOMContentLoaded", initEmbed);
}
