// The language being studied, at the top of the sidebar: its flag, and the others one click
// away. Changing it here or in Settings is the same (pickLanguage).
//
// The flags are drawn here: Windows shows no flag emojis, and Catalan has none. Where a
// language has several countries, it is the one of the voice that reads it (languages.py).
//
// Loaded before app.js; it uses its functions only when run.

const FLAGS = {          // 24 × 16
  ca: '<path fill="#FCDD09" d="M0 0h24v16H0z"/><path fill="#DA121A" d="M0 1.78h24v1.78H0zM0 5.33h24v1.78H0zM0 8.89h24v1.78H0zM0 12.44h24v1.78H0z"/>',
  fr: '<path fill="#0055A4" d="M0 0h8v16H0z"/><path fill="#fff" d="M8 0h8v16H8z"/><path fill="#EF4135" d="M16 0h8v16h-8z"/>',
  en: '<path fill="#fff" d="M0 0h24v16H0z"/><path fill="#B22234" d="M0 0.00h24v1.23H0zM0 2.46h24v1.23H0zM0 4.92h24v1.23H0zM0 7.38h24v1.23H0zM0 9.85h24v1.23H0zM0 12.31h24v1.23H0zM0 14.77h24v1.23H0z"/><path fill="#3C3B6E" d="M0 0h10.2v8.62H0z"/><path fill="#fff" d="M1.60 1.30h.9v.9h-.9zM3.70 1.30h.9v.9h-.9zM5.80 1.30h.9v.9h-.9zM7.90 1.30h.9v.9h-.9zM2.65 2.80h.9v.9h-.9zM4.75 2.80h.9v.9h-.9zM6.85 2.80h.9v.9h-.9zM1.60 4.30h.9v.9h-.9zM3.70 4.30h.9v.9h-.9zM5.80 4.30h.9v.9h-.9zM7.90 4.30h.9v.9h-.9zM2.65 5.80h.9v.9h-.9zM4.75 5.80h.9v.9h-.9zM6.85 5.80h.9v.9h-.9z"/>',
  es: '<path fill="#AA151B" d="M0 0h24v16H0z"/><path fill="#F1BF00" d="M0 4h24v8H0z"/><path fill="#AA151B" d="M6 6h3.4v2.6a1.7 1.7 0 0 1-3.4 0z"/>',
  de: '<path fill="#1a1a1a" d="M0 0h24v5.34H0z"/><path fill="#DD0000" d="M0 5.33h24v5.34H0z"/><path fill="#FFCE00" d="M0 10.66h24V16H0z"/>',
  pt: '<path fill="#DA291C" d="M0 0h24v16H0z"/><path fill="#046A38" d="M0 0h9.6v16H0z"/><circle cx="9.6" cy="8" r="3.4" fill="#FFE900"/><path fill="#DA291C" d="M7.7 6h3.8v2.4a1.9 1.9 0 0 1-3.8 0z"/><path fill="#fff" d="M8.7 7h1.8v1.4a.9.9 0 0 1-1.8 0z"/>',
  it: '<path fill="#009246" d="M0 0h8v16H0z"/><path fill="#fff" d="M8 0h8v16H8z"/><path fill="#CE2B37" d="M16 0h8v16h-8z"/>',
  ru: '<path fill="#fff" d="M0 0h24v5.34H0z"/><path fill="#0039A6" d="M0 5.33h24v5.34H0z"/><path fill="#D52B1E" d="M0 10.66h24V16H0z"/>',
  nl: '<path fill="#AE1C28" d="M0 0h24v5.34H0z"/><path fill="#fff" d="M0 5.33h24v5.34H0z"/><path fill="#21468B" d="M0 10.66h24V16H0z"/>',
  zh: '<path fill="#EE1C25" d="M0 0h24v16H0z"/><path fill="#FFDE00" d="M5.00 2.00L5.71 4.03L7.85 4.07L6.14 5.37L6.76 7.43L5.00 6.20L3.24 7.43L3.86 5.37L2.15 4.07L4.29 4.03zM10.18 0.87L10.16 1.65L10.90 1.94L10.15 2.17L10.10 2.96L9.65 2.31L8.89 2.52L9.36 1.88L8.93 1.22L9.68 1.48zM12.51 3.16L12.23 3.89L12.82 4.41L12.03 4.37L11.72 5.10L11.52 4.34L10.73 4.27L11.39 3.84L11.22 3.07L11.83 3.56zM11.80 5.80L12.06 6.54L12.85 6.56L12.22 7.04L12.45 7.79L11.80 7.34L11.15 7.79L11.38 7.04L10.75 6.56L11.54 6.54zM10.18 7.97L10.16 8.75L10.90 9.04L10.15 9.27L10.10 10.06L9.65 9.41L8.89 9.62L9.36 8.98L8.93 8.32L9.68 8.58z"/>',
  ja: '<path fill="#fff" d="M0 0h24v16H0z"/><circle cx="12" cy="8" r="4.8" fill="#BC002D"/>',
  ko: '<path fill="#fff" d="M0 0h24v16H0z"/><g transform="rotate(33.7 12 8)"><path fill="#0047A0" d="M8 8a4 4 0 0 0 8 0z"/><path fill="#CD2E3A" d="M8 8a4 4 0 0 1 8 0z"/><circle cx="10" cy="8" r="2" fill="#CD2E3A"/><circle cx="14" cy="8" r="2" fill="#0047A0"/></g><g fill="#1a1a1a"><path transform="translate(4.6 3.3) rotate(-56)" d="M-1.5-1.5h3v.7h-3zM-1.5-.35h3v.7h-3zM-1.5.8h3v.7h-3z"/><path transform="translate(19.4 12.7) rotate(-56)" d="M-1.5-1.5h3v.7h-3zM-1.5-.35h3v.7h-3zM-1.5.8h3v.7h-3z"/><path transform="translate(19.4 3.3) rotate(56)" d="M-1.5-1.5h3v.7h-3zM-1.5-.35h3v.7h-3zM-1.5.8h3v.7h-3z"/><path transform="translate(4.6 12.7) rotate(56)" d="M-1.5-1.5h3v.7h-3zM-1.5-.35h3v.7h-3zM-1.5.8h3v.7h-3z"/></g>',
  yue: '<path fill="#DE2910" d="M0 0h24v16H0z"/><g fill="#fff"><ellipse cx="12" cy="4.9" rx="1.5" ry="2.6" transform="rotate(0 12 8)"/><ellipse cx="12" cy="4.9" rx="1.5" ry="2.6" transform="rotate(72 12 8)"/><ellipse cx="12" cy="4.9" rx="1.5" ry="2.6" transform="rotate(144 12 8)"/><ellipse cx="12" cy="4.9" rx="1.5" ry="2.6" transform="rotate(216 12 8)"/><ellipse cx="12" cy="4.9" rx="1.5" ry="2.6" transform="rotate(288 12 8)"/></g>',
};
const flag = (code) => FLAGS[code] ? `<svg class="flag" viewBox="0 0 24 16" aria-hidden="true">${FLAGS[code]}</svg>` : icon("globe");
const langTitle = (code) => { const n = langName(code); return n.charAt(0).toLocaleUpperCase(UILANG) + n.slice(1); };

