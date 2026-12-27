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
// (its line), times, alone (the only new one in it)}]. stateOf(lemma): its state; floor: how
// frequent it has to be; carded: the ones with a card.
// Each word once, in the line that teaches it best: where it is the only new one, or one of
// two; whole, and neither short nor long. With three new words, the line teaches none.
function bestWords(segs, { stateOf, floor, carded = new Set(), limit = BEST_MAX }) {
  const words = new Map();
  segs.forEach((seg, i) => {
    const said = (seg.tokens || []).filter((x) => x.is_word && x.lemma);
    const fresh = said.filter((x) => stateOf(x.lemma) === "unknown");
    if (!fresh.length) return;
    const news = new Set(fresh.map((x) => x.lemma)).size;
    const cost = (news > 1 ? 2 : 0) + (bestWhole(segs, i) ? 0 : 1)
      + (said.length < BEST_SHORT || said.length > BEST_LONG ? 1 : 0);
    for (const x of fresh) {
      const w = words.get(x.lemma) || { times: 0, names: 0, zipf: 0, cost: Infinity };
      words.set(x.lemma, w);
      w.times++;
      w.zipf = Math.max(w.zipf, x.zipf || 0);
      if (x.pos === "PROPN") { w.names++; continue; }
      const alone = news === 1;
      if (news > 2 || cost > w.cost || (cost === w.cost && (w.alone || !alone))) continue;
      Object.assign(w, { cost, alone, at: i, word: x.t, pos: x.pos });
    }
  });
  const rows = [...words].filter(([lemma, w]) => w.at !== undefined && w.zipf >= floor && !carded.has(lemma)
    && w.names * 2 < w.times && w.pos !== "NUM" && !/\d/.test(w.word));
  // those of the grammar are the most frequent of all, and a card teaches little of them
  const last = (w) => (BEST_GRAMMAR.has(w.pos) ? 1 : 0);
  const use = (w) => w.zipf + BEST_AGAIN * Math.log2(w.times);
  rows.sort(([, a], [, b]) => last(a) - last(b) || use(b) - use(a) || a.at - b.at);
  return rows.slice(0, limit).map(([lemma, w]) => ({ lemma, word: w.word, at: w.at, times: w.times, alone: w.alone }));
}

// ---------- the list ----------
const BEST_ASK = 5;               // meanings asked for at a time: the ones above come first
const bestNew = () => ({
  rows: [], ticks: new Set(), touched: false,       // until something is ticked by hand, the first ten are
  carded: new Set(), ready: null, loaded: false,    // the words with a card, and whether they're known yet
  brief: new Map(), asking: false,                  // what each word means, by line
  end: "",                                          // the notice at the end: "", "said" or "closed"
});
let BEST = bestNew();

// another film, or the same one read again
function resetBest() {
  BEST = bestNew();
  $("best-note").hidden = true;
}

function bestReady() {
  const me = BEST;
  me.ready ||= api("/api/cards/batch").catch(() => null).then((r) => {
    me.carded = new Set(r?.words || []);
    me.loaded = true;
  });
  return me.ready;
}

function bestCount() {
  BEST.rows = bestWords(SEGS, { stateOf: stOf, floor: recFloor(), carded: BEST.carded });
  if (!BEST.touched) BEST.ticks = new Set(BEST.rows.slice(0, BEST_TICKED).map((r) => r.lemma));
}
const bestPicked = () => BEST.rows.filter((r) => BEST.ticks.has(r.lemma));
const bestShown = () => PANEL_MODE === "best" && columnShown();
const bestKey = (r) => `${r.lemma}|${SEGS[r.at].start}`;
const bestAsk = (r) => ({ segment_index: r.at, seg_start: SEGS[r.at].start, selection: r.word, lemma: r.lemma });

// its line, with the word marked as in the subtitles: green if it's the only new one
function bestLine(r) {
  const seg = SEGS[r.at], hasWs = seg.tokens[0].ws !== undefined || reconstructWs(seg);
  return seg.tokens.map((x, k) => (!hasWs && k && x.is_word ? " " : "")
    + (x.is_word && x.lemma === r.lemma ? `<mark class="rec-w${r.alone ? 1 : 2}">${esc(x.t)}</mark>` : esc(x.t))
    + (hasWs && x.ws ? " " : "")).join("").trim();
}

function bestRow(r) {
  const said = BEST.brief.get(bestKey(r)), on = BEST.ticks.has(r.lemma);
  return `<div class="bw" data-l="${esc(r.lemma)}">
    <div class="bw-h"><label><input type="checkbox" data-k="tick"${on ? " checked" : ""}><span class="bw-w">${esc(said?.word || lemmaLabel(r.lemma))}</span></label>${
      r.times > 1 ? `<span class="bw-n" title="${esc(t("best.times", r.times))}">×${r.times}</span>` : ""
    }<button type="button" class="small" data-k="known">${esc(t("best.known"))}</button></div>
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
    bestReady().then(() => { if (me === BEST) renderBest(); });
    return;
  }
  bestCount();
  const { rows, carded } = BEST, box = $("best-list");
  $("best-head").hidden = !rows.length;
  $("best-empty").hidden = rows.length > 0;
  if (!rows.length) {
    const left = SEGS.some((s) => (s.tokens || []).some((x) => isRecWord(x) && !carded.has(x.lemma)));
    $("best-empty").textContent = t(!SEGS.length ? "words.empty" : left ? "best.few" : "best.over");
  }
  // painted again, whoever is on the keyboard stays where they were: on the next row, if
  // theirs is gone
  const had = document.activeElement?.closest?.("#best-list [data-k]"), was = had?.closest(".bw");
  const n = was ? [...box.children].indexOf(was) : -1;
  box.innerHTML = rows.map(bestRow).join("");
  if (was) {
    const now = [...box.children].find((x) => x.dataset.l === was.dataset.l) || box.children[Math.min(n, rows.length - 1)];
    now?.querySelector(`[data-k="${had.dataset.k}"]`).focus({ preventScroll: true });
  }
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
}

function bestAll(on) {
  BEST.touched = true;
  BEST.ticks = new Set(on ? BEST.rows.map((r) => r.lemma) : []);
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

// ---------- when the film ends ----------
const BEST_REST = 0.15;           // of the film, after the last line: with more, the lines aren't all there

function bestOver() {
  if (!SESSION || !SEGS.length || VIEW !== "player" || !V.duration || NF_CAPTURING) return false;
  if (LIVE && LIVE.sid === SESSION.id) return false;
  if (V.ended) return true;
  const now = V.currentTime;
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
  $("bn-go").onclick = openBest;
  $("bn-close").onclick = () => { BEST.end = "closed"; $("best-note").hidden = true; };
  V.addEventListener("timeupdate", bestEnd);
  V.addEventListener("ended", bestEnd);
}

if (typeof module !== "undefined" && module.exports) module.exports = { bestWords };
