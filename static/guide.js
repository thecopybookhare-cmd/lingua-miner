// The setup guide: one step per screen, with a drawing of where to click. Each
// step ticks itself with what the server sees, and none blocks the way to the
// next. It uses app.js's helpers, which loads afterwards.

const ANKICONNECT = "2055492159";
const ASB_STORE = "https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab";

const GUIDE = {
  open: false,         // opened by the person (else auto on 1st run)
  away: false,         // went to add their video: guide waits for it
  step: null,
  where: null,         // "own" | "netflix"
  seen: false,         // already past "What each piece does"
  busy: false,         // downloading language
  job: null,           // the last download that was followed
  st: null,            // /api/setup-status
  nf: null,            // /api/netflix/guide
  timer: null,
};

// Anki, at the end: installing it is twenty steps, and the first card can wait
// in the queue. First you see what the app is for.
function guideSteps(where = GUIDE.where) {
  return ["how", "lang", "where", ...(where === "netflix" ? ["asb", "ext"] : []), "first", "anki"];
}

const langReady = (st = GUIDE.st) => {
  const c = st?.checks || {};
  return !!(c.translator && c.dictionary && c.forms && c.spacy);
};

function guideDone(step) {
  switch (step) {
    case "how": return GUIDE.seen || langReady();      // whoever got the language already came here
    case "lang": return langReady();
    case "anki": return !!GUIDE.st?.checks.anki;
    case "where": return !!GUIDE.where;
    case "asb": return !!GUIDE.nf?.asb;
    case "ext": return !!GUIDE.nf?.ext;
    default: return !!GUIDE.st?.has_cards;
  }
}

// Is everything there? asbplayer and the extension are only known while an
// episode is open: with episodes in the library, it has worked already.
const guideFinished = () => guideSteps().every((s) =>
  guideDone(s) || (["asb", "ext"].includes(s) && GUIDE.nf?.episodes > 0));

// ---------- the drawings ----------
// Little windows with the bare minimum: what has to be clicked has the violet
// border. They are aria-hidden: the text next to them says the same.
const gdWin = (title, body) =>
  `<div class="gd-win"><div class="gd-bar"><i></i><i></i><i></i><span>${esc(title)}</span></div><div class="gd-in">${body}</div></div>`;
const gdPiece = (ic, name, what) =>
  `<div class="gd-piece">${ic}<b>${esc(name)}</b><small>${esc(what)}</small></div>`;
const gdArrow = `<span class="gd-arrow">${icon("chevron-r")}</span>`;

const GUIDE_PICS = {
  how: () => `<div class="gd-flow">${gdPiece(icon("tv"), t("gd.pic_video"), t("gd.pic_video_d"))}${gdArrow}${
    gdPiece('<img src="/icons/icon-192.png" alt="" width="28" height="28">', "LinguaMiner", t("gd.pic_app_d"))}${gdArrow}${
    gdPiece(icon("words"), "Anki", t("gd.pic_anki_d"))}</div>`,
  lang: () => `<div class="gd-flow">${gdPiece(icon("words"), t("gd.pic_dict"), t("gd.pic_dict_d"))}${
    gdPiece(icon("speech"), t("gd.pic_tr"), t("gd.pic_tr_d"))}${
    gdPiece(icon("volume"), t("gd.pic_voice"), t("gd.pic_voice_d"))}</div>`,
  anki: () => gdWin("Anki", `<div class="gd-menu"><span class="gd-hit">${esc(t("gd.anki_menu"))}</span></div>
    <div class="gd-dialog"><small>${esc(t("gd.anki_code"))}</small><code class="gd-field">${ANKICONNECT}</code><span class="gd-btn gd-hit">OK</span></div>`),
  where: () => `<div class="gd-flow">${gdPiece(icon("folder"), t("gd.pic_file"), "mp4, mkv, mp3")}${
    gdPiece(icon("link"), "YouTube", t("gd.pic_link_d"))}${gdPiece(icon("tv"), t("gd.where_netflix"), t("gd.pic_nf_d"))}</div>`,
  asb: () => `<div class="gd-chrome"><span>netflix.com</span><span class="gd-hit">${icon("puzzle")}</span></div>` +
    gdWin("asbplayer", `<div class="gd-tabs"><span>Anki</span><span>${esc(t("gd.asb_mining"))}</span><span class="on">${esc(t("gd.asb_misc"))}</span></div>
    <span class="gd-btn gd-hit">${esc(t("gd.asb_import"))}</span><span class="gd-btn">${esc(t("gd.asb_export"))}</span>`),
  ext: () => (GUIDE.nf?.ext_store_url
    ? gdWin("Chrome Web Store", `<div class="gd-row"><b>LinguaMiner</b><span class="gd-btn gd-hit">${esc(t("gd.ext_add"))}</span></div>`)
    : gdWin("chrome://extensions", `<div class="gd-row"><span>${esc(t("gd.ext_dev"))}</span><span class="gd-switch gd-hit"></span></div>
      <span class="gd-btn gd-hit">${esc(t("gd.ext_load"))}</span>`)),
  first: () => `<div class="gd-scene"><div class="gd-pop"><b>${esc(t("gd.scene_word"))}</b><small>${esc(t("gd.scene_means"))}</small></div>
    <p>${esc(t("gd.scene_a"))} <mark>${esc(t("gd.scene_word"))}</mark> ${esc(t("gd.scene_b"))}</p><kbd>${esc(guideKey())}</kbd></div>`,
};

