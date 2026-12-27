// «Explícamelo»: the AI model the person has set up explains a word in its line
// (app/explain.py). Its box in Settings, and its button in the word popup.
//
// Until it is set up there is no button. Then, one press is one question: nothing is
// asked by itself, and what was answered is kept.
//
// Loaded before app.js; it uses its functions only when run.

// ---------- Settings: who explains ----------
let EXPLAINER = { set: false };          // what is saved, without the key: GET /api/explain
let EXPLAIN_ASK = 0;                     // the last search for models: an older one isn't painted

const explainBy = () => $("set-explain-by").value;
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
    $("set-explain-by").value = r.provider;
    if (r.provider === "claude") $("set-explain-claude").value = r.model;
    else { $("set-explain-url").value = r.url; $("set-explain-model").value = r.model; }
  }
  $("set-explain-key").value = "";
  paintExplain();
}

function paintExplain() {
  const r = EXPLAINER, own = explainBy() === "server", kept = r.set && r.provider === explainBy() && r.key;
  $("set-explain-url-row").hidden = $("set-explain-model-row").hidden = $("set-explain-ollama").hidden = !own;
  $("set-explain-claude-row").hidden = $("set-explain-get").hidden = own;
  $("set-explain-key").placeholder = t(kept ? "set.explain_key_kept" : own ? "set.explain_key_opt" : "set.explain_key_ph");
  $("set-explain-to").textContent = t(own ? "set.explain_to_server" : "set.explain_to_claude");
  $("set-explain-remove").hidden = !r.set;
  explainSays(!r.set ? t("set.explain_off") : r.problem ? t("err.explain_" + r.problem, r.who, r.label)
    : t("set.explain_on", r.who, r.label), !!r.problem);
}

// The models of that address, to choose one. The first is put, if none was written.
async function findExplainModels() {
  const me = ++EXPLAIN_ASK, url = $("set-explain-url").value.trim(), key = $("set-explain-key").value.trim();
  $("set-explain-models").innerHTML = "";
  if (explainBy() !== "server" || !url) return;
  explainSays(t("set.explain_looking"));
  const r = await explainPost("/api/explain/models", { url, key });
  if (me !== EXPLAIN_ASK) return;
  const who = url.replace(/^\w+:\/\//, "").replace(/\/.*/, ""), models = r.models || [];
  if (r.error) {
    explainSays(r.error_key === "err.explain_key" && !key ? t("set.explain_wants_key", who) : errMsg(r), true);
    return;
  }
  $("set-explain-models").innerHTML = models.map((m) => `<option value="${esc(m)}"></option>`).join("");
  if (!$("set-explain-model").value.trim() && models.length) $("set-explain-model").value = models[0];
  explainSays(models.length ? t("set.explain_models", who, models.slice(0, 6).join(", ") + (models.length > 6 ? "…" : ""))
    : t("set.explain_none", who));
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
  const provider = explainBy(), own = provider === "server", key = $("set-explain-key").value.trim();
  const url = own ? $("set-explain-url").value.trim() : "";
  const model = $(own ? "set-explain-model" : "set-explain-claude").value.trim();
  const missing = own ? !url && "set-explain-url" : !key && EXPLAINER.provider !== "claude" && "set-explain-key";
  if (missing) { $(missing).focus(); return; }
  if (!model) return findExplainModels();     // to be seen before it is saved
  explainSays(t("set.explain_checking"));
  await changeExplain("/api/explain", { provider, key, model, url });
}

async function removeExplain() {
  if (await changeExplain("/api/explain/remove", {})) explainSays(t("set.explain_removed"));
}

function initExplain() {
  $("set-explain-by").onchange = () => {
    $("set-explain-key").value = "";     // one's key is never sent to the other
    paintExplain();
    return findExplainModels();
  };
  $("set-explain-url").onchange = findExplainModels;
  $("set-explain-key").onchange = findExplainModels;
  $("set-explain-save").onclick = saveExplain;
  $("set-explain-remove").onclick = removeExplain;
  for (const id of ["set-explain-key", "set-explain-url", "set-explain-model"])
    $(id).onkeydown = (e) => { if (e.key === "Enter") saveExplain(); };
}