// The button and its list. Until one has been chosen, none is said to be.
function paintLangMenu() {
  const all = (SETTINGS?.languages || []).filter((l) => l.available), on = langChosen() ? SETTINGS?.language : "";
  $("lang-box").hidden = EMBED || all.length < 2;
  if ($("lang-box").hidden) return;
  const name = on ? langTitle(on) : t("gd.lang_pick");
  gdSet("lang-btn", "innerHTML", `${on ? flag(on) : icon("globe")}<span>${esc(name)}</span>${icon("chevron-r")}`);
  $("lang-btn").setAttribute("aria-label", `${t("set.study_lang")}: ${name}`);
  const item = (l) => `<button type="button" role="menuitemradio" aria-checked="${l.code === on}" tabindex="-1" data-lang="${esc(l.code)}">${
    flag(l.code)}<span>${esc(langTitle(l.code))}</span>${l.code === on ? icon("check") : ""}</button>`;
  // the one in use and the ones already downloaded go first
  const here = (l) => l.ready || l.code === on, mine = all.filter(here), rest = all.filter((l) => !here(l));
  gdSet("lang-menu", "innerHTML", mine.map(item).join("")
    + (rest.length ? `<div class="lang-rest" role="presentation">${esc(t("nav.lang_rest"))}</div>${rest.map(item).join("")}` : ""));
}

