// The dictation: a line is heard, with its text hidden, and written. In the app's own
// player and over a page.
//
// While it is on the film goes line by line: it plays one, stops at its end and waits. What
// would give the line away (its text, the translation, the rest of the list) is hidden by
// the CSS, from data-dict on #player; auto-pause and the others are passed over, not
// changed. So leaving it leaves everything as it was. What was written is compared in
// compare.js. Nothing is kept: it's practice, not a test.
//
// Loaded before app.js; it uses its functions only when run.

// null, or { i: the line; seen: it is on view; wrote, got: what was written and what
// Compare said; there: the film got to the line; since: when it was sent; timer: to stop at
// the end; rate, slow: the speed from before the slow one, and the slow one }
let DICT = null;

const DICT_TAIL = 0.2;           // s: the last sound goes on a little after the line
const DICT_AWAY = 1.5;           // s out of the line: the film was moved by hand
const DICT_SEEK = 4000;          // ms: if it isn't there by then, it won't come

// ---------- its place in the film ----------
// from that line on (or back), one with words: not ♪, nor [música]
function dictFind(i, step = 1) {
  while (SEGS[i] && !Compare.spoken(SEGS[i].text)) i += step;
  return SEGS[i] ? i : -1;
}
function dictLineNow() {
  const te = lineAt(V.currentTime || 0), on = SegMap.at(SEGS, te, CUR);
  return dictFind(on >= 0 ? on : SegMap.next(SEGS, te, -1));
}
const dictFrom = () => filmAt(SEGS[DICT.i].start) + 0.01;
function dictEnd() {
  const { end } = SEGS[DICT.i], next = SEGS[DICT.i + 1];
  const to = next ? Math.min(end + DICT_TAIL, Math.max(end, next.start - 0.05)) : end + DICT_TAIL;
  // not the very end of the film: from there, play starts it over
  return Math.min(filmAt(to), (V.duration || Infinity) - 0.05);
}
const dictAway = (t) => t < dictFrom() - DICT_AWAY || t > dictEnd() + DICT_AWAY;
// a line is being recorded (by playing it) or the tab is heard: the film is theirs
const dictBusy = () => !!(NF_CAPTURING || SYNC_EAR);

// ---------- on and off ----------
const toggleDict = (byKey) => (DICT ? stopDict(byKey) : startDict());

function startDict() {
  if (!SESSION) return;
  let i = dictLineNow();
  if (i < 0) i = dictFind(SEGS.length - 1, -1);        // past the last one
  if (i < 0) {
    toast(t(LIVE && LIVE.sid === SESSION.id ? "dict.wait" : EMBED ? "dict.none_here" : "dict.none"), "err", null, 6000);
    return;
  }
  closeMoreMenu(); closeSync();
  if (WEB_CHOOSING) webClose();
  DICT = { i };
  dictGo(i);
}

// byKey: with a key that is still down
function stopDict(byKey = false) {
  if (!DICT) return;
  dictRate();
  clearTimeout(DICT.timer);
  DICT = null;
  paintDict();
  renderOverlay();
  // The keyboard was in the box: over a page, it goes back to the page. Not before the key
  // comes up: one that comes up there without having gone down looks to the extension like
  // a page that keeps the keys to itself, and it would take them.
  if (!EMBED || !document.hasFocus()) return;
  const back = () => window.top.focus();
  if (byKey) document.addEventListener("keyup", back, { once: true }); else back();
}

// ---------- line by line ----------
function dictGo(i, play = true) {
  dictRate();
  clearTimeout(DICT.timer);
  if (!$("word-pop").hidden) closePopup();             // before moving: it may start the film
  DICT = { i, seen: false, there: false, since: Date.now() };
  $("dict-in").value = "";
  if (CUR === i) renderOverlay(); else setCur(i);
  paintDict();
  dictFocus();                                         // before playing: a page may stop its film on losing it
  if (play) dictPlay();
}
function dictNext() {
  const i = dictFind(DICT.i + 1);
  if (i >= 0) dictGo(i);
  else lineToast(t(LIVE && LIVE.sid === SESSION?.id ? "ts.more_lines_soon" : "ts.last_line"));
}
function dictPrev() {
  const i = dictFind(DICT.i - 1, -1);
  dictGo(i < 0 ? DICT.i : i);
}

// The line again, as many times as it takes. slow: this once.
function dictPlay(slow = false) {
  dictRate();
  if (slow) {
    const rate = V.playbackRate || 1;
    DICT.rate = rate;
    V.playbackRate = DICT.slow = rate > 0.75 ? 0.75 : rate * 0.75;
  }
  clearTimeout(DICT.timer);
  DICT.there = false;
  DICT.since = Date.now();
  V.currentTime = dictFrom();
  V.play();
}
// the speed of before, unless another one was chosen meanwhile
function dictRate() {
  if (!DICT?.rate) return;
  if (V.playbackRate === DICT.slow) V.playbackRate = DICT.rate;
  DICT.rate = 0;
}

