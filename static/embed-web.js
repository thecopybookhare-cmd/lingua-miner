// LinguaMiner over the video of any other page (?embed=web): what embed.js does for
// Netflix and Disney+, and what it can't take for granted here, that there are
// subtitles. When there are none, a small note over the video says what can be done.
// When there are, it asks once which lines to use, and "Subtitles", in the bar at the
// top, asks again at any moment.
//
// Loaded after embed.js; it uses app.js's functions only when run.

let WEB = {};                     // what content.js says of the video: {page, tab, duration, locked, fps}
let WEB_OWN = null;               // its lines are the person's (a file, transcribed). null: not known yet
let WEB_CLOSED = false;           // the note, closed with its cross
let WEB_CHOOSING = false;         // the note, with lines on screen: which ones to use
let WEB_NEW = false;              // a film never opened before: it is going to be asked
let WEB_BUSY = false;             // an option on its way: a second click does nothing
let WEB_DEAF = "";                // why its sound couldn't be heard, if it was tried
let WEB_LOST = false;             // and it was because the page doesn't say where it is

function webHost() {
  try { return new URL(WEB.page).hostname.replace(/^www\./, ""); } catch (e) { return t("src.web"); }
}

function webEpisode(d) {
  webMore(d);
  WEB_OWN = null;
  WEB_CLOSED = WEB_BUSY = WEB_NEW = false;
  WEB_DEAF = "";
  WEB_LOST = false;
  webClose();
}

function webMore(d) {
  // page: where the video is, a player's own address; tab: the page around it
  WEB = { page: String(d.page || ""), tab: String(d.tab || ""), duration: Number(d.duration) || 0, locked: !!d.locked, fps: Number(d.fps) || 0 };
  EMBED_SITE.name = webHost();
  if (!$("embed-ask").hidden) webPaint();
}

const webPost = (url, body) => api(url, { method: "POST", body: JSON.stringify(body) }).catch(() => null);

// ---------- the note ----------
// What can be done, in this order. To add another, one more here: its texts are
// embed.web_<id> and embed.web_<id>_how in i18n.js.
const webFree = () => /^https?:/.test(WEB.page) && !WEB.locked;
const webCanHear = () => webFree() && !WEB_DEAF;
const webHearing = () => !!LIVE && LIVE.sid === SESSION?.id;
const WEB_OPTIONS = [
  { id: "page", when: () => WEB_CHOOSING && EMBED_SUBS?.state === "ok", run: () => webPage(),
    how: () => (webHearing() || SESSION?.srt_source === "whisper" ? "embed.web_page_kept"
      : SESSION?.srt_source === "web" ? "embed.web_page_now" : "embed.web_page_how") },
  { id: "transcribe", run: () => webTranscribe(),
    when: () => webCanHear() && !(WEB_CHOOSING && (webHearing() || SESSION?.srt_source === "whisper")),
    how: () => (WEB_CHOOSING ? "embed.web_transcribe_instead" : "embed.web_transcribe_how") },
  // what was transcribed goes off now and then
  { id: "again", run: () => webTranscribe("", true),
    when: () => webCanHear() && WEB_CHOOSING && !webHearing() && SESSION?.srt_source === "whisper" },
  // the ones other people uploaded, looked for in the same note (opensubs.js)
  { id: "opensubs", when: () => osOn(), run: () => osOpen() },
  // the whole film can't be heard, but what plays in the tab can: enough for its lines
  { id: "sync", when: () => WEB_LOST && !!SEGS.length && EMBED_CAN.has("hear") && !syncDeaf(),
    run: () => { SYNC_DEAF = SESSION.id; openSync(); syncAuto(); } },
  // with lines on screen, only if it can't be heard from here. If the page doesn't say
  // where its sound is, the app wouldn't find it either
  { id: "open", when: () => webFree() && !WEB_LOST && !(WEB_CHOOSING && !WEB_DEAF), run: webOpenInApp },
  { id: "file", when: () => true, run: () => $("ea-file").click() },
];
const webOptions = () => WEB_OPTIONS.filter((o) => o.when())
  .map((o) => ({ ...o, run: () => (WEB_BUSY ? null : o.run()) }));

