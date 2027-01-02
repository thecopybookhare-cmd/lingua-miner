// The two keys that make the app better, DeepL's and Gemini's, put in with drawings: open
// their page, copy the key, paste it here. One window with the three steps in view, opened
// from the setup guide, from Tutorials and from Settings.
//
// Loaded before app.js; it uses its functions only when run.

const KEYS = {
  deepl: { page: "https://www.deepl.com/en/developers", mine: "https://www.deepl.com/your-account/keys",
    on: () => DEEPL.set, save: (key) => changeDeepl("/api/deepl", { key }) },
  gemini: { page: "https://aistudio.google.com/apikey", mine: "",
    on: () => EXPLAINER.set, save: (key) => saveGemini(key) },
};
let KEY_OPEN = null;                     // which one is being put in

// ---------- the drawings ----------
// The same little windows as the setup guide (guide.js). What the buttons of those pages say
// stays in English, as they are seen there.
const keyLine = () => `<div class="gd-row key-line"><code>••••••••••••</code><span class="gd-btn gd-hit">${icon("copy")}</span></div>`;
const KEY_PICS = {
  deepl: [
    () => gdWin("deepl.com", `<b>DeepL API</b><span class="gd-btn gd-hit">Get a free API key</span>`),
    () => gdWin("deepl.com", `<div class="gd-menu"><span class="gd-hit">API Keys &amp; Limits</span></div>${keyLine()}`)],
  gemini: [
    () => gdWin("aistudio.google.com", `<div class="key-do">${icon("check")}<span>${esc(t("keys.pic_account"))}</span></div>
      <div class="key-do">${icon("check")}<span>${esc(t("keys.pic_accept"))}</span></div>`),
    () => gdWin("aistudio.google.com", `<b>API keys</b>${keyLine()}`)],
};

// What one gets: the word window as it is with that key
const KEY_GAIN = {
  deepl: () => `<div class="key-gain"><small>${esc(t("keys.eg"))}</small><p>${esc(t("gd.scene_a"))} <mark>${esc(t("gd.scene_word"))}</mark> ${esc(t("gd.scene_b"))}</p>
    <div class="gd-pop"><b>${esc(t("gd.scene_word"))}</b><span>${esc(t("keys.eg_tr"))} <small class="gd-hit">DeepL</small></span></div></div>`,
  gemini: () => `<div class="key-gain"><small>${esc(t("keys.eg"))}</small><p>${esc(t("gd.scene_a"))} <mark>${esc(t("gd.scene_word"))}</mark> ${esc(t("gd.scene_b"))}</p>
    <div class="gd-pop"><b>${esc(t("gd.scene_word"))}</b><span>${esc(t("keys.eg_why"))}</span><span class="gd-btn gd-hit">${esc(t("wp.why"))}</span></div></div>`,
};

// ---------- the two of them, side by side ----------
// In Tutorials: what each one gives, and its button or that it is there already
const keyCards = () => Object.keys(KEYS).map((id) => `<div class="key-card"><div class="key-pic" aria-hidden="true">${KEY_GAIN[id]()}</div>
  <h4>${esc(t(`keys.${id}_t`))}</h4><p class="dim">${esc(t(`keys.${id}_d`))}</p>${KEYS[id].on()
    ? `<p class="key-on">${icon("check")}<b>${esc(t("keys.on"))}</b> <a href="#ajustes/${id === "deepl" ? "deepl" : "explain"}">${esc(t("keys.see"))}</a></p>`
    : `<button type="button" class="primary" data-keys="${id}">${esc(t("keys.go"))}</button>`}</div>`).join("");

// The same as two choices, for the setup guide
const keyChoices = () => Object.keys(KEYS).map((id) => `<button type="button" class="gd-choice" data-keys="${id}"><b>${esc(t(`keys.${id}_t`))}</b><small>${
  esc(t(KEYS[id].on() ? "keys.on" : `keys.${id}_d`))}</small></button>`).join("");

function paintKeyCards() {
  gdSet("tut-next-cards", "innerHTML", keyCards());
  if (GUIDE.st) gdSet("tut-ready", "innerHTML", needsHtml(true));      // and its tick in the list
}

// What is there already: asked on coming to a page that shows it. DeepL's goes through the
// internet (how much is used): nothing else waits for it
const refreshKeys = () => Promise.all([refreshDeepl(), refreshExplain()].map((asked) => asked.then(paintKeyCards)));