const guideKey = () => (SETTINGS?.keymap?.mine || "q").toUpperCase();

// ---------- what needs doing ----------
const gdBtn = (act, label, cls = "") =>
  `<button type="button" class="${cls || "small"}" data-gd="${act}">${esc(label)}</button>`;
// with `chrome`, the page opens in Chrome (openInChrome, in app.js): extensions
// can't be installed in Safari
const gdLink = (url, label, chrome = "") =>
  `<a class="gd-link" href="${esc(url)}" target="_blank" rel="noopener"${chrome ? ` data-chrome="${chrome}"` : ""}>${esc(label)}</a>`;
const gdList = (...items) => `<ol class="gd-list">${items.map((i) => `<li>${i}</li>`).join("")}</ol>`;

// Catalan came preselected, and anyone pressing "Download" without looking got
// the wrong language: until one is chosen, none is selected.
const langChosen = () => !!SETTINGS?.language_chosen || langReady() || GUIDE.busy;
const langOptions = () => (langChosen() ? $("set-language").innerHTML
  : `<option value="" selected disabled>${esc(t("gd.lang_pick"))}</option>` +
    $("set-language").innerHTML.replace(/ selected(="")?/g, ""));

// With the store extension, Disney+ wouldn't work: that one only asks for Netflix.
const siteButtons = (cls = "") => gdBtn("netflix", t("nfp.open"), cls) +
  (GUIDE.nf?.ext_store_url ? "" : " " + gdBtn("disney", t("nfp.open_disney"), cls));

// The last step always offers something to press: the sample where there is one,
// and a video of your own in every language.
function firstButtons() {
  if (GUIDE.where === "netflix") return siteButtons("primary");
  if (!langReady() && !GUIDE.busy)
    return `<button type="button" class="primary" data-gd="go" data-to="lang">${esc(t("gd.first_lang"))}</button>`;
  const sample = SETTINGS?.has_sample;
  return (!sample ? "" : langReady() ? gdBtn("sample", t("sample.try"), "primary")
    : `<button type="button" class="primary" disabled>${esc(t("gd.first_busy"))}</button>`)
    + gdBtn("link", t("gd.first_link"), sample ? "gd-other" : "primary");
}

const GUIDE_BODY = {
  how: () => "",
  lang: () => `<select data-gd="lang" aria-label="${esc(t("gd.lang_t"))}"${GUIDE.busy ? " disabled" : ""}>${langOptions()}</select>${
    langReady() ? "" : `<button type="button" class="primary" data-gd="download"${GUIDE.busy || !langChosen() ? " disabled" : ""}>${icon("download")}<span>${
      esc(t(GUIDE.busy ? "gd.lang_busy" : "gd.lang_get"))}</span></button><p class="dim">${esc(t("gd.lang_size"))}</p>`}`,
  anki: () => gdList(
    `${esc(t("gd.anki_1"))} ${gdLink("https://apps.ankiweb.net", t("gd.anki_get"))}`,
    `${esc(t("gd.anki_2"))} <code>${ANKICONNECT}</code> ${gdBtn("copy-code", t("set.asb_copy"))}`,
    esc(t("gd.anki_3"))),
  where: () => ["own", "netflix"].map((w) =>
    `<button type="button" class="gd-choice" data-gd="where" data-v="${w}" aria-pressed="${GUIDE.where === w}"><b>${
      esc(t(`gd.where_${w}`))}</b><small>${esc(t(`gd.where_${w}_d`))}</small></button>`).join(""),
  asb: () => gdList(
    `${esc(t("gd.asb_1"))} ${gdLink(ASB_STORE, t("nfg.store"), "asbplayer")} ${esc(t("gd.asb_tab"))}`,
    `${esc(t("gd.asb_2"))} ${gdBtn("settings", t("nfg.settings_btn"))}`,
    esc(t("gd.asb_3"))) + `<p class="dim">${esc(t("gd.asb_own"))}</p>`,
  ext: () => (GUIDE.nf?.ext_store_url
    ? gdList(`${esc(t("gd.ext_s1"))} ${gdLink(GUIDE.nf.ext_store_url, t("nfg.store"), "extension")}`,
      `${esc(t("gd.ext_open"))} ${siteButtons()}`) + `<p class="dim">${esc(t("gd.ext_disney"))}</p>`
    : gdList(`${esc(t("gd.ext_1"))} <code>chrome://extensions</code> ${gdBtn("copy-ext", t("set.asb_copy"))}`,
      esc(t("gd.ext_2")),
      `${esc(t("gd.ext_3"))} ${gdBtn("reveal", t("nfg.reveal"))}`,
      `${esc(t("gd.ext_open"))} ${siteButtons()}`)),
  first: () => gdList(...(GUIDE.where === "netflix" ? [esc(t("gd.first_nf", activeLangName()))] : []),
    esc(t("gd.first_1")), esc(t("gd.first_2")), esc(t("gd.first_3", guideKey()))) + firstButtons(),
};

