// La guía de instalación: un paso por pantalla, con un dibujo de dónde hay que
// pulsar. Cada paso se marca solo con lo que ve el servidor, y ninguno cierra
// el paso al siguiente. Usa los ayudantes de app.js, que se carga después.

const ANKICONNECT = "2055492159";
const ASB_STORE = "https://chromewebstore.google.com/detail/asbplayer-language-learni/hkledmpjpaehamkiehglnbelcpdflcab";

const GUIDE = {
  open: false,         // la abrió la persona (si no, sale sola la primera vez)
  away: false,         // se fue a poner su vídeo: la guía espera a que lo tenga
  step: null,
  where: null,         // "own" | "netflix"
  seen: false,         // ya pasó de «Qué hace cada pieza»
  busy: false,         // bajando el idioma
  job: null,           // la última descarga que se siguió
  st: null,            // /api/setup-status
  nf: null,            // /api/netflix/guide
  timer: null,
};

// Anki, al final: instalarlo son veinte pasos, y la primera tarjeta puede
// esperar en la cola. Primero se ve para qué sirve la app.
function guideSteps(where = GUIDE.where) {
  return ["how", "lang", "where", ...(where === "netflix" ? ["asb", "ext"] : []), "first", "anki"];
}

const langReady = (st = GUIDE.st) => {
  const c = st?.checks || {};
  return !!(c.translator && c.dictionary && c.forms && c.spacy);
};

function guideDone(step) {
  switch (step) {
    case "how": return GUIDE.seen || langReady();      // quien ya bajó el idioma pasó por aquí
    case "lang": return langReady();
    case "anki": return !!GUIDE.st?.checks.anki;
    case "where": return !!GUIDE.where;
    case "asb": return !!GUIDE.nf?.asb;
    case "ext": return !!GUIDE.nf?.ext;
    default: return !!GUIDE.st?.has_cards;
  }
}

// ¿Está todo? Lo de asbplayer y la extensión solo se sabe mientras hay un
// episodio abierto: con episodios en la biblioteca, ya funcionó.
const guideFinished = () => guideSteps().every((s) =>
  guideDone(s) || (["asb", "ext"].includes(s) && GUIDE.nf?.episodes > 0));

// ---------- los dibujos ----------
// Ventanitas con lo justo: lo que hay que pulsar lleva el borde violeta. Van
// con aria-hidden: el texto de al lado dice lo mismo.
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

// ---------- qué hay que hacer ----------
const gdBtn = (act, label, cls = "") =>
  `<button type="button" class="${cls || "small"}" data-gd="${act}">${esc(label)}</button>`;
// con `chrome`, la página se abre en Chrome (openInChrome, en app.js): en
// Safari las extensiones no se pueden instalar
const gdLink = (url, label, chrome = "") =>
  `<a class="gd-link" href="${esc(url)}" target="_blank" rel="noopener"${chrome ? ` data-chrome="${chrome}"` : ""}>${esc(label)}</a>`;
const gdList = (...items) => `<ol class="gd-list">${items.map((i) => `<li>${i}</li>`).join("")}</ol>`;

// El catalán salía ya puesto, y quien pulsaba «Descargar» sin mirar se bajaba
// el idioma que no era: hasta que se elige uno no hay ninguno elegido.
const langChosen = () => !!SETTINGS?.language_chosen || langReady() || GUIDE.busy;
const langOptions = () => (langChosen() ? $("set-language").innerHTML
  : `<option value="" selected disabled>${esc(t("gd.lang_pick"))}</option>` +
    $("set-language").innerHTML.replace(/ selected(="")?/g, ""));

// Con la extensión de la tienda, Disney+ no saldría: esa pide solo Netflix.
const siteButtons = (cls = "") => gdBtn("netflix", t("nfp.open"), cls) +
  (GUIDE.nf?.ext_store_url ? "" : " " + gdBtn("disney", t("nfp.open_disney"), cls));

// El último paso siempre ofrece algo que pulsar: el ejemplo donde lo hay, y un
// vídeo propio en todos los idiomas.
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