// Every time the film says where it is. It says so four times a second: for the end of the
// line that isn't enough, and close to it a timer takes over.
function dictTick() {
  if (!DICT || dictBusy()) return;
  const t = V.currentTime;
  if (dictAway(t)) {
    if (DICT.there || Date.now() - DICT.since > DICT_SEEK) dictMoved();
    return;
  }
  DICT.there = true;
  if (V.paused) return;
  clearTimeout(DICT.timer);
  const left = (dictEnd() - t) / (V.playbackRate || 1);
  if (left <= 0.02) { V.pause(); dictRate(); }
  else if (left < 0.5) DICT.timer = setTimeout(dictTick, left * 1000);
}

// The bar, or the page's own keys: the dictation goes on from there.
function dictMoved() {
  const i = dictLineNow();
  DICT.there = false;
  DICT.since = Date.now();
  if (i >= 0 && i !== DICT.i) dictGo(i, !V.paused);
  else if (i >= 0 && !V.paused) dictPlay();
}

// Play pressed (the space bar, the film's own button) with the line finished: writing, it
// is heard again; with the text on view, the next one.
function dictOnPlay() {
  if (dictBusy()) return;
  const t = V.currentTime;
  if (dictAway(t)) { if (!DICT.there) dictPlay(); }
  else if (t >= dictEnd() - 0.1) { if (DICT.seen) dictNext(); else dictPlay(); }
}

// other lines arrived (a transcription on its way): cur is where the one of now is
function dictLines(cur) {
  const i = cur >= 0 ? cur : dictLineNow();
  if (i < 0) { stopDict(); return cur; }
  DICT.i = i;
  return i;
}

// ---------- what was written ----------
function dictCheck() {
  const wrote = $("dict-in").value.trim();
  if (wrote) dictShow(wrote, Compare.compare(SEGS[DICT.i].text, wrote, SETTINGS?.language || "ca"));
}
// the line on view; without got, because it was asked for: there is nothing to correct
function dictShow(wrote, got = null) {
  Object.assign(DICT, { seen: true, wrote, got });
  renderOverlay();
  paintDict();
  // the word that comes out under the mouse doesn't open by itself
  const r = $("overlay-ca").getBoundingClientRect();
  if (PTR.x > r.left && PTR.x < r.right && PTR.y > r.top && PTR.y < r.bottom) HOVER_MUTE = { x: PTR.x, y: PTR.y };
  dictFocus();
}

// A piece of a text, that begins at `from`, with its words marked: by their colour and,
// with signs, by a drawing after them. Not one letter more: a word's window goes by its text.
const DICT_SIGNS = { missing: "i-plus", wrong: "i-x", near: "i-tilde" };
function dictHtml(piece, from, words, signs) {
  const to = from + piece.length;
  let html = "", at = from;
  words.forEach((w, k) => {
    const a = Math.max(w.from, from), b = Math.min(w.to, to), next = words[k + 1];
    if (w.state === "right" || a >= b) return;
    // one sign for several together: l' + homme, or two characters in a row
    const last = w.to <= to && !(next && next.from === w.to && next.state === w.state);
    html += esc(piece.slice(at - from, a - from)) + `<span class="dict-${w.state}">${esc(piece.slice(a - from, b - from))}`
      + (signs && last ? `<svg class="ic" aria-hidden="true"><use href="#${DICT_SIGNS[w.state]}"/></svg>` : "") + "</span>";
    at = b;
  });
  return html + esc(piece.slice(at - from));
}

// on the line that has just been painted, word by word (renderOverlay)
function dictMarks() {
  if (!DICT?.got) return;
  const ca = $("overlay-ca"), { text } = SEGS[DICT.i];
  let at = 0;
  for (const el of ca.children.length ? ca.children : [ca]) {
    const piece = el === ca ? text : el.textContent, from = text.indexOf(piece, at);
    if (!piece || from < 0) continue;
    at = from + piece.length;
    el.innerHTML = dictHtml(piece, from, DICT.got.words, true);
  }
}

// ---------- the box ----------
function paintDict() {
  const on = !!DICT, seen = on && !!DICT.seen, got = seen ? DICT.got : null;
  if (on) $("player").dataset.dict = seen ? "seen" : "write"; else delete $("player").dataset.dict;
  $("dictation-btn").classList.toggle("on", on);
  $("dictation-btn").setAttribute("aria-checked", on);
  $("nf-dict").setAttribute("aria-pressed", on);
  $("dict-box").hidden = !on;
  if (!on) return;
  $("dict-write").hidden = $("dict-show").hidden = $("dict-skip").hidden = seen;
  $("dict-next").hidden = $("dict-back").hidden = !seen;
  $("dict-in").lang = SETTINGS?.language || "";
  const line = SEGS[DICT.i].text, off = (got?.words || []).filter((w) => /missing|wrong/.test(w.state));
  $("dict-score").textContent = !got ? "" : t("dict.score", got.right, got.words.length) + (got.near ? " · " + t("dict.accents") : "");
  // for whoever hears the screen: what the eyes find over the picture
  $("dict-said").textContent = !seen ? "" : [line, off.length && t("dict.missed", off.map((w) => line.slice(w.from, w.to)).join(", "))].filter(Boolean).join(" ");
  $("dict-wrote").hidden = !seen || !DICT.wrote;
  $("dict-wrote").innerHTML = seen ? `${esc(t("dict.wrote"))} <span>${dictHtml(DICT.wrote, 0, got?.wrote || [], false)}</span>` : "";
  $("dict-card").hidden = !off.length;
  $("dict-card").textContent = t("dict.card", ((SETTINGS?.keymap || DEFAULT_KEYMAP).mine || "").toUpperCase());
  dictGrow();
}
// the box is as tall as what is in it
function dictGrow() {
  const box = $("dict-in");
  $("dict-check").disabled = !box.value.trim();
  box.style.height = "auto";
  if (box.scrollHeight) box.style.height = box.scrollHeight + 2 + "px";
}
const dictFocus = () => $(DICT.seen ? "dict-next" : "dict-in").focus();

