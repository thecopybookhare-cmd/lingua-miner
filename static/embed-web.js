// LinguaMiner over the video of any other page (?embed=web): what embed.js does for
// Netflix and Disney+, and what it can't take for granted here, that there are
// subtitles. When there are none, a small note over the video says what can be done.
//
// Loaded after embed.js; it uses app.js's functions only when run.

let WEB = {};                     // what content.js says of the video: {page, duration, media, locked}
let WEB_OWN = null;               // its lines are the person's (a file, transcribed). null: not known yet
let WEB_CLOSED = false;           // the note, closed with its cross
let WEB_BUSY = false;             // an option on its way: a second click does nothing

function webHost() {
  try { return new URL(WEB.page).hostname.replace(/^www\./, ""); } catch (e) { return t("src.web"); }
}

function webEpisode(d) {
  webMore(d);
  WEB_OWN = null;
  WEB_CLOSED = WEB_BUSY = false;
  $("embed-ask").hidden = true;
}

function webMore(d) {
  WEB = { page: String(d.page || ""), duration: Number(d.duration) || 0, media: d.media || [], locked: !!d.locked };
  EMBED_SITE.name = webHost();
  if (!$("embed-ask").hidden) webAsk();
}

const webPost = (url, body) => api(url, { method: "POST", body: JSON.stringify(body) }).catch(() => null);

// ---------- the note ----------
// What can be done with a video without subtitles, in this order. To add another, one
// more here: its texts are embed.web_<id> and embed.web_<id>_how in i18n.js.
const WEB_OPTIONS = [
  { id: "open", when: () => /^https?:/.test(WEB.page) && !WEB.locked, run: webOpenInApp },
  { id: "file", when: () => true, run: () => $("ea-file").click() },
];
const webOptions = () => WEB_OPTIONS.filter((o) => o.when())
  .map((o) => ({ ...o, run: () => (WEB_BUSY ? null : o.run()) }));

function webWhy() {
  const code = SETTINGS?.language;
  const name = webLang(code) || (SETTINGS?.languages || []).find((l) => l.code === code)?.name || "";
  const d = EMBED_SUBS || {};
  if (d.state === "pictures") return t("embed.subs_pictures", name, webHost());
  const missed = d.missed ? " " + t("embed.web_missed") : "";
  if (d.state !== "none") return t("embed.web_failed", webHost()) + missed;
  const langs = (Array.isArray(d.langs) ? d.langs : []).slice(0, 6).map(webLang).filter(Boolean);
  return t("embed.web_none", name, webHost()) + (langs.length ? " " + t("embed.web_langs", langs.join(", ")) : "") + missed;
}
function webLang(code) {
  try { return new Intl.DisplayNames([UILANG], { type: "language" }).of(String(code)); } catch (e) { return ""; }
}

function webAsk() {
  embedNote("");
  $("ea-text").textContent = webWhy();
  $("ea-options").replaceChildren(...webOptions().map((o) => {
    const b = document.createElement("button"), how = document.createElement("small");
    b.type = "button";
    b.textContent = t(`embed.web_${o.id}`);
    how.textContent = t(`embed.web_${o.id}_how`);
    b.appendChild(how);
    b.onclick = o.run;
    return b;
  }));
  $("embed-ask").hidden = WEB_CLOSED;
}

// ---------- its lines ----------
async function webOpen() {
  clearTimeout(EMBED_RETRY);
  const ep = EMBED_EP;
  if (!ep) return;
  const again = (ms) => { EMBED_RETRY = setTimeout(webOpen, ms); };
  if (WEB_OWN === null) {
    const r = await api(`/api/streaming/session?site=web&episode=${encodeURIComponent(ep)}`).catch(() => null);
    if (EMBED_EP !== ep) return;
    if (!r) { embedNote("embed.lm_offline"); again(3000); return; }
    WEB_OWN = !!r.own;
    if (WEB_OWN) { await embedShow(r.session_id); return; }
  }
  if (WEB_OWN) return;
  if (!EMBED_SUBS) {
    if (Date.now() > EMBED_SUBS_UNTIL) { webAsk(); return; }
    embedNote("embed.reading_subs", webHost());
    again(1000);
    return;
  }
  if (EMBED_SUBS.state !== "ok") { if (!SEGS.length) webAsk(); return; }
  // more lines of the same video, with a word or a card open: when it is closed
  if (SEGS.length && (popupsOpen() || NF_CAPTURING)) { again(1000); return; }
  await webLines(EMBED_SUBS, false);
}