function webWhy() {
  if (WEB_DEAF) return WEB_DEAF;
  const code = SETTINGS?.language;
  const name = webLang(code) || (SETTINGS?.languages || []).find((l) => l.code === code)?.name || "";
  if (WEB_CHOOSING) {
    return webHearing() || SESSION?.srt_source === "whisper" ? t("embed.web_has_heard")
      : SESSION?.srt_source === "srt" ? t("embed.web_has_file") : t("embed.web_has", name, webHost());
  }
  const d = EMBED_SUBS || {};
  if (d.state === "pictures") return t("embed.subs_pictures", name, webHost());
  const missed = d.missed ? " " + t("embed.web_missed") : "";
  if (d.state !== "none") return (d.has ? t("embed.web_unread", name, webHost()) : t("embed.web_failed", webHost())) + missed;
  const langs = (Array.isArray(d.langs) ? d.langs : []).slice(0, 6).map(webLang).filter(Boolean);
  return t("embed.web_none", name, webHost()) + (langs.length ? " " + t("embed.web_langs", langs.join(", ")) : "") + missed;
}
function webLang(code) {
  try { return new Intl.DisplayNames([UILANG], { type: "language" }).of(String(code)); } catch (e) { return ""; }
}

function webAsk() {
  embedNote("");
  WEB_CHOOSING = false;
  webPaint();
  $("embed-ask").hidden = WEB_CLOSED;
}

// The question, with lines on screen. They go on meanwhile: what they are like is seen.
function webChoose() {
  if (!SEGS.length) return;
  closeSync();
  stopDict();
  WEB_CHOOSING = true;
  osClose();
  webPaint();
  $("embed-ask").hidden = false;
}

function webClose() {
  WEB_CHOOSING = false;
  osClose();
  $("embed-ask").hidden = true;
}

function webPaint() {
  $("ea-text").textContent = webWhy();
  $("ea-options").replaceChildren(...webOptions().map((o) => {
    const b = document.createElement("button"), how = document.createElement("small");
    b.type = "button";
    b.textContent = t(`embed.web_${o.id}`);
    how.textContent = t(o.how ? o.how() : `embed.web_${o.id}_how`);
    b.appendChild(how);
    b.onclick = o.run;
    return b;
  }));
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
    WEB_NEW = !r.session_id;
    if (r.label && r.label !== embedSaid()) {       // what it answered until now was by the other name
      EMBED_ALIAS = { ep, lang: SETTINGS?.language, said: r.label };
      EMBED_SUBS = null;
      EMBED_SUBS_UNTIL = Date.now() + EMBED_SITE.subsMs;
      embedReport();
    }
    if (WEB_OWN) {
      await embedShow(r.session_id);
      if (r.unfinished && EMBED_EP === ep) webTranscribe(r.unfinished);
      return;
    }
  }
  if (WEB_OWN) return;
  if (!EMBED_SUBS) {
    if (Date.now() > EMBED_SUBS_UNTIL) { webAsk(); return; }
    embedNote("embed.reading_subs", webHost());
    again(1000);
    return;
  }
  if (EMBED_SUBS.state !== "ok") { if (!SEGS.length) webAsk(); return; }
  // more lines of the same video, with a word or a card open: when it is closed. And while
  // it changes to another language, when it has changed
  if (SEGS.length && (popupsOpen() || NF_CAPTURING || OL_BUSY)) { again(1000); return; }
  await webLines(EMBED_SUBS, false);
}

// With only a part of the page's subtitles, content.js shows the page's own line when
// there is none here.
let WEB_SHOWING = false;
function webShowing() {
  const on = CUR >= 0;
  if (on !== WEB_SHOWING) embedPost({ type: "showing", on: WEB_SHOWING = on });
}

// The page's, instead of the ones there.
async function webPage() {
  if (SESSION?.srt_source === "web" && !webHearing()) { webClose(); return; }
  if (!(await webLines(EMBED_SUBS, false, true))) toast(t("err.net"), "err");
}

// {format, text, lang} → the video's session. own: a file of the person's. chosen: the
// page's, asked for when there were others.
async function webLines(d, own, chosen = false) {
  const ep = EMBED_EP;
  const r = await webPost("/api/streaming/open", { site: "web", episode: ep, title: EMBED_TITLE, page: WEB.page,
    lang: embedIsIn(d.lang), format: d.format, text: d.text, own, chosen, partial: !!d.partial, duration: WEB.duration });
  if (EMBED_EP !== ep) return false;
  if (!r && chosen) return false;
  if (!r) { embedNote("embed.lm_offline"); if (!own) EMBED_RETRY = setTimeout(webOpen, 3000); return false; }
  if (r.error_key === "err.subs_lang") {          // the language changed in another window
    SETTINGS = await api("/api/settings");
    EMBED_SUBS = null;
    return false;
  }
  if (!r.session_id) { if (!own && !chosen) { EMBED_SUBS = { ...d, state: "failed" }; webAsk(); } return false; }
  WEB_OWN = own;
  if (own || chosen) { LIVE = null; hideProgress(); }     // a transcription under way stops: these win
  if (own || chosen || !WEB_CHOOSING) webClose();
  if (SESSION?.id === r.session_id && SEGS.length) {     // the same one with other lines: on the fly
    if (!(await refreshTranscript()) && !own) EMBED_RETRY = setTimeout(webOpen, 1000);
    return true;
  }
  await embedShow(r.session_id);
  // "reading": all of them can be read, and the rest is on its way
  if (d.partial && d.partial !== "reading") toast(t("embed.web_part", webHost()), "ok");
  if (WEB_NEW && !own && webCanHear()) webChoose();
  WEB_NEW = false;
  return true;
}

