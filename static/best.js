// «Best words»: the words of this video most worth a card, and the cards of the ticked
// ones, all in one go. The list is in the side column, next to «Words»; the rec chip and
// a small notice when the film ends also lead to it.
//
// Loaded before app.js: what is here uses its functions only when run (see initBest).

const BEST_MAX = 30;              // words in the list
const BEST_TICKED = 10;           // and how many of them come ticked
const BEST_SHORT = 4, BEST_LONG = 14;      // words in a line: with fewer it says little, with more it's hard to recall
const BEST_AGAIN = 0.5;           // said twice as often in this video, half a point of zipf
const BEST_GRAMMAR = new Set(["ADP", "DET", "PRON", "AUX", "CCONJ", "SCONJ", "PART"]);

const bestEnds = (text) => /[.!?…。！？]["»”’)\]]*\s*$/.test(text || "");

// Is the line a sentence from beginning to end? Subtitles split them.
function bestWhole(segs, i) {
  const { text = "", start } = segs[i], before = segs[i - 1];
  const goesOn = before && !bestEnds(before.text) && start - before.end <= 2;
  return bestEnds(text) && !goesOn && !/^[^\p{L}]*\p{Ll}/u.test(text);
}

// The words worth learning, the most useful first: [{lemma, word (as it is said there), at
// (its line), times, news (how many new ones that line has)}]. stateOf(lemma): its state; floor: how
// frequent it has to be; carded: the ones with a card (as said there, or its lemma).
// Each word once, in the line that teaches it best: where it is the only new one, or one of
// two; whole, and neither short nor long. A line with more teaches little, but it is all
// that somebody starting has: with fewer than ten, those fill the list up to ten, at the end.
function bestWords(segs, { stateOf, floor, carded = new Set(), limit = BEST_MAX }) {
  const words = new Map();
  segs.forEach((seg, i) => {
    const said = (seg.tokens || []).filter((x) => x.is_word && x.lemma);
    const fresh = said.filter((x) => stateOf(x.lemma) === "unknown");
    if (!fresh.length) return;
    const news = new Set(fresh.map((x) => x.lemma)).size;
    const cost = (news > 2 ? 10 * news : news > 1 ? 2 : 0) + (bestWhole(segs, i) ? 0 : 1)
      + (said.length < BEST_SHORT || said.length > BEST_LONG ? 1 : 0);
    for (const x of fresh) {
      const w = words.get(x.lemma) || { times: 0, names: 0, zipf: 0, cost: Infinity };
      words.set(x.lemma, w);
      w.times++;
      w.zipf = Math.max(w.zipf, x.zipf || 0);
      if (x.pos === "PROPN") { w.names++; continue; }
      if (cost > w.cost || (cost === w.cost && news >= w.news)) continue;
      Object.assign(w, { cost, news, at: i, word: x.t, pos: x.pos });
    }
  });
  const rows = [...words].filter(([lemma, w]) => w.at !== undefined && w.zipf >= floor
    && !carded.has(lemma) && !carded.has(w.word.toLowerCase()) && w.names * 2 < w.times && w.pos !== "NUM" && !/\d/.test(w.word));
  const hard = (w) => (w.news > 2 ? 1 : 0), good = rows.filter(([, w]) => !hard(w)).length;
  // those of the grammar are the most frequent of all, and a card teaches little of them
  const last = (w) => (BEST_GRAMMAR.has(w.pos) ? 1 : 0);
  const use = (w) => w.zipf + BEST_AGAIN * Math.log2(w.times);
  rows.sort(([, a], [, b]) => hard(a) - hard(b) || last(a) - last(b) || use(b) - use(a) || a.at - b.at);
  return rows.slice(0, Math.min(limit, Math.max(good, BEST_TICKED)))
    .map(([lemma, w]) => ({ lemma, word: w.word, at: w.at, times: w.times, news: w.news }));
}

// ---------- the list ----------
const BEST_ASK = 5;               // meanings asked for at a time: the ones above come first
const bestNew = () => ({
  rows: [], ticks: new Set(), touched: false,       // until something is ticked by hand, the first ten are (bestCount)
  carded: new Set(), ready: null, loaded: false,    // the words with a card, and whether they're known yet
  brief: new Map(), asking: false,                  // what each word means, by line
  warn: false,                                      // over a page, said what it takes and waiting for a yes
  end: "",                                          // the notice at the end: "", "said" or "closed"
});
let BEST = bestNew();
// cards being made, one lot at a time: {words, args, stopping, stop()}. tape: over a page,
// which is playing its lines again
let BEST_JOB = null;

// another film, or the same one read again
function resetBest() {
  BEST = bestNew();
  $("best-note").hidden = true;
  $("best-says").textContent = "";
}

function bestReady() {
  const me = BEST;
  me.ready ||= api("/api/cards/batch").catch(() => null).then((r) => {
    me.carded = new Set(r?.words || []);
    me.loaded = true;
    if (r?.job_id && !BEST_JOB) bestFollow(r.job_id);       // started before the page was reloaded
  });
  return me.ready;
}

function bestCount() {
  BEST.rows = bestWords(SEGS, { stateOf: stOf, floor: recFloor(), carded: BEST.carded });
  // not the ones of harder lines: those are for the person to choose
  if (!BEST.touched) BEST.ticks = new Set(BEST.rows.slice(0, BEST_TICKED).filter((r) => r.news < 3).map((r) => r.lemma));
}
const bestPicked = () => BEST.rows.filter((r) => BEST.ticks.has(r.lemma));
const bestShown = () => PANEL_MODE === "best" && columnShown();
const bestKey = (r) => `${r.lemma}|${SEGS[r.at].start}`;
const bestAsk = (r) => ({ segment_index: r.at, seg_start: SEGS[r.at].start, selection: r.word, lemma: r.lemma });

// its line, with the word marked as in the subtitles: green if it's the only new one, blue
// if there is another, and like any new word if there are more
function bestLine(r) {
  const seg = SEGS[r.at], hasWs = seg.tokens[0].ws !== undefined || reconstructWs(seg);
  return seg.tokens.map((x, k) => (!hasWs && k && x.is_word ? " " : "")
    + (x.is_word && x.lemma === r.lemma ? `<mark class="${r.news < 3 ? "rec-w" + r.news : "new"}">${esc(x.t)}</mark>` : esc(x.t))
    + (hasWs && x.ws ? " " : "")).join("").trim();
}

function bestRow(r) {
  const said = BEST.brief.get(bestKey(r)), on = BEST.ticks.has(r.lemma);
  const sent = BEST_JOB?.words.has(r.lemma) ? " disabled" : "";     // its card is on the way
  return `<div class="bw" data-l="${esc(r.lemma)}">
    <div class="bw-h"><label><input type="checkbox" data-k="tick"${on ? " checked" : ""}${sent}><span class="bw-w">${esc(said?.word || lemmaLabel(r.lemma))}</span></label>${
      r.times > 1 ? `<span class="bw-n" title="${esc(t("best.times", r.times))}">×${r.times}</span>` : ""
    }<button type="button" class="small" data-k="known"${sent}>${esc(t("best.known"))}</button></div>
    <div class="bw-es">${esc(said?.es || "")}</div>
    <button type="button" class="bw-line" data-k="line" title="${esc(t("best.go"))}">${bestLine(r)}</button>
  </div>`;
}

function renderBest() {
  if (!BEST.loaded) {
    const me = BEST;
    $("best-empty").textContent = t("lvl.loading");
    $("best-empty").hidden = false;
    $("best-head").hidden = true;
    $("best-list").innerHTML = "";
    bestFoot();
    bestReady().then(() => { if (me === BEST) renderBest(); });
    return;
  }
  bestCount();
  const { rows } = BEST, box = $("best-list"), items = () => [...box.children].filter((x) => x.dataset.l);
  $("best-head").hidden = !rows.length;
  $("best-empty").hidden = rows.length > 0;
  if (!rows.length) $("best-empty").textContent = t(SEGS.length ? "best.over" : "words.empty");
  // painted again, whoever is on the keyboard stays where they were: on the next row, if
  // theirs is gone
  const had = document.activeElement?.closest?.("#best-list [data-k]"), was = had?.closest(".bw");
  const n = was ? items().indexOf(was) : -1, hard = rows.findIndex((r) => r.news > 2);
  box.innerHTML = rows.map((r, k) => (k === hard ? `<p class="bw-few">${esc(t("best.few"))}</p>` : "") + bestRow(r)).join("");
  if (was) {
    const now = items().find((x) => x.dataset.l === was.dataset.l) || items()[Math.min(n, rows.length - 1)];
    now?.querySelector(`[data-k="${had.dataset.k}"]`).focus({ preventScroll: true });
  }
  bestFoot();
  bestSay();
}

// The meanings, a few at a time and only with the list on view: a word takes the server a
// moment. They are put in place without painting the rows again under the pointer.
async function bestSay() {
  const me = BEST;
  if (me.asking) return;
  me.asking = true;
  try {
    while (me === BEST && bestShown()) {
      const some = me.rows.filter((r) => !me.brief.has(bestKey(r))).slice(0, BEST_ASK);
      if (!some.length) return;
      const keys = some.map(bestKey);
      const got = await api("/api/words/brief", { method: "POST",
        body: JSON.stringify({ session_id: SESSION.id, words: some.map(bestAsk) }) }).catch(() => null);
      if (me !== BEST) return;
      some.forEach((r, k) => {
        const said = got?.words?.[k] || {};
        me.brief.set(keys[k], said);
        const row = [...$("best-list").children].find((x) => x.dataset.l === r.lemma);
        if (!row) return;
        if (said.word) row.querySelector(".bw-w").textContent = said.word;
        row.querySelector(".bw-es").textContent = said.es || "";
      });
    }
  } finally { me.asking = false; }
}

// ---------- what is done with each ----------
function bestTick(lemma, on) {
  BEST.touched = true;
  if (on) BEST.ticks.add(lemma); else BEST.ticks.delete(lemma);
  bestFoot();
}

function bestAll(on) {
  BEST.touched = true;
  // those being made stay as they are
  BEST.ticks = new Set(BEST.rows.map((r) => r.lemma).filter((l) => (BEST_JOB?.words.has(l) ? BEST.ticks.has(l) : on)));
  renderBest();
}

// It goes, and no other is ticked in its place: nobody has looked at that one.
function bestKnown(lemma) {
  BEST.touched = true;
  BEST.ticks.delete(lemma);
  return setStatus(lemma, "known");
}

function bestGo(lemma) {
  const r = BEST.rows.find((x) => x.lemma === lemma);
  if (r) gotoSeg(r.at);
}

function openBest() {
  $("best-note").hidden = true;
  leaveFullscreen();                    // the column isn't painted in full screen
  showColumn();
  setPanelTab("best");
  // in a narrow window the column goes under the video
  if (!EMBED && window.matchMedia("(max-width: 759.98px)").matches) $("side-panel").scrollIntoView({ block: "nearest" });
}

// ---------- their cards, all in one go ----------
function bestFoot() {
  const picked = bestPicked(), n = picked.length, job = BEST_JOB;
  const secs = !job && BEST.warn ? bestTakes(picked) : 0;
  $("best-foot").hidden = !job && !BEST.rows.length && !$("best-says").textContent;
  $("best-warn").hidden = !secs;
  if (secs) $("best-tells").textContent = secs < 90 ? t("best.tape_secs", secs) : t("best.tape_mins", Math.ceil(secs / 60));
  $("best-make").hidden = !!job || secs > 0;
  $("best-make").disabled = !n;
  $("best-make").textContent = n ? tn("best.make", n) : t("best.make_none");
  $("best-job").hidden = !job;
  if (!job) return;
  $("best-now").textContent = job.args ? t("job.cards", ...job.args) : t("best.start");
  $("best-bar").value = job.args ? (job.args[0] - 1) / job.args[1] : 0;
  $("best-stop").disabled = !!job.stopping;
  $("best-stop").textContent = t(job.stopping ? "best.stopping" : "best.stop");
  if (!job.tape) return;                // the same, where it's seen with the column away
  $("bt-now").textContent = $("best-now").textContent;
  $("bt-stop").disabled = $("best-stop").disabled;
  $("bt-stop").textContent = t(job.stopping ? "best.stopping" : "best.stop_esc");
}

// What is ticked when it ends is what wasn't made: pressing again goes on with it.
// sure: over a page, they know that the film is going to be moved.
async function bestMake(sure = false) {
  const picked = bestPicked();
  if (BEST_JOB || !SESSION || !picked.length || NF_CAPTURING) return;
  if (EMBED && !sure && bestTakes(picked)) {
    BEST.warn = true;
    bestFoot();
    return;
  }
  BEST.warn = false;
  BEST.touched = true;
  $("best-says").textContent = "";
  const job = BEST_JOB = { words: new Set(picked.map((r) => r.lemma)) };
  if (EMBED) { await bestTape(picked, job); return; }
  renderBest();
  const r = await api("/api/cards/batch", { method: "POST", body: JSON.stringify({ session_id: SESSION.id,
    words: picked.map(bestAsk), offset: OFFSET, rate: RATE }) }).catch(() => null);
  if (r?.job_id) await bestFollow(r.job_id, job);
  else bestEnded(errMsg(r, t("err.net")), "err");
}

async function bestStop() {
  if (!BEST_JOB?.stop || BEST_JOB.stopping) return;
  BEST_JOB.stopping = true;
  bestFoot();
  await BEST_JOB.stop();
}

// The job in the server, until it ends; it goes on if this page is closed.
async function bestFollow(jid, job = { words: new Set() }) {
  BEST_JOB = job;
  job.stop = () => api(`/api/cards/batch/${jid}/stop`, { method: "POST" }).catch(() => null);
  const got = [0, 0];
  for (;;) {
    const j = await api("/api/jobs/" + jid).catch(() => null);
    if (!j?.status) { bestEnded(t("job.lost"), "err"); return; }       // the server was started again
    job.args = j.key === "job.cards" ? j.args : null;
    bestGot(j.result, got);
    if (j.status !== "running") {
      if (j.status === "done") bestEnded(bestTells(j.result), j.result.made.length ? "ok" : "err");
      else bestEnded(jobMsg(j, t("job.failed")), "err");
      return;
    }
    bestFoot();
    await new Promise((ok) => setTimeout(ok, 500));
  }
}

// The words of the cards made since last time go off the list. got: how many it had seen.
function bestGot(r, got) {
  const made = (r?.made || []).slice(got[0]), dup = (r?.missed || []).slice(got[1]).filter((m) => m.why === "dup");
  got[0] = r?.made.length || 0;
  got[1] = r?.missed.length || 0;
  if (!made.length && !dup.length) return;
  for (const m of [...made, ...dup]) BEST.carded.add(m.lemma);
  for (const m of made) if (m.status) STATUS[m.lema] = m.status;
  if (SESSION) { renderSegs(); renderOverlay(); updateComp(); }
  refreshAnki();
}

// Over a page the sound and the picture of a line are had by playing it again, so this
// can't be done in the server while they go on watching: it is one line after another,
// with the film theirs again at the end, where it was.
const BEST_LINE = 3;              // seconds for each, besides its own: going there and making the card
const BEST_BETWEEN = 800;         // ms between two lines: while one is recorded nothing can be over the film

// How long, in seconds, rounded up to tens. 0: they are all recorded already.
function bestTakes(rows) {
  const lines = [...new Set(rows.map((r) => r.at))].map((i) => SEGS[i]).filter((s) => !s.audio_file);
  return Math.ceil(lines.reduce((n, s) => n + (s.end - s.start) * RATE + BEST_LINE, 0) / 10) * 10;
}

async function bestTape(rows, job) {
  const sid = SESSION.id, ep = EMBED_EP, words = rows.map(bestAsk), moves = bestTakes(rows) > 0;
  const same = () => SESSION?.id === sid && EMBED_EP === ep && SEGS.length > 0;
  const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
  const out = { total: words.length, made: [], missed: [], stopped: false };
  // at the very end the page would go on to the next one
  const back = Math.min(V.currentTime, V.duration - 2 || Infinity), played = !V.paused, column = columnShown();
  let mute = false, failed = 0;
  Object.assign(job, { tape: moves, stop: () => {} });
  MINING++;                               // the lines aren't changed for others meanwhile
  if (moves) {
    stopDict();                           // it moves the film too, to its own line
    closePopup(); closeSync(); hideColumn();
    document.documentElement.classList.add("best-tape");
    $("best-tape").hidden = false;
    V.pause();
  }
  try {
    for (const [k, w] of words.entries()) {
      if (!job.stopping) {
        job.args = [k + 1, words.length];
        bestFoot();
        if (moves) await wait(BEST_BETWEEN);
      }
      if (job.stopping || !same()) { out.stopped = true; break; }
      const i = SEGS.findIndex((s) => s.start === w.seg_start);
      if (!SEGS[i].audio_file && !mute) {
        // a line that can't be recorded has its card all the same, as when made by hand.
        // Without leave, or if two in a row fail, the rest aren't tried
        if (await nfCapture(i)) failed = 0;
        else mute = ++failed > 1 || ["err.rec_allow", "err.rec_taken", "err.asb_offline"].includes(NF_FAIL?.error_key);
        if (!same()) { out.stopped = true; break; }
      }
      const r = await api("/api/cards/mine", { method: "POST", body: JSON.stringify({ session_id: sid, segment_index: i,
        seg_start: w.seg_start, selection: w.selection, paraula_es: "", offset: OFFSET, rate: RATE, replay: false, kind: cardKind() }) }).catch(() => null);
      const word = { lemma: w.lemma, word: w.selection };
      if (!r || r.error) out.missed.push({ ...word, why: "failed" });
      else if (r.duplicate) out.missed.push({ ...word, why: "dup" });
      else out.made.push({ ...word, lema: r.lema, status: r.word_status, voice: r.voice, queued: !(r.sent_now || r.voiced) });
    }
  } finally {
    MINING--;
    if (moves) {
      document.documentElement.classList.remove("best-tape");
      $("best-tape").hidden = true;
      if (same()) {
        V.currentTime = back;
        setCur(SegMap.at(SEGS, lineAt(back), -1));
        if (played) V.play();
        if (column) showColumn();
      }
    }
    bestEnded("");
  }
  bestGot(out, [0, 0]);
  bestEnded(bestTells(out), out.made.length ? "ok" : "err");
}

// Meanwhile the film isn't to be touched: the only key is the one that stops it.
function bestTapeKey(e) { if (e.key === "Escape") bestStop(); }

function bestTells({ made, missed, stopped }) {
  const names = (list) => list.map((m) => m.word).join(", ");
  const dup = missed.filter((m) => m.why === "dup"), not = missed.filter((m) => m.why !== "dup");
  const mute = made.filter((m) => !m.voice);
  return [stopped && t("best.stopped"),
    made.length ? tn("best.made", made.length) : t("best.made_none"),
    made.some((m) => m.queued) && t("best.queued"),
    mute.length && t("best.mute", names(mute)),
    not.length && t("best.missed", names(not)),
    dup.length && t("best.dup", names(dup))].filter(Boolean).join(" ");
}

function bestEnded(text, cls) {
  BEST_JOB = null;
  $("best-says").textContent = text;
  if (bestShown()) renderBest();
  else { bestFoot(); if (text) toast(text, cls, null, 8000); }
}

// ---------- when the film ends ----------
const BEST_REST = 0.15;           // of the film, after the last line: with more, the lines aren't all there

function bestOver() {
  if (!SESSION || !SEGS.length || VIEW !== "player" || !V.duration || NF_CAPTURING || BEST_JOB) return false;
  if (LIVE && LIVE.sid === SESSION.id) return false;
  if (EMBED && !embedPlays()) return false;               // an ad
  const now = V.currentTime;
  if (V.ended || V.duration - now < 0.3) return true;     // the lines may last until the very end
  return lineAt(now) > SEGS[SEGS.length - 1].end && V.duration - now < V.duration * BEST_REST;
}

// A notice, once and small: the list never opens by itself over the film.
function bestEnd() {
  const me = BEST;
  if (me.end === "closed") return;
  if (!bestOver()) {
    if (me.end) { me.end = ""; $("best-note").hidden = true; }
    return;
  }
  if (me.end) return;
  me.end = "said";
  bestReady().then(() => {
    if (me !== BEST || me.end !== "said" || bestShown()) return;
    bestCount();
    if (!me.rows.length) return;
    $("bn-go").textContent = tn("best.note", me.rows.length);
    $("best-note").hidden = false;
  });
}

function initBest() {
  const lemma = (e) => e.target.closest(".bw")?.dataset.l;
  $("tab-best").onclick = () => setPanelTab("best");
  $("best-all").onclick = () => bestAll(true);
  $("best-none").onclick = () => bestAll(false);
  $("best-list").onchange = (e) => bestTick(lemma(e), e.target.checked);
  $("best-list").onclick = (e) => {
    const what = e.target.closest("[data-k]");
    if (!what) return;
    // pressed with the mouse it lets go of the keyboard, or the space bar would press it
    // again instead of pausing (with the keyboard, detail is 0)
    if (e.detail) what.blur();
    if (what.dataset.k === "known") bestKnown(lemma(e));
    if (what.dataset.k === "line") bestGo(lemma(e));
  };
  $("best-make").onclick = () => bestMake();
  $("best-go").onclick = () => bestMake(true);
  $("best-cancel").onclick = () => { BEST.warn = false; bestFoot(); };
  $("best-stop").onclick = $("bt-stop").onclick = bestStop;
  $("bn-go").onclick = openBest;
  $("bn-close").onclick = () => { BEST.end = "closed"; $("best-note").hidden = true; };
  V.addEventListener("timeupdate", bestEnd);
  V.addEventListener("ended", bestEnd);
}

if (typeof module !== "undefined" && module.exports) module.exports = { bestWords };