// a letter pressed out of the box is for the box: there is nothing else to write in
function dictType(key) {
  const box = $("dict-in");
  box.focus();
  if (key === "Backspace" && box.selectionStart === box.selectionEnd)
    box.setRangeText("", Math.max(0, box.selectionStart - 1), box.selectionEnd, "end");
  else box.setRangeText(key === "Backspace" ? "" : key, box.selectionStart, box.selectionEnd, "end");
  dictGrow();
}

// The keys, before the player's. true: it was for the dictation, whatever it did.
function dictKey(e) {
  if (!DICT || LMNav.keysTarget({ page: PAGE, view: VIEW, blocked: CAPTURING || !!document.querySelector("dialog[open]")
    || !$("conj-view").hidden || !$("help-view").hidden || !$("more-menu").hidden }) !== "player") return false;
  const box = $("dict-in"), inBox = e.target === box;
  // in another field (the card's)
  if (!inBox && (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable)) return false;
  if (inBox && (e.isComposing || e.keyCode === 229)) return true;      // Enter picks a character
  if (e.key === "Escape") {
    if (!$("word-pop").hidden || !$("card-panel").hidden) return false;    // those first
    e.preventDefault();
    stopDict(true);
    return true;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return !DICT.seen;
  const mine = (f) => { e.preventDefault(); f(); return true; };
  if (NF_CAPTURING) return mine(() => {});               // recording for a card: the box isn't even seen
  if (e.key === "Enter") {
    if (DICT.seen && !$("card-panel").hidden) return false;            // it sends the card
    if (e.repeat) return mine(() => {});                 // held down, it would go past what came out
    if (e.target.closest?.("button")) return true;       // it presses that button
    return mine(DICT.seen ? dictNext : dictCheck);
  }
  if (e.key === " " && e.target.closest?.("#dict-box button")) return true;
  if (DICT.seen) {
    // the one that hides the line has nothing to hide here
    const slow = e.key === "ArrowUp" || (KEY2ACTION[e.key.toLowerCase()] === "subs" && !e.shiftKey);
    return slow ? mine(() => dictPlay(true)) : false;
  }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") return mine(() => dictPlay(e.key === "ArrowUp"));
  if (inBox) return true;
  if (e.key === "Dead") { box.focus(); return true; }    // ´, and the letter comes after
  if (e.key === "Backspace" || (e.key.length === 1 && e.key !== " ")) return mine(() => dictType(e.key));
  return false;
}

// Over a page: the keyboard is in the box, inside the overlay, and the page doesn't hear it.
// But a player may take it back (on playing, or with a click on the film): then the keys
// come through the extension, which only sends the ones in `list` (embedKeys). So, while
// writing, all that can be written goes in it. → is somebody writing?
const DICT_LETTERS = [[0x21, 0x7e], [0xa1, 0x17f], [0x400, 0x45f]]       // Latin, with its accents, and Cyrillic
  .flatMap(([a, b]) => Array.from({ length: b - a + 1 }, (_x, i) => String.fromCharCode(a + i)));
function dictKeys(list) {
  if (!DICT) return false;
  list.add("Enter");
  if (DICT.seen) return false;
  for (const k of [...DICT_LETTERS, "Backspace", "Dead"]) list.add(k);
  return true;
}

function initDictation() {
  if (EMBED) $("overlay-sub").append($("dict-box"));     // there is nothing under that picture
  $("dictation-btn").onclick = $("nf-dict").onclick = () => toggleDict();
  $("dict-in").oninput = dictGrow;
  const press = { check: dictCheck, replay: () => dictPlay(), slow: () => dictPlay(true), skip: dictNext, next: dictNext,
    back: dictPrev, show: () => dictShow($("dict-in").value.trim()) };
  // the keyboard goes back to where it was: Enter is for what was written, not for the
  // button just pressed
  for (const [id, f] of Object.entries(press)) $("dict-" + id).onclick = () => { f(); if (DICT) dictFocus(); };
  $("dict-close").onclick = () => stopDict();
}