// ---------- a file of one's own ----------
// It goes as it is: subtitles go around in several encodings, and telling which one is the
// app's business (subs.read_text).
function webBase64(buffer) {
  let bytes = "";
  for (const b of new Uint8Array(buffer)) bytes += String.fromCharCode(b);
  return btoa(bytes);
}

async function webFile(name, buffer) {
  const good = /\.(srt|vtt)$/i.test(name) && buffer.byteLength < 5_000_000
    && await webLines({ lang: SETTINGS?.language || "", format: "file", text: webBase64(buffer) }, true);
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

// ---------- LinguaMiner listens to it, and writes its lines ----------
// From where the film is, and it goes on playing meanwhile: the lines arrive in pieces,
// and a jump makes it go on from there (sendFocus, in app.js). model: the one it was
// being done with, if it was left halfway.
async function webTranscribe(model, again = false) {
  if (WEB_BUSY) return;
  WEB_BUSY = true;
  const ep = EMBED_EP, own = WEB_OWN;
  let r = null;
  try {
    const sid = await webFilm();
    if (EMBED_EP !== ep) return;
    if (sid) {
      await embedShow(sid);
      r = await webPost(`/api/sessions/${sid}/transcribe`, { model: model || SETTINGS?.default_whisper || "small",
        start: Math.max(0, V.currentTime || 0), ...(again ? { again } : { kept: true }) });
    }
    if (EMBED_EP !== ep) return;
    if (!r || !(r.job_id || r.ready)) { toast(errMsg(r, t("err.net")), "err"); return; }
    WEB_OWN = true;                      // whatever the page says from now on
    webClose();
  } finally {
    if (EMBED_EP === ep) WEB_BUSY = false;
  }
  // what was done before, all or in part, had been kept: it is back
  if (SEGS.length) await refreshTranscript();
  if (r.ready) return;
  await followLive(SESSION.id, r.job_id, t("job.tr_start"));
  if (EMBED_EP !== ep || (SEGS.length && SESSION.srt_source === "whisper")) return;
  const j = await api("/api/jobs/" + r.job_id).catch(() => null);
  if (EMBED_EP !== ep || !j || j.status !== "error" || j.key === "err.transcribe_replaced") return;
  // not a single line: what else can be done, again
  hideProgress();
  WEB_DEAF = jobMsg(j, t("job.failed"));
  WEB_LOST = j.key === "err.web_audio";
  WEB_OWN = !!SEGS.length && own;
  if (EMBED_SUBS?.state === "ok") await webOpen();
  if (SEGS.length) webChoose(); else webAsk();
}

// The film without lines, as a session: for what is going to write them. Its number, or
// null. What the page had asked for goes with it, and only now is it brought here.
let WEB_ASKING = null;
function webMedia(d) {
  if (WEB_ASKING && String(d.id || "") === WEB_ASKING.ep) WEB_ASKING.done(Array.isArray(d.media) ? d.media.map(String) : []);
}

function webAskMedia() {
  return new Promise((done) => {
    WEB_ASKING = { ep: EMBED_EP, done };
    embedPost({ type: "want-media" });
    setTimeout(() => done([]), 1500);
  });
}

async function webFilm() {
  const film = { episode: EMBED_EP, title: EMBED_TITLE, page: WEB.page, duration: WEB.duration };
  film.media = await webAskMedia();
  if (EMBED_EP !== film.episode) return null;
  const r = await webPost("/api/streaming/film", film);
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
  $("ea-close").onclick = () => { if (!WEB_CHOOSING) WEB_CLOSED = true; webClose(); };
  $("nf-subs").hidden = false;
  $("nf-subs").onclick = webChoose;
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
