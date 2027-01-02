// «Explícamelo»: the AI model the person has set up explains a word in its line
// (app/explain.py). Its box in Settings, and its button in the word popup.
//
// Until it is set up there is no button. Then, one press is one question: nothing is
// asked by itself, unless one wants it in every card, and what was answered is kept.
//
// Loaded before app.js; it uses its functions only when run.

// ---------- Settings: who explains ----------
let EXPLAINER = { set: false };          // what is saved, without the key: GET /api/explain
let EXPLAIN_FORM = false;                // the whole form is in view: for another AI, or to change the model
let EXPLAIN_ASK = 0;                     // the last search for models: an older one isn't painted

// Gemini is one more address of the server's kind: with its own name, nobody has to know it
const GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai";
const explainBy = () => $("set-explain-by").value;
const explainSaved = () => EXPLAINER.set && (EXPLAINER.url === GEMINI ? "gemini" : EXPLAINER.provider);
const explainUrl = () => explainBy() === "gemini" ? GEMINI : $("set-explain-url").value.trim();
// the newest of the light ones: they have a free plan and answer fast
const geminiModel = (models) => models.filter((m) => /^gemini-[\d.]+-flash-lite$/.test(m))
  .sort((a, b) => a.localeCompare(b, "en", { numeric: true })).pop() || "";
const explainPost = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) })
  .catch(() => ({ error: "net", error_key: "err.net" }));

function explainSays(text, bad = false) {
  $("set-explain-status").textContent = text;
  $("set-explain-status").classList.toggle("err", bad);
}

async function refreshExplain() {
  try { fillExplain(await api("/api/explain")); } catch { /* noop */ }
}

// the form as it was saved
function fillExplain(r) {
  EXPLAINER = r;
  if (r.set) {
    $("set-explain-by").value = explainSaved();
    if (r.provider === "claude") $("set-explain-claude").value = r.model;
    else $("set-explain-model").value = r.model;
    if (explainBy() === "server") $("set-explain-url").value = r.url;
  }
  $("set-explain-key").value = "";
  // Gemini's has its own window (keys.js): here, only what somebody wants to change
  $("set-explain-form").hidden = !EXPLAIN_FORM;
  paintExplain();
}

function showExplainForm(by) {
  EXPLAIN_FORM = true;
  $("set-explain-form").hidden = false;
  if (by && !EXPLAINER.set) $("set-explain-by").value = by;
  paintExplain();
  $("set-explain-by").focus();
}

// Gemini's key, from its window: the model is put by itself. "", or what went wrong
async function saveGemini(key) {
  const r = await explainPost("/api/explain/models", { url: GEMINI, key });
  if (r.error) return errMsg(r);
  const model = geminiModel(r.models || []);
  if (!model) return t("set.explain_none", "Gemini");
  const saved = await explainPost("/api/explain", { provider: "server", key, model, url: GEMINI });
  if (saved.error) return errMsg(saved);
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];      // they came without the button
  fillExplain(saved);
  return "";
}

function paintExplain() {
  const r = EXPLAINER, by = explainBy(), kept = explainSaved() === by && r.key;
  $("set-explain-url-row").hidden = $("set-explain-ollama").hidden = by !== "server";
  $("set-explain-claude-row").hidden = $("set-explain-get").hidden = by !== "claude";
  $("set-explain-model-row").hidden = by === "claude";
  $("set-explain-google").hidden = by !== "gemini";
  $("set-explain-model").placeholder = explainHint();
  $("set-explain-key").placeholder = t(kept ? "set.explain_key_kept"
    : { gemini: "set.explain_key_google", server: "set.explain_key_opt" }[by] || "set.explain_key_ph");
  $("set-explain-to").textContent = t("set.explain_to_" + by);
  $("set-explain-remove").hidden = !r.set;
  $("set-explain-pick").hidden = r.set || EXPLAIN_FORM;
  $("set-explain-change").hidden = !r.set || EXPLAIN_FORM;
  $("set-explain-save").hidden = !EXPLAIN_FORM;
  $("set-explain-cards-row").hidden = $("set-explain-cards-note").hidden = !r.set;
  $("set-explain-cards").checked = !!SETTINGS?.explain_cards;
  explainSays(!r.set ? t("set.explain_off") : r.problem ? t("err.explain_" + r.problem, r.who, r.label)
    : t("set.explain_on", r.who, r.label), !!r.problem);
}