const GUIDE_STATE = {          // [while missing, when it's there]
  lang: ["", "gd.lang_ok"], anki: ["gd.anki_wait", "gd.anki_ok"],
  asb: ["gd.asb_wait", "gd.asb_ok"], ext: ["gd.ext_wait", "gd.ext_ok"],
};
// the ones that tick themselves: while missing, ask again
const GUIDE_WAITS = ["lang", "anki", "asb", "ext", "first"];

// ---------- painting ----------
// The state arrives every 2.5 s: only what changed is changed, so as not to take
// focus from someone choosing the language or reading with a screen reader. It
// compares with what was last written, not with the page: the browser returns
// <use></use> where <use/> was written, and it always looked different.
const GD_SHOWN = new Map();
function gdSet(id, prop, value) {
  if (GD_SHOWN.get(id) === value) return;
  GD_SHOWN.set(id, value);
  $(id)[prop] = value;
}

function renderGuide() {
  const steps = guideSteps();
  if (!steps.includes(GUIDE.step)) GUIDE.step = steps.find((s) => !guideDone(s)) || "anki";
  const s = GUIDE.step, done = guideDone(s);
  gdSet("gd-nav", "innerHTML", steps.map((k) =>
    `<li><button type="button" class="${guideDone(k) ? "done" : ""}" data-gd="go" data-to="${k}"${k === s ? ' aria-current="step"' : ""}>` +
    `<span class="nfg-mark" aria-hidden="true">${guideDone(k) ? icon("check") : ""}</span>${esc(t(`gd.${k}_n`))}</button></li>`).join(""));
  gdSet("gd-pic", "innerHTML", GUIDE_PICS[s]());
  gdSet("gd-title", "textContent", t(`gd.${s}_t`));
  gdSet("gd-lead", "textContent", t(`gd.${s}_p`));
  gdSet("gd-body", "innerHTML", GUIDE_BODY[s]());
  const key = GUIDE_STATE[s]?.[done ? 1 : 0];
  gdSet("gd-state", "textContent", key ? t(key) : "");
  $("gd-state").classList.toggle("ok", done);
  $("gd-back").hidden = s === "how";
  // asbplayer and the extension aren't ticked until an episode is opened: to those
  // who had installed them, "Continue without this" said they'd left something out
  const last = s === steps.at(-1), ext = s === "asb" || s === "ext";
  const free = s === "how" || s === "where" || ext || (s === "lang" && GUIDE.busy);
  gdSet("gd-next", "textContent", t(last ? "gd.close" : done || free ? "gd.next" : "gd.skip"));
  // a single filled button: the one that's next
  $("gd-next").classList.toggle("primary", done || s === "how" || ext);
}

function guideGo(step) {
  if (GUIDE.step === "how" && step !== "how") GUIDE.seen = true;
  GUIDE.step = step;
  renderGuide();
  $("gd-title").focus();                  // the new step is read from the title
  if (GUIDE_WAITS.includes(step)) refreshOnboarding();
}

// `alone`: without the library underneath (it's empty, or the person opened it)
function guideShow(on, alone = on) {
  $("guide").hidden = !on;
  if (alone) $("app").dataset.guide = "on"; else delete $("app").dataset.guide;
  if (on && !GUIDE.timer) GUIDE.timer = setInterval(guidePoll, 2500);
  if (!on) { clearInterval(GUIDE.timer); GUIDE.timer = null; }
}