// ---------- the window ----------
function openKeys(id) {
  KEY_OPEN = id;
  const k = KEYS[id], step = (n, pic, act) => `<li><div class="key-pic"${n < 3 ? ' aria-hidden="true"' : ""}>${pic}</div>
    <h3><span class="key-n">${n}</span>${esc(t(`keys.s${n}`))}</h3><p>${esc(t(n < 3 ? `keys.${id}_${n}` : "keys.what"))}</p>${act}</li>`;
  const link = (url, label, cls = "") => `<a class="${cls || "gd-link"}" href="${url}" target="_blank" rel="noopener">${esc(label)}</a>`;
  $("keys-title").textContent = t(`keys.${id}_t`);
  $("keys-lead").textContent = t(`keys.${id}_lead`);
  $("keys-steps").innerHTML = step(1, KEY_PICS[id][0](), link(k.page, t(`keys.${id}_open`), "btn-link"))
    + step(2, KEY_PICS[id][1](), k.mine ? link(k.mine, t("keys.mine")) : "")
    + step(3, gdWin("LinguaMiner", `<form id="keys-form"><label for="keys-in">${esc(t("keys.yours"))}</label>
        <input id="keys-in" type="password" autocomplete="off" spellcheck="false" placeholder="${esc(t("keys.paste"))}">
        <button id="keys-save" class="primary">${esc(t("keys.save"))}</button></form>`), '<p id="keys-state" role="status"></p>');
  $("keys-sent").textContent = t(`keys.${id}_sent`);
  keysShow(false);
  $("keys-view").hidden = false;
  $("keys-title").focus();
}

// the steps, or that it is there
function keysShow(done) {
  for (const id of ["keys-lead", "keys-steps", "keys-sent"]) $(id).hidden = done;
  $("keys-done").hidden = !done;
}

function closeKeys() {
  KEY_OPEN = null;
  $("keys-view").hidden = true;
  $("keys-steps").innerHTML = "";        // and with them, what was pasted
}

function keysSays(text, bad = false) {
  $("keys-state").textContent = text;
  $("keys-state").classList.toggle("err", bad);
}

async function saveKey() {
  const id = KEY_OPEN, key = $("keys-in").value.trim();
  if (!key) { $("keys-in").focus(); return; }
  if ($("keys-save").disabled) return;   // it is being checked
  $("keys-save").disabled = true;
  keysSays(t("set.deepl_checking"));
  const bad = await KEYS[id].save(key);
  if (!bad) {
    paintKeyCards();
    if (GUIDE.open || !$("guide").hidden) renderGuide();
  }
  if (KEY_OPEN !== id) return;           // closed meanwhile
  $("keys-save").disabled = false;
  if (bad) { keysSays(bad, true); return; }
  const other = Object.keys(KEYS).find((k) => k !== id && !KEYS[k].on());
  $("keys-done").innerHTML = `<div class="key-pic" aria-hidden="true">${KEY_GAIN[id]()}</div><h3 tabindex="-1">${icon("check")}${esc(t(`keys.${id}_ok`))}</h3>
    <p>${esc(t(`keys.${id}_ok_p`))}</p><div class="key-end">${other ? `<button type="button" data-keys="${other}">${esc(t(`keys.also_${other}`))}</button>` : ""
    }<button type="button" class="primary" data-keys="">${esc(t("keys.done"))}</button></div>`;
  keysShow(true);
  $("keys-title").focus();
}

function initKeys() {
  document.addEventListener("click", (e) => {
    const el = e.target.closest?.("[data-keys]");
    if (el) { if (el.dataset.keys) openKeys(el.dataset.keys); else closeKeys(); }
    if (e.target === $("keys-view")) closeKeys();
  });
  $("keys-close").onclick = closeKeys;
  // in the field too, where the page's own Escape doesn't reach
  $("keys-view").addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); closeKeys(); } });
  $("keys-steps").addEventListener("submit", (e) => { e.preventDefault(); saveKey(); });
  // pasted whole: there is nothing else to press
  $("keys-steps").addEventListener("paste", (e) => { if (e.target.id === "keys-in") setTimeout(saveKey); });
  // back from copying it: the cursor is where it goes
  window.addEventListener("focus", () => { if (KEY_OPEN && !$("keys-steps").hidden && !$("keys-in").value) $("keys-in").focus(); });
}