// The models of that address, to choose one. If there is only one, it is put; so is one of
// Google's, whose list is long.
async function findExplainModels() {
  const me = ++EXPLAIN_ASK, by = explainBy(), url = explainUrl(), key = $("set-explain-key").value.trim();
  $("set-explain-models").innerHTML = "";
  if (by === "claude" || !url || (by === "gemini" && !key && explainSaved() !== by)) return;
  explainSays(t("set.explain_looking"));
  const r = await explainPost("/api/explain/models", { url, key });
  if (me !== EXPLAIN_ASK) return;
  const who = by === "gemini" ? "Gemini" : url.replace(/^\w+:\/\//, "").replace(/\/.*/, ""), models = r.models || [];
  if (r.error) {
    explainSays(r.error_key === "err.explain_key" && !key ? t("set.explain_wants_key", who) : errMsg(r), true);
    return;
  }
  $("set-explain-models").innerHTML = models.map((m) => `<option value="${esc(m)}"></option>`).join("");
  if (!explainModel()) $("set-explain-model").value = models.length === 1 ? models[0] : by === "gemini" ? geminiModel(models) : "";
  explainSays(models.length ? t(explainModel() ? "set.explain_models" : "set.explain_choose", who, models.slice(0, 6).join(", ") + (models.length > 6 ? "…" : ""))
    : t("set.explain_none", who));
}

// Suggestions are only those like what is written: while one is in the box what it had goes
// behind, to see them all, and it comes back if nothing else is put.
let EXPLAIN_HAD = "";

// what the empty box says
const explainHint = () => explainBy() === "gemini" ? t("set.explain_model_auto") : "";
const explainModel = () => $("set-explain-model").value.trim() || EXPLAIN_HAD;

function openExplainModels() {
  const box = $("set-explain-model");
  EXPLAIN_HAD = explainModel();
  box.placeholder = EXPLAIN_HAD || explainHint();
  box.value = "";
}

function closeExplainModels() {
  const box = $("set-explain-model");
  box.value = explainModel();
  EXPLAIN_HAD = "";
  box.placeholder = explainHint();
}

async function changeExplain(path, body) {
  const buttons = [$("set-explain-save"), $("set-explain-remove")];
  EXPLAIN_ASK++;
  for (const b of buttons) b.disabled = true;
  const r = await explainPost(path, body);
  for (const b of buttons) b.disabled = false;
  if (r.error) { explainSays(errMsg(r), true); return false; }
  // the words already looked up came without the button, or with it
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  fillExplain(r);
  return true;
}

async function saveExplain() {
  const by = explainBy(), claude = by === "claude", key = $("set-explain-key").value.trim();
  const url = claude ? "" : explainUrl(), model = () => claude ? $("set-explain-claude").value : explainModel();
  const missing = by === "server" ? !url && "set-explain-url" : !key && explainSaved() !== by && "set-explain-key";
  if (missing) { $(missing).focus(); return; }
  if (!claude && !model()) {
    await findExplainModels();
    if (by !== "gemini" || !model()) return;         // another's is to be seen before it is saved
  }
  explainSays(t("set.explain_checking"));
  await changeExplain("/api/explain", { provider: claude ? by : "server", key, model: model(), url });
}

async function removeExplain() {
  if (await changeExplain("/api/explain/remove", {})) explainSays(t("set.explain_removed"));
}

// ---------- the word popup ----------
// What was asked of a word stays with what was looked up of it (POP.lookup.why):
// opening it again, or pressing while it thinks, isn't another question.

function paintWhy() {
  const r = POP?.lookup, why = r?.why, open = !!(why && POP.why), notes = $("c-notes");
  $("wp-why-bar").hidden = r?.explain !== true;
  $("wp-why").setAttribute("aria-expanded", String(open));
  $("wp-why-label").textContent = t(open ? "wp.why_hide" : "wp.why");
  $("wp-why-text").hidden = !open;
  $("wp-why-text").dataset.st = open ? why.st : "";
  $("wp-why-text").textContent = !open ? "" : why.st === "wait" ? t("wp.why_wait") : why.text;
  const said = open && why.st === "ok", editing = !$("card-panel").hidden;
  $("wp-why-note").hidden = !(said && editing && !notes.value.includes(why.text));
  $("wp-why-kept").hidden = !(said && !editing && why.kept);
}

// The button is always in view, and the text opens over it. In a low window that is
// out of sight: it is scrolled to, its beginning first
function seeWhy() {
  const body = $("wp-body"), at = (el) => el.getBoundingClientRect(), text = at($("wp-why-text"));
  const last = ["wp-why-note", "wp-why-kept"].map($).find((el) => !el.hidden);
  const over = text.top - at(body).top, under = (last ? at(last) : text).bottom - at($("wp-why-bar")).top;
  if (over < 0 || under > 0) body.scrollTop += Math.min(over, under > 0 ? under : over);
}

function showWhy() {
  if (POP?.anchor) positionPopup(POP.anchor);
  seeWhy();
}

async function pressWhy() {
  const pop = POP, r = pop?.lookup;
  if (!r) return;
  // it stays until it is closed: by leaving with the mouse, what is being read was lost
  RESUME = false; PINNED = true; clearTimeout(CLOSE_TIMER);
  const failed = r.why?.st === "err";      // pressing again tries again
  pop.why = !pop.why || failed;
  const ask = pop.why && (!r.why || failed), body = $("wp-body");
  if (ask) r.why = { st: "wait", text: "" };
  if (pop.why) pop.whyFrom ??= body.scrollTop;
  paintWhy();
  if (pop.why) showWhy();
  else { body.scrollTop = pop.whyFrom; pop.whyFrom = null; }      // as it was before
  if (!ask) return;
  const got = await explainPost("/api/explain/word", { selection: popCard()[0], session_id: SESSION.id,
    segment_index: pop.segIndex, seg_start: SEGS[pop.segIndex].start });
  r.why = got.error ? { st: "err", text: errMsg(got) } : { st: "ok", text: got.text, kept: got.kept !== false };
  if (POP?.lookup !== r) return;           // another word by now: it is there on coming back
  if (!got.error && !$("card-panel").hidden) noteWhy();
  paintWhy();
  if (POP.why) showWhy();
}

function noteWhy() {
  const text = POP?.lookup?.why?.text;
  if (!text) return;
  intoNotes(text);
  paintWhy();
}

function intoNotes(text) {
  const notes = $("c-notes");
  if (!notes.value.includes(text)) notes.value = [notes.value.trim(), text].filter(Boolean).join("\n");
}

// ---------- an explanation in every card ----------
// With it on (Settings), the server says of which card to ask. The card doesn't wait: it is
// already made, and the server puts in it what the AI says.
let EDIT_WHY = null;                     // the question of the open editor: {sid, i, start, word, noted}

const unexplained = (word, why) => toast(t("ts.card_unexplained", word, why), "err", null, 6000);

async function explainCard({ sid, i, start, word }) {
  const r = await explainPost("/api/explain/word", { selection: word, session_id: sid, segment_index: i, seg_start: start });
  if (r.error) unexplained(word, errMsg(r));
  return r;
}

async function explainMade(card) {
  const r = await explainCard(card);
  if (r.kept === false) unexplained(card.word, t("ts.card_not_kept"));
}

// In the editor it goes to the notes, to be read and changed before sending
function explainEditor(card) {
  EDIT_WHY = card;
  if (card) card.noted = explainCard(card).then((r) => {
    if (r.error) return true;                                       // already said
    if (EDIT_WHY !== card || $("card-panel").hidden) return false;  // sent, or closed
    intoNotes(r.text);
    return true;
  });
}

// The editor was sent before the answer came, which may have found no card yet. What was
// said is kept: this isn't another question.
async function explainSent(card) {
  if (card && !await card.noted) explainMade(card);
}

function initExplain() {
  $("wp-why").onclick = pressWhy;
  $("wp-why-note").onclick = noteWhy;
  $("set-explain-by").onchange = () => {
    $("set-explain-key").value = "";     // one's key is never sent to the other, nor its model
    $("set-explain-model").value = explainSaved() === explainBy() ? EXPLAINER.model : "";
    paintExplain();
    return findExplainModels();
  };
  $("set-explain-url").onchange = findExplainModels;
  $("set-explain-key").onchange = findExplainModels;
  $("set-explain-model").onfocus = openExplainModels;
  $("set-explain-model").onblur = closeExplainModels;
  $("set-explain-save").onclick = saveExplain;
  $("set-explain-other").onclick = () => showExplainForm("claude");
  $("set-explain-change").onclick = () => showExplainForm();
  $("set-explain-remove").onclick = removeExplain;
  $("set-explain-cards").onchange = () => saveSettings({ explain_cards: $("set-explain-cards").checked });
  for (const id of ["set-explain-key", "set-explain-url", "set-explain-model"])
    $(id).onkeydown = (e) => { if (e.key === "Enter") saveExplain(); };
}