function guidePoll() {
  if (document.hidden || PAGE !== "biblioteca" || VIEW !== "list") return;
  if (GUIDE_WAITS.includes(GUIDE.step) && !guideDone(GUIDE.step)) refreshOnboarding();
}

// Where they left off: saved with no notices and without repainting Settings
function guideSave(partial) {
  if (!SETTINGS) return;
  Object.assign(SETTINGS, partial);
  api("/api/settings", { method: "POST", body: JSON.stringify(partial) }).catch(() => {});
}

// With the freshly arrived state. Is it time for the guide? It comes up by itself
// the first time and stays until finished or closed: before, it vanished with the
// first video, and whoever didn't have Anki yet was left with a list of technical
// pieces. It never appears to someone already using the app, unless they open it
// from Tutorials.
async function syncGuide(st) {
  const before = GUIDE.st;
  GUIDE.st = st;
  if (before && before.checks.anki !== st.checks.anki) refreshAnki();    // the sidebar, too
  GUIDE.where ??= SETTINGS?.guide_where || null;
  if (st.has_sessions) GUIDE.away = false;
  const fresh = !st.has_sessions && !(st.has_cards && langReady());
  if (ONB_DISMISSED || GUIDE.away || !(GUIDE.open || fresh || SETTINGS?.guide === "on")) {
    guideShow(false);
    return false;
  }
  if (GUIDE.where === "netflix") GUIDE.nf = await api("/api/netflix/guide").catch(() => GUIDE.nf);
  if (fresh && !SETTINGS?.guide) guideSave({ guide: "on" });
  // they return with their first card made: to what's missing
  if (GUIDE.step === "first" && before && !before.has_cards && st.has_cards) GUIDE.step = null;
  if (!GUIDE.open && !fresh && GUIDE.step === null && guideFinished()) {
    guideSave({ guide: "done" });
    guideShow(false);
    return false;
  }
  guideShow(true, GUIDE.open || !st.has_sessions);
  renderGuide();
  return true;
}

// Closed: if there are videos, it doesn't come back by itself
function closeGuide() {
  GUIDE.open = false;
  if (GUIDE.st?.has_sessions && SETTINGS?.guide === "on") guideSave({ guide: "done" });
  guideShow(false);
}

async function openGuide(step = null) {
  GUIDE.open = true;
  GUIDE.away = false;
  GUIDE.step = step;
  ONB_DISMISSED = false;
  if (inSession()) closeSession({ fromHistory: true });
  showPage("biblioteca", { push: true });
  await refreshOnboarding();
}

async function openSite(site) {
  const r = await api("/api/netflix/open", { method: "POST", body: JSON.stringify({ site }) }).catch(() => null);
  if (!r || r.error) toast(errMsg(r), "err");
}

const GUIDE_DO = {
  go: (el) => guideGo(el.dataset.to),
  where: (el) => {
    GUIDE.where = el.dataset.v;
    guideSave({ guide_where: GUIDE.where });
    const s = guideSteps();
    guideGo(s[s.indexOf("where") + 1]);
  },
  download: () => setupDownload(),
  // to their library, with the cursor where the link is pasted
  link: () => {
    GUIDE.away = true; GUIDE.open = false;
    guideShow(false);
    $("onboarding").hidden = true;
    syncResume(); syncLibraryPrimary();
    $("yt-url").focus();
  },
  "copy-code": () => copyText(ANKICONNECT),
  "copy-ext": () => copyText("chrome://extensions"),
  settings: () => downloadAsbSettings(),
  reveal: () => $("nfg-reveal").onclick(),
  sample: (el) => startSample(el),
  netflix: () => openSite("netflix"),
  disney: () => openSite("disney"),
};

function initGuide() {
  $("guide").onclick = (e) => {
    const el = e.target.closest("[data-gd]");
    if (el && el.tagName !== "SELECT") GUIDE_DO[el.dataset.gd]?.(el);
  };
  $("guide").onchange = async (e) => {
    if (e.target.dataset.gd !== "lang") return;
    await saveSettings({ language: e.target.value });
    loadSessions();                       // also paints the guide again
  };
  $("gd-back").onclick = () => { const s = guideSteps(); guideGo(s[Math.max(0, s.indexOf(GUIDE.step) - 1)]); };
  $("gd-next").onclick = () => {
    const s = guideSteps(), i = s.indexOf(GUIDE.step);
    if (i === s.length - 1) $("onb-dismiss").onclick(); else guideGo(s[i + 1]);
  };
  $("tut-setup").onclick = () => openGuide();
  $("onb-resume-do").onclick = () => openGuide();
}