const langItems = () => [...$("lang-menu").querySelectorAll("button")];
function openLangMenu() {       // without painting: what is being clicked would go from under it
  $("lang-menu").hidden = false;
  $("lang-btn").setAttribute("aria-expanded", "true");
  const items = langItems();
  (items.find((b) => b.getAttribute("aria-checked") === "true") || items[0])?.focus();
}
function closeLangMenu({ focus = false } = {}) {
  if ($("lang-menu").hidden) return;
  $("lang-menu").hidden = true;
  $("lang-btn").setAttribute("aria-expanded", "false");
  if (focus) $("lang-btn").focus();
}

// A video or a book that is open closes, where it was: its words would be looked up in the
// new language.
async function pickLanguage(code) {
  closeLangMenu();
  if (!code || (code === SETTINGS?.language && langChosen())) return;
  await saveSettings({ language: code });
  if (SETTINGS?.language !== code) {                    // it couldn't be: it has been said
    $("set-language").value = SETTINGS?.language;
    return;
  }
  if (SESSION) closeSession({ fromHistory: !inSession() });
  await languageChanged(t("nav.lang_done", langName(code)));
}

let LANG_ASKED = false;          // the guide came up only to download the language that was chosen

// From here, or because a video was in another one (other-language.js).
async function languageChanged(done) {
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  if (VIEW === "list" && $("lib-search").value) { $("lib-search").value = ""; runSearch(); }
  oldRefresh();                                  // its cards are others (old-cards.js)
  loadSessions();
  await refreshOnboarding();
  // the translator comes by itself the first time; what splits the sentences, with its button
  if (GUIDE.st && !langReady() && !GUIDE.busy) {
    LANG_ASKED = LANG_ASKED || $("guide").hidden;
    $("toast").hidden = true;                    // it may still be saying the one before
    openGuide("lang");
    return;
  }
  if (LANG_ASKED && GUIDE.open && GUIDE.step === "lang") closeGuide();      // thought better of it
  LANG_ASKED = false;
  PAGE_LOADERS[PAGE]?.();                        // the words, the level… of this one
  toast(done);
}

function initLangMenu() {
  $("lang-btn").onclick = () => ($("lang-menu").hidden ? openLangMenu() : closeLangMenu());
  $("lang-menu").addEventListener("click", (e) => {
    const b = e.target.closest("[data-lang]");
    if (!b) return;
    sbStep("choose");                            // on top, in a narrow window, it folds
    pickLanguage(b.dataset.lang);
  });
  document.addEventListener("click", (e) => { if (!e.target.closest?.("#lang-box")) closeLangMenu(); });
  // the arrows move in the list and don't reach the player
  $("lang-box").addEventListener("keydown", (e) => {
    const open = !$("lang-menu").hidden;
    if (e.key === "Escape" && open) { e.stopPropagation(); closeLangMenu({ focus: true }); return; }
    if (e.key === " " || e.key === "Enter") { e.stopPropagation(); return; }      // it presses the button
    if (e.key === "Tab" && open) { closeLangMenu(); return; }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    e.preventDefault(); e.stopPropagation();
    if (!open) { openLangMenu(); return; }
    const items = langItems(), i = items.indexOf(document.activeElement), n = items.length;
    items[e.key === "Home" ? 0 : e.key === "End" ? n - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + n) % n]?.focus();
  });
}