// With only a part of the page's subtitles, content.js shows the page's own line when
// there is none here.
let WEB_SHOWING = false;
function webShowing() {
  const on = CUR >= 0;
  if (on !== WEB_SHOWING) embedPost({ type: "showing", on: WEB_SHOWING = on });
}

// {format, text, lang} → the video's session. own: a file of the person's.
async function webLines(d, own) {
  const ep = EMBED_EP;
  const r = await webPost("/api/streaming/open", { site: "web", episode: ep, title: EMBED_TITLE, page: WEB.page,
    lang: d.lang, format: d.format, text: d.text, own, partial: !!d.partial, duration: WEB.duration });
  if (EMBED_EP !== ep) return false;
  if (!r) { embedNote("embed.lm_offline"); if (!own) EMBED_RETRY = setTimeout(webOpen, 3000); return false; }
  if (r.error_key === "err.subs_lang") {          // the language changed in another window
    SETTINGS = await api("/api/settings");
    EMBED_SUBS = null;
    return false;
  }
  if (!r.session_id) { if (!own) { EMBED_SUBS = { ...d, state: "failed" }; webAsk(); } return false; }
  WEB_OWN = own;
  $("embed-ask").hidden = true;
  if (SESSION?.id === r.session_id && SEGS.length) {     // the same one with other lines: on the fly
    if (!(await refreshTranscript()) && !own) EMBED_RETRY = setTimeout(webOpen, 1000);
    return true;
  }
  await embedShow(r.session_id);
  if (d.partial) toast(t("embed.web_part", webHost()), "ok");
  return true;
}

// ---------- a file of one's own ----------
// Subtitles go around in several encodings: UTF-8 if it is good, and if not, the one
// Windows used in western Europe.
function webText(buffer) {
  const b = new Uint8Array(buffer);
  const bom = b[0] === 0xFF && b[1] === 0xFE ? "utf-16le" : b[0] === 0xFE && b[1] === 0xFF ? "utf-16be" : "";
  if (bom) return new TextDecoder(bom).decode(b);
  try { return new TextDecoder("utf-8", { fatal: true }).decode(b); } catch (e) { return new TextDecoder("windows-1252").decode(b); }
}

async function webFile(name, buffer) {
  const good = /\.(srt|vtt)$/i.test(name) && buffer.byteLength < 5_000_000
    && await webLines({ lang: SETTINGS?.language || "", format: "vtt", text: webText(buffer) }, true);
  if (!good) toast(t("embed.web_bad_file"), "err");
}

// ---------- the video, in LinguaMiner's own window ----------
// Once per click, and never by itself: some sites stop answering if they are asked often.
async function webOpenInApp() {
  WEB_BUSY = true;
  try {
    V.pause();
    const r = await webPost("/api/streaming/link", { url: WEB.page });
    if (!r || r.error) { toast(errMsg(r, t("err.net")), "err"); return; }
    if (r.window !== "shown" && !window.open(`/#link=${r.id}`, "_blank")) { toast(t("embed.web_no_tab"), "err"); return; }
    toast(t("embed.web_opened"), "ok");
  } finally {
    setTimeout(() => { WEB_BUSY = false; }, 3000);
  }
}

// The film without lines, as a session: for what is going to write them. Its number, or
// null. What the page had asked for goes with it, and only now.
async function webFilm() {
  const r = await webPost("/api/streaming/film", { episode: EMBED_EP, title: EMBED_TITLE, page: WEB.page,
    duration: WEB.duration, media: WEB.media });
  return r && r.session_id ? r.session_id : null;
}

// The page's own keys (mute, volume…), pressed after a click on the overlay, which is
// where the keyboard is then: they go back to the page.
function webKeyBack(e) {
  const k = e.key.toLowerCase(), own = embedKeys();
  const typing = e.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
  if (!e.isTrusted || typing || e.ctrlKey || e.metaKey || e.altKey || embedZones().modal
    || [own.fsKey, ...own.list].some((x) => x.toLowerCase() === k)) return;
  embedPost({ type: "key-back", key: e.key, code: e.code, keyCode: e.keyCode, shiftKey: e.shiftKey });
}

function initWeb() {
  $("ea-close").onclick = () => { WEB_CLOSED = true; $("embed-ask").hidden = true; };
  $("ea-file").onchange = async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (f) webFile(f.name, await f.arrayBuffer());
  };
  document.addEventListener("keydown", webKeyBack);
  // dropped on the note itself; on the rest of the video, content.js brings it
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", async (e) => {
    e.preventDefault();
    const f = e.dataTransfer?.files[0];
    if (f) webFile(f.name, await f.arrayBuffer());
  });
}
if (EMBED && EMBED_ID === "web") document.addEventListener("DOMContentLoaded", initWeb);
