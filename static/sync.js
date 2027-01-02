// The subtitles, on their time. Over a page and in the app's own player.
//
// The ones found around are often a few seconds early or late, and some drift. Two ways
// of putting that right, in the box that Y opens: Whisper hears a bit of the film and
// compares it with the lines (app/autosync.py), or the person presses a line at the
// moment they hear it. What comes out is kept with the film. On a page that doesn't say
// where its sound is, what Whisper hears is what plays in the tab: the extension's.
//
// They drift when they were made for the film at another speed: 25 frames per second, as
// on European television, and the one that plays has 23.976. The lines and the film show
// it by themselves (syncFrames), so one bit heard is nearly always enough for the whole
// film. When it isn't, more are heard further on, without a click (syncMore).
//
// Loaded before app.js; it uses its functions only when run.

let OFFSET = 0, RATE = 1;        // a line at `s` is said in the film at s * RATE + OFFSET
const filmAt = (s) => s * RATE + OFFSET;
const lineAt = (v) => (v - OFFSET) / RATE;

const SYNC_NEAR = 60;            // lines in the list, on each side of the one of now
const SYNC_LATE = 0.2;           // s: what it takes to press a line since it's heard
let SYNC_SAVE = null;            // {sid, timer}: a change that isn't saved yet
let SYNC_UNDO = null;            // [offset, rate] before the last big change
let SYNC_JOB = false;            // Whisper is listening
let SYNC_AT = -1;                // the line of now, as the list has it
let SYNC_PRESSED = null;         // [line, film]: the last line that was pressed, and when it was heard

// how much longer the film lasts than the one the lines were made for, as in app/autosync.py
const SYNC_RATES = [25 * 1.001 / 24, 24 / 25 / 1.001, 25 / 24, 24 / 25, 1.001, 1 / 1.001];

