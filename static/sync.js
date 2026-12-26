// The subtitles, on their time. Over a page and in the app's own player.
//
// The ones found around are often a few seconds early or late, and some drift. Two ways
// of putting that right, in the box that Y opens: Whisper hears a bit of the film and
// compares it with the lines (app/autosync.py), or the person presses a line at the
// moment they hear it. What comes out is kept with the film.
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

// ---------- the box ----------
// the letter that opens it, unless the person has given it to something else
const syncKey = () => (KEY2ACTION.y ? "" : "y");

function toggleSync() { if ($("sync-box").hidden) openSync(); else closeSync(); }

function openSync() {
  if (!SEGS.length) return;
  if (EMBED && WEB_CHOOSING) webClose();        // they go in the same place
  $("sync-says").textContent = syncDeaf();
  $("sync-box").hidden = false;
  renderSync();
}

function closeSync() { $("sync-box").hidden = true; }

// another film: what was done with the one before can't be undone here
function resetSync() { closeSync(); SYNC_UNDO = null; }

// Why Whisper has nothing to do here, or "".
function syncDeaf() {
  if (SESSION?.srt_source === "whisper") return t("sync.heard");
  if (!EMBED) return "";
  if (EMBED_ID !== "web" || WEB.locked) return `${t("sync.protected", EMBED_SITE.name)} ${t("sync.else")}`;
  return /^https?:/.test(WEB.page) ? "" : `${t("err.web_audio", webHost())} ${t("sync.else")}`;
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

// "that line is being said now"
function syncHere(i) {
  if (SEGS[i]) syncChange(V.currentTime - SYNC_LATE - SEGS[i].start * RATE, RATE, t("sync.moved"));
}

function syncUndo() {
  const was = SYNC_UNDO;
  if (!was) return;
  SYNC_UNDO = null;
  $("sync-says").textContent = "";
  moveSync(...was);
}

// They aren't the ones that suit: a transcription, or a file.
function syncOther() {
  closeSync();
  if (EMBED) webChoose(); else $("retranscribe-btn").onclick();
}

// ---------- Whisper hears a bit of it ----------
async function syncAuto() {
  if (SYNC_JOB || !SESSION) return;
  const { id: sid, srt_source: from } = SESSION;
  const say = (text) => { if (SESSION?.id === sid) $("sync-says").textContent = text; };
  SYNC_JOB = true;
  $("sync-auto").disabled = true;
  say(t("job.sync"));
  let r = null;
  try {
    // over a page, its player says where the sound is
    if (EMBED && (await webFilm()) !== sid) { say(t("err.net")); return; }
    r = await api(`/api/sessions/${sid}/autosync`, { method: "POST",
      body: JSON.stringify({ t: Math.max(0, V.currentTime || 0) }) }).catch(() => null);
    const jid = r?.job_id;
    while (jid) {
      r = await api("/api/jobs/" + jid).catch(() => null);
      if (!r || r.status !== "running") break;
      say(jobMsg(r, t("job.sync")));
      await new Promise((ok) => setTimeout(ok, 500));
    }
  } finally {
    SYNC_JOB = false;
    $("sync-auto").disabled = false;
  }
  // meanwhile, another film was opened or its lines changed
  if (SESSION?.id !== sid || SESSION.srt_source !== from) return;
  const got = r?.status === "done" ? r.result : null;
  let text;
  if (got) {
    const now = V.currentTime || 0, line = lineAt(now);
    const moved = line * got.rate + got.offset - now;
    text = got.rate !== 1 ? "sync.done_rate" : !got.whole ? "sync.done_here" : "sync.done";
    if (Math.abs(moved) < 0.2 && got.rate === RATE) say(text = t("sync.fine"));
    else syncChange(got.offset, got.rate, text = t(text));
  } else {
    const why = r?.status ? jobMsg(r, t("job.failed")) : errMsg(r, t("err.net"));
    say(text = (r?.key || r?.error_key) === "err.sync_lost" ? why : `${why} ${t("sync.else")}`);
  }
  if ($("sync-box").hidden) toast(text, got ? "ok" : "err");
}

function initSync() {
  $("sync-close").onclick = closeSync;
  $("sync-auto").onclick = syncAuto;
  $("sync-undo").onclick = syncUndo;
  $("sync-reset").onclick = () => syncChange(0, 1, "");
  $("sync-lines").onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) syncHere(+b.dataset.i); };
  $("sync-fine").onclick = (e) => { const b = e.target.closest("[data-d]"); if (b) bumpOffset(+b.dataset.d); };
  $("sync-open").onclick = openSync;
  $("nf-sync").onclick = openSync;
  $("sync-other").onclick = syncOther;
  V.addEventListener("timeupdate", syncTick);
  V.addEventListener("seeked", syncTick);
}
