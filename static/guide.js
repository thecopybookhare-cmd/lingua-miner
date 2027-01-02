// The setup guide: one step per screen, with a drawing of where to click. Each
// step ticks itself with what the server sees, and none blocks the way to the
// next. It uses app.js's helpers, which loads afterwards.

const ANKICONNECT = "2055492159";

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
  return ["how", "lang", "where", ...(where === "netflix" ? ["ext"] : []), "first", "anki", "next"];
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
    case "ext": return !!GUIDE.nf?.ext;
    case "next": return DEEPL.set || EXPLAINER.set;
    default: return !!GUIDE.st?.has_cards;
  }
}

// Is everything there? An extension added with the app closed isn't known yet: with
// episodes in the library, it has worked already.
const guideFinished = () => guideSteps().every((s) =>
  s === "next" || guideDone(s) || (s === "ext" && GUIDE.nf?.episodes > 0));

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
  where: () => `<div class="gd-flow">${gdPiece(icon("tv"), t("gd.pic_nf"), t("gd.pic_nf_d"))}${
    gdPiece(icon("link"), "YouTube", t("gd.pic_link_d"))}${gdPiece(icon("folder"), t("gd.pic_file"), "mp4, mkv, mp3")}</div>`,
  ext: () => `<div class="gd-chrome"><span>netflix.com</span><span class="gd-hit">${icon("puzzle")}</span></div>` + (GUIDE.nf?.ext_store_url
    ? gdWin("Chrome Web Store", `<div class="gd-row"><b>LinguaMiner</b><span class="gd-btn gd-hit">${esc(t("gd.ext_add"))}</span></div>`)
    : gdWin("chrome://extensions", `<div class="gd-row"><span>${esc(t("gd.ext_dev"))}</span><span class="gd-switch gd-hit"></span></div>
      <span class="gd-btn gd-hit">${esc(t("gd.ext_load"))}</span>`)),
  first: () => `<div class="gd-scene"><div class="gd-pop"><b>${esc(t("gd.scene_word"))}</b><small>${esc(t("gd.scene_means"))}</small></div>
    <p>${esc(t("gd.scene_a"))} <mark>${esc(t("gd.scene_word"))}</mark> ${esc(t("gd.scene_b"))}</p><kbd>${esc(guideKey())}</kbd></div>`,
};

GUIDE_PICS.next = () => KEY_GAIN.gemini();

const guideKey = () => (SETTINGS?.keymap?.mine || "q").toUpperCase();

// ---------- before starting: what there is to have ----------
// In the first step of the guide and in Tutorials: what each thing is, what is already
// there and where to get what isn't.
const NEEDS = [
  ["lang", () => langReady()], ["anki", (st) => st?.apps?.anki || st?.checks.anki], ["connect", (st) => st?.checks.anki],
  ["chrome", (st) => st?.apps?.chrome], ["ext", () => GUIDE.nf?.ext], ["next", () => DEEPL.set || EXPLAINER.set],
];
const NEED_LINK = { anki: "https://apps.ankiweb.net", chrome: "https://www.google.com/chrome/" };
const NEED_STEP = { lang: "lang", connect: "anki", ext: "ext" };      // its step in the guide

function needsHtml(all) {
  return `<ul class="needs">${NEEDS.filter(([id]) => all || id !== "next").map(([id, there]) => {
    const done = !!there(GUIDE.st), label = esc(t(`need.${id}_do`));
    const act = done ? "" : NEED_LINK[id] ? gdLink(NEED_LINK[id], t(`need.${id}_do`))
      : NEED_STEP[id] ? `<button type="button" class="small" data-need-go="${NEED_STEP[id]}">${label}</button>`
      : `<a class="gd-link" href="#tutoriales/next">${label}</a>`;
    const name = id === "lang" && done ? activeLangName() : t(`need.${id}`);
    return `<li data-need="${id}" class="${done ? "done" : ""}"><span class="nfg-mark" aria-hidden="true">${
      done ? icon("check") : ""}</span><div><b>${esc(name)}</b><small>${esc(t(done ? "need.ok" : `need.${id}_p`))}</small></div>${act}</li>`;
  }).join("")}</ul>`;
}

async function refreshNeeds() {
  const [st, nf] = await Promise.all(["/api/setup-status", "/api/netflix/guide"].map((p) => api(p).catch(() => null)));
  if (st) GUIDE.st = st;
  if (nf && !nf.error) GUIDE.nf = nf;
  gdSet("tut-ready", "innerHTML", needsHtml(true));
}

async function needGo(step) {
  if (step === "ext" && GUIDE.where !== "netflix") {      // its step is only there for the web's videos
    GUIDE.where = "netflix";
    guideSave({ guide_where: "netflix" });
  }
  if (PAGE === "biblioteca" && !$("guide").hidden) guideGo(step); else await openGuide(step);
}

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
  if (GUIDE.where === "netflix") return siteButtons("primary") + gdBtn("find", t("nfp.find"), "gd-other");
  if (!langReady() && !GUIDE.busy)
    return `<button type="button" class="primary" data-gd="go" data-to="lang">${esc(t("gd.first_lang"))}</button>`;
  const sample = SETTINGS?.has_sample;
  return (!sample ? "" : langReady() ? gdBtn("sample", t("sample.try"), "primary")
    : `<button type="button" class="primary" disabled>${esc(t("gd.first_busy"))}</button>`)
    + gdBtn("link", t("gd.first_link"), sample ? "gd-other" : "primary");
}