const syncSame = (a, b) => Math.abs(a - b) < 1e-6;
const syncNum = (n) => new Intl.NumberFormat(UILANG, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(n);

// ---------- the two numbers ----------
function setSync(offset, rate) {
  OFFSET = Math.round(offset * 10) / 10 || 0;
  RATE = rate;
  const d = syncShift();
  $("offset-val").textContent = (d > 0 ? "+" : "") + d.toFixed(1) + "s";
  $("offset-ctl").classList.toggle("on", d !== 0);
  if (!$("sync-box").hidden) renderSync();
}
const setOffset = (v) => setSync(v, RATE);
const bumpOffset = (d) => moveSync(OFFSET + d, RATE);

// how much later the line of now is said; if they drift, it isn't the same all along
function syncShift() {
  const s = lineAt(V.currentTime || 0);
  return Math.round((filmAt(s) - s) * 10) / 10 || 0;
}

// Changed, by the person or for them: seen at once, also in pause, and kept.
function moveSync(offset, rate) {
  setSync(offset, rate);
  if (!popupsOpen()) setCur(SegMap.at(SEGS, lineAt(V.currentTime), -1));
  saveSync();
}

function saveSync() {
  if (!SESSION) return;
  const sid = SESSION.id;
  if (SYNC_SAVE?.sid === sid) clearTimeout(SYNC_SAVE.timer);
  const me = SYNC_SAVE = { sid, timer: setTimeout(async () => {
    const r = await api(`/api/sessions/${sid}/sync`,
      { method: "POST", body: JSON.stringify(me.now) }).catch(() => null);
    if (SYNC_SAVE === me) SYNC_SAVE = null;
    // recorded while the line was elsewhere: it isn't its voice
    if (r?.again && SESSION?.id === sid)
      for (const s of SEGS) if (r.again.includes(s.start)) delete s.audio_file, delete s.image_file;
  }, 400), now: { offset: OFFSET, rate: RATE } };
}

// ---------- what the frames say ----------
const SYNC_FPS = [24000 / 1001, 24, 25];
let SYNC_MADE = { segs: null, fps: 0 };

// The frames per second of the film these lines were timed on: all their times fall on
// its frames, wherever they begin. 0: they were timed in another way.
function syncMadeFor() {
  if (SYNC_MADE.segs === SEGS && SYNC_MADE.n === SEGS.length) return SYNC_MADE.fps;
  const fits = (fps) => {
    let x = 0, y = 0;
    for (const s of SEGS) { x += Math.cos(2 * Math.PI * s.start * fps); y += Math.sin(2 * Math.PI * s.start * fps); }
    return Math.hypot(x, y) / SEGS.length > 0.8;
  };
  SYNC_MADE = { segs: SEGS, n: SEGS.length, fps: (SEGS.length >= 40 && SYNC_FPS.find(fits)) || 0 };
  return SYNC_MADE.fps;
}

// How much longer the film lasts than the one the lines were made for, or null if it
// can't be told. Likely, not certain: somebody may have timed them by ear in a program
// that counts in frames. That is why what is heard goes first.
function syncFrames() {
  if (!EMBED || EMBED_ID !== "web" || syncOurs()) return null;
  const fps = WEB.fps === 50 ? 25 : WEB.fps, film = SYNC_FPS.find((f) => Math.abs(f - fps) < 0.001);
  const lines = film ? syncMadeFor() : 0;
  return lines ? lines / film : null;
}

// It is said when the film begins, and once for each one: later on they would be minutes apart.
let SYNC_TOLD = "";              // the film that has been looked at
function syncTell() {
  if (!EMBED || EMBED_ID !== "web" || !WEB.fps || !SESSION || SYNC_TOLD === SESSION.id || WEB_CHOOSING || SEGS.length < 40) return;
  SYNC_TOLD = SESSION.id;
  if (Math.abs((syncFrames() ?? 1) - 1) < 0.02 || OFFSET !== 0 || RATE !== 1 || SYNC_JOB) return;
  let told = [];
  try { told = JSON.parse(localStorage.getItem("lm.sync-told")) || []; } catch (e) { /* the first one */ }
  if (told.includes(SESSION.id)) return;
  try { localStorage.setItem("lm.sync-told", JSON.stringify([...told.slice(-99), SESSION.id])); } catch (e) { /* said again another day */ }
  toast(t("sync.warn"), "ok", { label: t("sync.auto"), fn: () => { openSync(); if (!syncDeaf()) syncAuto(); } }, 15000);
}

// ---------- the box ----------
// the letter that opens it, unless the person has given it to something else
const syncKey = () => (KEY2ACTION.y ? "" : "y");

function toggleSync() { if ($("sync-box").hidden) openSync(); else closeSync(); }

function openSync() {
  if (!SEGS.length) return;
  stopDict();                                   // its lines would give the dictation away
  if (EMBED && WEB_CHOOSING) webClose();        // they go in the same place
  $("sync-says").textContent = syncDeaf();
  $("sync-box").hidden = false;
  renderSync();
}

function closeSync() { $("sync-box").hidden = true; }

// another film: what was done with the one before can't be undone here
function resetSync() { closeSync(); SYNC_UNDO = SYNC_PRESSED = SYNC_NEXT = null; }

const syncOurs = () => SESSION?.srt_source === "whisper";

// Why Whisper has nothing to do here, or "".
function syncDeaf() {
  // what LinguaMiner wrote goes by the sound the site gave: only the tab can say otherwise
  if (syncOurs()) return EMBED_ID === "web" && !WEB.locked && EMBED_CAN.has("hear") ? "" : t("sync.heard");
  if (!EMBED) return "";
  if (EMBED_ID !== "web" || WEB.locked) return `${t("sync.protected", EMBED_SITE.name)} ${t("sync.else")}`;
  return webFree() || EMBED_CAN.has("hear") ? "" : `${t("err.web_audio", webHost())} ${t("sync.else")}`;
}

function renderSync() {
  const d = syncShift();
  $("sync-auto").hidden = !!syncDeaf();
  $("sync-auto").disabled = SYNC_JOB;
  $("sync-now").textContent = d ? t(d > 0 ? "sync.later" : "sync.sooner", syncNum(Math.abs(d))) : t("sync.none");
  for (const b of document.querySelectorAll("#sync-fine [data-d]")) b.textContent = (b.dataset.d > 0 ? "+" : "−") + syncNum(Math.abs(b.dataset.d));
  $("sync-undo").hidden = !SYNC_UNDO;
  $("sync-reset").hidden = OFFSET === 0 && RATE === 1;
  $("sync-other").hidden = EMBED && EMBED_ID !== "web";    // Netflix, Disney+: only theirs can be had
  renderSyncLines();
}

// Those around the one of now, which stays in the middle. Under the pointer they don't
// move: that is somebody about to press one.
function renderSyncLines() {
  const box = $("sync-lines"), te = lineAt(V.currentTime || 0);
  const i = SEGS.findIndex((s) => s.end > te), at = i < 0 ? SEGS.length - 1 : i;
  SYNC_AT = at;
  const from = Math.max(0, at - SYNC_NEAR);
  box.innerHTML = SEGS.slice(from, at + SYNC_NEAR + 1).map((s, k) =>
    `<button type="button"${from + k === at ? ' class="now"' : ""} data-i="${from + k}">${esc(s.text)}</button>`).join("");
  const now = box.children[at - from];
  if (now) box.scrollTop = now.offsetTop - box.offsetTop - (box.clientHeight - now.offsetHeight) / 2;
}

function syncTick() {
  const box = $("sync-lines");
  if ($("sync-box").hidden || box.matches(":hover")) return;
  const te = lineAt(V.currentTime);
  if (SEGS[SYNC_AT]?.end > te && !(SEGS[SYNC_AT - 1]?.end > te)) return;
  renderSyncLines();
}

function syncChange(offset, rate, says) {
  SYNC_UNDO = [OFFSET, RATE];
  $("sync-says").textContent = says;
  moveSync(offset, rate);
}

// "that line is being said now". With another one pressed a minute or more away, it is also
// known how fast they go; if no speed explains both, only this one counts.
function syncHere(i) {
  if (!SEGS[i]) return;
  const line = SEGS[i].start, film = V.currentTime - SYNC_LATE, was = SYNC_PRESSED;
  let rate = RATE;
  SYNC_NEXT = null;
  if (!was && RATE === 1) rate = syncFrames() ?? 1;      // the next one will say if it isn't so
  if (was && Math.abs(line - was[0]) >= 60) {
    const off = (r) => Math.abs(film - was[1] - (line - was[0]) * r);
    // the first two are the usual ones, and close by they can't be told from the next
    const best = off(1) <= 1 ? 1 : SYNC_RATES.reduce((a, b) => (off(b) < off(a) - 0.3 ? b : a));
    if (off(best) <= 1) rate = best;
  }
  const other = rate !== RATE && rate !== 1;
  syncChange(film - line * rate, rate, t(other ? "sync.rate" : "sync.moved"));
  SYNC_PRESSED = [line, film];
}

function syncUndo() {
  const was = SYNC_UNDO;
  if (!was) return;
  SYNC_UNDO = SYNC_PRESSED = SYNC_NEXT = null;
  $("sync-says").textContent = "";
  moveSync(...was);
}

// They aren't the ones that suit: a transcription, or a file.
function syncOther() {
  closeSync();
  if (EMBED) webChoose(); else $("retranscribe-btn").onclick();
}

// ---------- Whisper hears a bit of it ----------
const SYNC_SECS = 40;            // of what is playing in the tab
let SYNC_EAR = null;             // {id, left, done}: the extension is hearing the tab
let SYNC_DEAF = "";              // the film whose page doesn't say where its sound is

const syncKeyOf = (r) => r?.key || r?.error_key || "";

async function syncJob(r, say) {
  const jid = r?.job_id;
  while (jid) {
    r = await api("/api/jobs/" + jid).catch(() => null);
    if (!r || r.status !== "running") break;
    say(jobMsg(r, t("job.sync")));
    await new Promise((ok) => setTimeout(ok, 500));
  }
  return r;
}

// What is playing in the tab, as it goes: it works on any page that isn't protected, and
// asks nothing of the site. It is one bit only: with another one further on, the app
// also knows whether they drift.
async function syncEar(sid, say, quiet) {
  if (!EMBED_CAN.has("hear")) return { error_key: "embed.ext_old" };
  const id = String(performance.now());
  const got = await new Promise((done) => {
    // two clicks and Chrome's question (25 s each), and the bit itself
    const late = setTimeout(() => done({ error: "slow" }), 125000);
    SYNC_EAR = { id, left: (n) => say(t("sync.hearing", n)), done: (r) => { clearTimeout(late); done(r); } };
    SYNC_EAR.left(SYNC_SECS);
    embedPost({ type: "cmd", op: "hear", id, secs: SYNC_SECS, quiet });
  });
  SYNC_EAR = null;
  if (got.error)
    return { error_key: { "not-allowed": "err.hear_allow", taken: "err.hear_taken", muted: "err.hear_muted", moved: "err.hear_moved" }[got.error] || "err.hear_failed" };
  if (SESSION?.id !== sid) return null;
  const form = new FormData();
  const frames = syncFrames();
  for (const [k, v] of Object.entries({ at: got.at, start: got.from, end: got.until, ...(frames && { frames }) })) form.append(k, v);
  form.append("audio", embedFile(got.audio, "audio/webm"), "tab.webm");
  return api(`/api/sessions/${sid}/autosync/heard`, { method: "POST", body: form }).catch(() => null);
}

// What a bit can't settle, by itself and further on: the seconds of film from one to the
// next. In five minutes 25 frames and 24 can't be mistaken; 24 and 23.976 take half an hour.
const SYNC_WAITS = [180, 900, 1800, 1800];
let SYNC_NEXT = null;            // {at, wait, n, left}: when the next one is
const syncAlone = () => !(SYNC_DEAF === SESSION?.id || (EMBED && !webFree())) || EMBED_CAN.has("again");

function syncMore() {
  const next = SYNC_NEXT;
  if (!next?.left || SYNC_JOB || V.paused || Math.abs(V.currentTime - next.at) < next.wait) return;
  // it needs a film that goes on by itself, and nobody recording it
  if (NF_CAPTURING || AUTOPAUSE || CONDENSED || DICT || !syncAlone()) return;
  syncAuto(true);
}

// quiet: one of those. It changes nothing that was right, and if it can't, it says nothing.
async function syncAuto(quiet = false) {
  if (SYNC_JOB || !SESSION) return;
  const { id: sid, srt_source: from } = SESSION;
  // whatever happens, it isn't tried again until a minute later, nor for ever
  const { n = 0, left = 0 } = SYNC_NEXT || {};
  const next = quiet ? SYNC_NEXT = { at: V.currentTime, wait: 60, n, left: left - 1 } : null;
  const say = (text) => { if (SESSION?.id === sid) $("sync-says").textContent = text; };
  SYNC_JOB = true;
  $("sync-auto").disabled = true;
  say(t("job.sync"));
  let r = null;
  try {
    let ear = SYNC_DEAF === sid || syncOurs() || (EMBED && !webFree());
    if (!ear) {
      // over a page, its player says where the sound is
      if (EMBED && (await webFilm()) !== sid) { say(t("err.net")); return; }
      r = await syncJob(await api(`/api/sessions/${sid}/autosync`, { method: "POST",
        body: JSON.stringify({ t: Math.max(0, V.currentTime || 0), frames: syncFrames() }) }).catch(() => null), say);
      ear = EMBED && syncKeyOf(r) === "err.web_audio";
      if (ear) SYNC_DEAF = sid;
    }
    if (ear && SESSION?.id === sid) {
      const site = r && jobMsg(r, "");
      r = await syncJob(await syncEar(sid, say, quiet), say);
      if (site && syncKeyOf(r) === "embed.ext_old") r = { error: `${site} ${t("embed.ext_old")}`, said: true };
    }
  } finally {
    SYNC_JOB = false;
    $("sync-auto").disabled = false;
  }
  // meanwhile, another film was opened or its lines changed
  if (SESSION?.id !== sid || SESSION.srt_source !== from) { if (SYNC_NEXT === next) SYNC_NEXT = null; return; }
  const got = r?.status === "done" ? r.result : null;
  let text;
  const at = V.currentTime || 0;
  if (quiet) {
    say("");
    if (!got || SYNC_NEXT !== next) return;  // or undone, or put right by hand, meanwhile
    SYNC_NEXT = got.whole || n + 1 >= SYNC_WAITS.length ? null : { at, wait: SYNC_WAITS[n + 1], n: n + 1, left: left - 1 };
    const line = lineAt(at), moved = line * got.rate + got.offset - at;
    // so little is taste, theirs or that of whoever wrote the lines: this one stays where it is
    if (Math.abs(moved) < 0.5) { if (!syncSame(got.rate, RATE)) moveSync(at - line * got.rate, got.rate); return; }
    syncChange(got.offset, got.rate, t("sync.again"));
    toast(t("sync.again"), "ok", { label: t("sync.undo"), fn: syncUndo });
    return;
  }
  if (got) {
    SYNC_NEXT = got.whole || syncOurs() || !syncAlone() ? null : { at, wait: SYNC_WAITS[0], n: 0, left: 8 };
    const moved = lineAt(at) * got.rate + got.offset - at, other = got.rate !== 1;
    text = got.whole ? (other ? "sync.done_rate" : "sync.done") : (other ? "sync.rate" : "sync.done_here") + (SYNC_NEXT ? "_on" : "");
    if (Math.abs(moved) < 0.2 && syncSame(got.rate, RATE)) say(text = t("sync.fine"));
    else syncChange(got.offset, got.rate, text = t(text));
  } else {
    const why = r?.status ? jobMsg(r, t("job.failed")) : errMsg(r, t("err.net"));
    // these already say what to do
    const enough = r?.said || /^err\.(sync_lost|hear_(allow|muted|moved))$|^embed\.ext_old$/.test(syncKeyOf(r));
    say(text = enough ? why : `${why} ${t("sync.else")}`);
  }
  if ($("sync-box").hidden) toast(text, got ? "ok" : "err");
}

function initSync() {
  $("sync-close").onclick = closeSync;
  $("sync-auto").onclick = () => syncAuto();
  $("sync-undo").onclick = syncUndo;
  $("sync-reset").onclick = () => { SYNC_NEXT = null; syncChange(0, 1, ""); };
  $("sync-lines").onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) syncHere(+b.dataset.i); };
  $("sync-fine").onclick = (e) => { const b = e.target.closest("[data-d]"); if (b) bumpOffset(+b.dataset.d); };
  $("sync-open").onclick = openSync;
  $("nf-sync").onclick = openSync;
  $("sync-other").onclick = syncOther;
  V.addEventListener("timeupdate", syncTick);
  V.addEventListener("timeupdate", syncTell);
  V.addEventListener("timeupdate", syncMore);
  V.addEventListener("seeked", syncTick);
}