const GUIDE_STATE = {          // [mientras falta, cuando está]
  lang: ["", "gd.lang_ok"], anki: ["gd.anki_wait", "gd.anki_ok"],
  asb: ["gd.asb_wait", "gd.asb_ok"], ext: ["gd.ext_wait", "gd.ext_ok"],
};
// los que se marcan solos: mientras falten, se vuelve a preguntar
const GUIDE_WAITS = ["lang", "anki", "asb", "ext", "first"];

// ---------- pintar ----------
// Cada 2,5 s llega el estado: solo se cambia lo que cambió, para no quitarle el
// foco a quien está eligiendo el idioma o leyendo con un lector de pantalla. Se
// compara con lo último que se escribió, no con la página: el navegador devuelve
// <use></use> donde se escribió <use/>, y parecía siempre distinto.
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
  // asbplayer y la extensión no se marcan hasta abrir un episodio: a quien ya
  // los instaló, «Seguir sin esto» le decía que se había dejado algo
  const last = s === steps.at(-1), ext = s === "asb" || s === "ext";
  const free = s === "how" || s === "where" || ext || (s === "lang" && GUIDE.busy);
  gdSet("gd-next", "textContent", t(last ? "gd.close" : done || free ? "gd.next" : "gd.skip"));
  // un solo botón lleno: el que toca ahora
  $("gd-next").classList.toggle("primary", done || s === "how" || ext);
}

function guideGo(step) {
  if (GUIDE.step === "how" && step !== "how") GUIDE.seen = true;
  GUIDE.step = step;
  renderGuide();
  $("gd-title").focus();                  // el paso nuevo se lee desde el título
  if (GUIDE_WAITS.includes(step)) refreshOnboarding();
}

// `alone`: sin la biblioteca debajo (no hay nada en ella, o la abrió la persona)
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

// Dónde se quedó: se guarda sin avisos ni repintar los Ajustes
function guideSave(partial) {
  if (!SETTINGS) return;
  Object.assign(SETTINGS, partial);
  api("/api/settings", { method: "POST", body: JSON.stringify(partial) }).catch(() => {});
}

// Con el estado recién llegado. ¿Toca la guía? Sale sola la primera vez y
// sigue hasta que se acaba o se cierra: antes desaparecía con el primer vídeo,
// y quien aún no tenía Anki se quedaba con una lista de piezas técnicas. A
// quien ya usaba la app no le sale nunca, salvo que la abra desde Tutoriales.
async function syncGuide(st) {
  const before = GUIDE.st;
  GUIDE.st = st;
  if (before && before.checks.anki !== st.checks.anki) refreshAnki();    // la barra, a la vez
  GUIDE.where ??= SETTINGS?.guide_where || null;
  if (st.has_sessions) GUIDE.away = false;
  const fresh = !st.has_sessions && !(st.has_cards && langReady());
  if (ONB_DISMISSED || GUIDE.away || !(GUIDE.open || fresh || SETTINGS?.guide === "on")) {
    guideShow(false);
    return false;
  }
  if (GUIDE.where === "netflix") GUIDE.nf = await api("/api/netflix/guide").catch(() => GUIDE.nf);
  if (fresh && !SETTINGS?.guide) guideSave({ guide: "on" });
  // vuelve con su primera tarjeta hecha: a lo que falte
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

// Cerrada: si ya hay vídeos, no vuelve sola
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
  // a su biblioteca, con el cursor donde se pega el enlace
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
    loadSessions();                       // también pinta la guía otra vez
  };
  $("gd-back").onclick = () => { const s = guideSteps(); guideGo(s[Math.max(0, s.indexOf(GUIDE.step) - 1)]); };
  $("gd-next").onclick = () => {
    const s = guideSteps(), i = s.indexOf(GUIDE.step);
    if (i === s.length - 1) $("onb-dismiss").onclick(); else guideGo(s[i + 1]);
  };
  $("tut-setup").onclick = () => openGuide();
  $("onb-resume-do").onclick = () => openGuide();
}