const GUIDE_BODY = {
  how: () => `<p><b>${esc(t("need.h"))}</b></p>${needsHtml(false)}`,
  lang: () => `<select data-gd="lang" aria-label="${esc(t("gd.lang_t"))}"${GUIDE.busy ? " disabled" : ""}>${langOptions()}</select>${
    langReady() ? "" : `<button type="button" class="primary" data-gd="download"${GUIDE.busy || !langChosen() ? " disabled" : ""}>${icon("download")}<span>${
      esc(t(GUIDE.busy ? "gd.lang_busy" : "gd.lang_get"))}</span></button><p class="dim">${esc(t("gd.lang_size"))}</p>`}`,
  anki: () => gdList(
    `${esc(t("gd.anki_1"))} ${gdLink("https://apps.ankiweb.net", t("gd.anki_get"))}`,
    `${esc(t("gd.anki_2"))} <code>${ANKICONNECT}</code> ${gdBtn("copy-code", t("set.asb_copy"))}`,
    esc(t("gd.anki_3"))),
  where: () => ["netflix", "own"].map((w) =>
    `<button type="button" class="gd-choice" data-gd="where" data-v="${w}" aria-pressed="${GUIDE.where === w}"><b>${
      esc(t(`gd.where_${w}`))}</b><small>${esc(t(`gd.where_${w}_d`))}</small></button>`).join(""),
  ext: () => gdList(...(GUIDE.nf?.ext_store_url
    ? [`${esc(t("gd.ext_s1"))} ${gdLink(GUIDE.nf.ext_store_url, t("nfg.store"), "extension")}`]
    : [`${esc(t("gd.ext_1"))} <code>chrome://extensions</code> ${gdBtn("copy-ext", t("set.asb_copy"))}`,
      esc(t("gd.ext_2")),
      `${esc(t("gd.ext_3"))} ${gdBtn("reveal", t("nfg.reveal"))}${GUIDE.nf?.ext_dir
        ? `<p class="dim nfg-path">${esc(pathHow(GUIDE.nf.ext_dir))} <code>${esc(GUIDE.nf.ext_dir)}</code> ${gdBtn("copy-path", t("set.asb_copy"))}</p>` : ""}`]),
    esc(t("nfg.s3_pin")),
    `${esc(t("gd.ext_open"))} ${siteButtons()}`)
    + (GUIDE.nf?.ext_store_url
      ? `<p class="dim">${esc(t("gd.ext_disney"))} <a class="gd-link" href="#netflix">${esc(t("nfp.disney_how"))}</a></p>` : ""),
  next: () => keyChoices(),
  first: () => gdList(...(GUIDE.where === "netflix" ? [esc(t("gd.first_nf", activeLangName()) + " " + t("gd.first_web"))] : []),
    esc(t("gd.first_1")), esc(t("gd.first_2")), esc(t("gd.first_3", guideKey())),
    ...(GUIDE.where === "netflix" ? [esc(t("gd.first_rec"))] : [])) + firstButtons(),
};

const GUIDE_STATE = {          // [while missing, when it's there]
  lang: ["", "gd.lang_ok"], anki: ["gd.anki_wait", "gd.anki_ok"],
  ext: ["gd.ext_wait", "gd.ext_ok"],
};
// the ones that tick themselves: while missing, ask again
const GUIDE_WAITS = ["how", "lang", "anki", "ext", "first"];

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
  // the extension may be there without being ticked (added with the app closed): to
  // those who had added it, "Continue without this" said they'd left something out
  const last = s === steps.at(-1), ext = s === "ext";
  const free = last || s === "how" || s === "where" || ext || (s === "lang" && GUIDE.busy);
  gdSet("gd-next", "textContent", t(last ? "gd.close" : done || free ? "gd.next" : "gd.skip"));
  // a single filled button: the one that's next
  $("gd-next").classList.toggle("primary", done || last || s === "how" || ext);
}

function guideGo(step) {
  if (GUIDE.step === "how" && step !== "how") GUIDE.seen = true;
  GUIDE.step = step;
  renderGuide();
  $("gd-title").focus();                  // the new step is read from the title
  if (GUIDE_WAITS.includes(step)) refreshOnboarding();
  if (step === "next") refreshKeys().then(renderGuide);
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
  const waits = !guideDone(GUIDE.step) || (GUIDE.step === "how" && !GUIDE.nf?.ext);
  if (GUIDE_WAITS.includes(GUIDE.step) && waits) refreshOnboarding();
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
  // the list of the first step has the extension, whatever they are going to watch
  if (GUIDE.where === "netflix" || GUIDE.step === null || GUIDE.step === "how") GUIDE.nf = await api("/api/netflix/guide").catch(() => GUIDE.nf);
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

function leaveGuide() {
  GUIDE.away = true; GUIDE.open = false;
  guideShow(false);
  $("onboarding").hidden = true;
  syncResume(); syncLibraryPrimary();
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
  link: () => { leaveGuide(); $("yt-url").focus(); },
  // or at the sites with something to watch
  find: () => { leaveGuide(); $("sources-sec").scrollIntoView({ block: "start" }); },
  "copy-code": () => copyText(ANKICONNECT),
  "copy-ext": () => copyText("chrome://extensions"),
  "copy-path": () => copyText(GUIDE.nf.ext_dir),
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
  document.addEventListener("click", (e) => {
    const el = e.target.closest?.("[data-need-go]");
    if (el) needGo(el.dataset.needGo);
  });
  // back from installing Anki or Chrome: what is there now is ticked
  window.addEventListener("focus", () => { if (PAGE === "tutoriales") refreshNeeds(); });
  $("onb-resume-do").onclick = () => openGuide();
}
