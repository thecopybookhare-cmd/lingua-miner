const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (path, opts = {}) => {
  // With FormData the browser sets the Content-Type, because it carries the
  // multipart boundary. Setting it to json broke the upload silently.
  const json = !(opts.body instanceof FormData);
  const r = await fetch(path, {
    ...(json ? { headers: { "Content-Type": "application/json" } } : {}),
    ...opts,
  }).catch((e) => {
    if (e?.name !== "AbortError") appGone();
    throw e;
  });
  return r.json();
};

// The page stays in the browser when the app is closed, and each button failed with the
// reason it usually fails for: "I can't find the folder". Over a video, the layer has its
// own notice (embed.js).
let APP_GONE = false;
function appGone() {
  if (EMBED || APP_GONE) return;
  APP_GONE = true;
  setTimeout(goneCheck, 800);       // leaving the page cuts its requests: it asks again first
}
async function goneCheck() {
  APP_GONE = !await fetch("/api/health", { cache: "no-store" }).then(() => true, () => false);
  $("app-gone").hidden = !APP_GONE;
  if (APP_GONE) setTimeout(goneCheck, 2000);
}
let TOAST_T = null;
// the third argument draws a button inside the notice. The reader's "undo"
// asks for it: giving a count with no way back is what makes people
// distrust their own counter.
// `ms`: how long it shows (2.6 s by default, or 7 s with a button); long
// notices need more time to be read.
const toast = (msg, cls = "ok", accion = null, ms = null) => {
  const t = $("toast");
  clearTimeout(TOAST_T);
  // in real full screen only what is inside it gets painted
  const host = document.fullscreenElement || document.body;
  if (t.parentNode !== host) host.append(t);
  t.textContent = msg; t.className = cls; t.hidden = false;
  if (accion) {
    const b = document.createElement("button");
    b.className = "toast-do";
    b.textContent = accion.label;
    b.onclick = () => { t.hidden = true; accion.fn(); };
    t.appendChild(b);
  }
  TOAST_T = setTimeout(() => (t.hidden = true), ms ?? (accion ? 7000 : 2600));
};

// The notice for what you answer with a key or with a button in the word
// window comes up next to the line, where you are already looking. #line-toast
// is the first thing in #overlay-sub: it sits just above the line and doesn't
// move it. Only when the video is what's on view; in the reader, on another page
// or over Netflix it does the same as toast().
let LINE_TOAST_T = null;
function lineToast(msg, cls = "ok") {
  if (EMBED || VIEW !== "player" || PAGE !== "biblioteca") { toast(msg, cls); return; }
  const t = $("line-toast");
  clearTimeout(LINE_TOAST_T);
  // hiding and showing again restarts the entrance if one was already painted
  t.hidden = true;
  t.textContent = msg; t.className = cls; t.hidden = false;
  LINE_TOAST_T = setTimeout(() => (t.hidden = true), 1600);
}
function hideLineToast() {
  clearTimeout(LINE_TOAST_T);
  $("line-toast").hidden = true;
}

let SESSION = null, SEGS = [], CARD = null, PAD = { b: 0, a: 0 };
let STATUS = {};              // lemma -> learning|known|ignored|tracking (absent = unknown)
let CUR = -1;
let DUAL = false, AUTOPAUSE = false, HIDE_CA = false, HIDE_ES = false;
let ES_SHOWN = "", ES_OVER = false;   // blurred translation: the line uncovered by hand; the mouse is on it
let ES_BROUGHT = null;        // {dual, hide} from before the blurring brought it; null, it was already asked for
let CONDENSED = false;        // skip gaps with no dialogue while playing
let POP = null, HOVER = null;
// Transcription in progress for the open session ({sid, jid, rev}) or null.
// SEG_GEN goes up every time the list of lines changes: whatever was requested
// with the previous list (translations) is discarded when it arrives.
let LIVE = null, SEG_GEN = 0;
let PINNED = false, RESUME = false, HOVER_TIMER = null, CLOSE_TIMER = null;
const ES_CACHE = {};
const LOOKUP_CACHE = {};
let SETTINGS = null, KEY2ACTION = {}, CAPTURING = null, RECS = [];
const DEFAULT_KEYMAP = { prev: "a", next: "d", replay: "s", mine: "q",
  subs: "w", browser: "g", copy: "c", dual: "e", reveal: "v", autopause: "p",
  dictation: "t", fullscreen: "f", recommended: "r" };
const SPEEDS = [1, 1.25, 1.5, 0.75];
let SPEED_IX = 0;
// PAGE: the page on view. VIEW: the open session (list if none, player in
// Library, reader in Reader). ORIGIN: the page it was opened from, which the
// arrow goes back to. SB: the sidebar, with the rules in nav.js (LMNav.sidebarStep).
let PAGE = "biblioteca", VIEW = "list", ORIGIN = "biblioteca";
let SB = { pref: "shown", auto: false, overlay: false };
// on the Mac the sidebar shortcut (⌃⌘S) and asbplayer's (⌃⇧F) change
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");

// ---------- Anki status (at the foot of the sidebar) ----------
// The dot follows data-state (up, down or squatted); the pending queue goes
// underneath, only while Anki is missing.
async function refreshAnki() {
  const s = await api("/api/anki/status");
  const b = $("anki-badge");
  // until its first card arrives it isn't "not responding": not connected yet
  const state = s.up ? "up" : s.reason === "squatted" ? "squatted" : s.used === false ? "new" : "down";
  b.dataset.state = state;
  b.querySelector(".anki-label").textContent = state === "up"
    ? (s.pending > 0 ? t("anki.sending", s.pending) : t("anki.up"))
    : t({ squatted: "anki.squatted", new: "anki.new" }[state] || "anki.closed");
  const sub = b.querySelector(".anki-sub");
  sub.hidden = s.up || !(s.pending > 0);
  sub.textContent = sub.hidden ? "" : t("anki.queued", s.pending);
  b.title = t(state === "up" ? "tip.anki_up" : state === "new" ? "tip.anki_new" : "tip.anki_badge");
  b.dataset.reason = s.reason || "";
  refreshDegraded();
}

// Say what is broken. Without this, someone with the translator down sees the
// cards with no translation and assumes the app is like that, and nobody
// reports what they think is normal.
// Not over a video of another page: it would cover the picture. Closed, it doesn't
// come back until what is wrong is something else.
const DEG_CLOSED = "lm-notice-closed";
async function refreshDegraded() {
  if (EMBED) return;
  const h = await api("/api/health").catch(() => null);
  if (h) showNotices(h);
}
function showNotices(h) {
  const list = (h.degraded || []).map((msg, i) => {
    const [key, code] = h.degraded_keys?.[i] || [];
    return key ? t(key, langName(code)) : msg;
  });
  const box = $("degraded"), what = JSON.stringify(h.degraded || []);
  let closed = null;
  try { closed = localStorage.getItem(DEG_CLOSED); } catch (e) { /* private window */ }
  box.dataset.what = what;
  box.hidden = !list.length || closed === what;
  if (!list.length) return;
  $("degraded-msg").textContent = list.length === 1
    ? list[0] : t("deg.several", list.length);
  box.title = list.join("\n");
}
// Import the vocabulary you already know from another tool. Without this,
// someone coming from Migaku with 8000 words sees their first video all red.
// Try the loop without looking for content or waiting for Whisper.
async function startSample(b) {
  if (GUIDE.st && !langReady() && !GUIDE.busy) { openGuide("lang"); return; }
  b.disabled = true;
  toast(t("sample.building"), "ok");
  const r = await api("/api/sessions/sample", { method: "POST",
    body: JSON.stringify({ title: t("sample.title", activeLangName()) }) }).catch(() => null);
  b.disabled = false;
  if (!r || r.error) { toast(errMsg(r, t("sample.err")), "err"); return; }
  await loadSessions();
  openSession(r.session_id, { start: 0.1 });      // on the first line, so there are words already
}

// In the sample, one prompt at a time: what to do and, with the first
// card, where it is. `r` is what the server answered when making it.
function sampleTip(r = null) {
  const on = SESSION?.srt_source === "sample" && !(r && GUIDE.st?.has_cards);
  $("sample-tip").hidden = !on;
  if (!on) return;
  $("sample-tip-msg").textContent = !r ? t("sample.tip", guideKey())
    : r.sent_now ? t("sample.sent", (SETTINGS?.deck || "").replaceAll("::", " → ")) : t("sample.queued");
  $("sample-tip-do").hidden = !r || !!r.sent_now;
}
$("sample-tip-do").onclick = () => openGuide("anki");
$("sample-btn").onclick = () => startSample($("sample-btn"));
$("tut-sample").onclick = () => startSample($("tut-sample"));

$("seed-file").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  e.target.value = "";
  const st = $("seedfile-status");
  st.textContent = t("seedfile.working");
  const fd = new FormData();
  fd.append("file", f);
  const r = await fetch("/api/words/import-list", { method: "POST", body: fd })
    .then((x) => x.json()).catch(() => null);
  if (!r || r.error) { st.textContent = errMsg(r, t("seedfile.err")); return; }
  st.textContent = t("seedfile.done", r.marked, r.read, r.skipped);
  toast(t("seedfile.done", r.marked, r.read, r.skipped), "ok");
  refreshLevel();
};

// .apkg: cards without AnkiConnect (also for AnkiDroid and AnkiMobile).
// Ask first how many there are: an empty download or a 404 can't be seen.
$("set-apkg").onclick = async () => {
  const pending = $("set-apkg-pending").checked;
  const c = await api("/api/cards/counts").catch(() => null);
  const n = c ? (pending ? c.pending : c.all) : 0;
  if (!n) { toast(t(pending ? "apkg.none_pending" : "apkg.none"), "err"); return; }
  const a = document.createElement("a");
  a.href = "/api/cards/export.apkg" + (pending ? "" : "?all=1");
  a.download = `linguaminer-${new Date().toISOString().slice(0, 10)}.apkg`;
  document.body.appendChild(a); a.click(); a.remove();
  toast(t("apkg.done", n), "ok");
};

$("degraded-hide").onclick = () => {
  $("degraded").hidden = true;
  try { localStorage.setItem(DEG_CLOSED, $("degraded").dataset.what); } catch (e) { /* private window */ }
};
$("degraded-report").onclick = async () => {
  const h = await api("/api/health").catch(() => null);
  const what = (h?.degraded || []).join("; ");
  const r = await api("/api/diagnostics?extra=" + encodeURIComponent(what));
  if (r?.issue_url) window.open(r.issue_url, "_blank", "noopener");
};
// when green it goes to Settings → Anki; never connected yet, to its guide
// step; otherwise, to the port dialog
$("anki-badge").onclick = () => {
  if ($("anki-badge").dataset.state === "up") {
    showPage("ajustes", { push: true, section: "anki" });
    sbStep("choose");                   // it's in the sidebar: choosing it closes it if it's on top
    return;
  }
  if ($("anki-badge").dataset.state === "new") { sbStep("choose"); openGuide("anki"); return; }
  const reason = $("anki-badge").dataset.reason;
  $("port-msg").textContent = reason === "squatted"
    ? t("port.msg_squatted")
    : t("port.msg_auto");
  $("port-input").value = "";
  $("port-dlg").showModal();
};
$("port-dlg").addEventListener("close", async () => {
  if ($("port-dlg").returnValue !== "ok") return;
  const v = $("port-input").value.trim();
  const port = v === "" ? null : parseInt(v, 10);
  const r = await api("/api/anki/port", { method: "POST", body: JSON.stringify({ port }) });
  toast(r.port ? t("ts.anki_port", r.port) : t("ts.anki_none"), r.port ? "ok" : "err");
  refreshAnki();
});
// not when embedded: the LinguaMiner window already empties the queue
if (!EMBED) setInterval(async () => {
  await api("/api/anki/flush", { method: "POST" }).catch(() => {});
  refreshAnki();
}, 15000);

// Migaku style: states follow your real progress in Anki (interval >= 21d -> known)
async function syncStatuses() {
  const r = await api("/api/anki/sync-statuses", { method: "POST" }).catch(() => null);
  if (r && r.synced > 0 && SESSION) {
    const s = await api("/api/sessions/" + SESSION.id);
    STATUS = s.word_statuses || {};
    renderSegs(); renderOverlay(); updateComp();
    toast(t("ts.synced", r.synced));
  }
}
// every 10 min and on returning to the window: asking cardsInfo for ALL cards
// every minute was needless hammering of Anki (and worse with guests).
setInterval(syncStatuses, 600000);
window.addEventListener("focus", () => syncStatuses());

// ---------- library ----------
const SRC_LABEL = () => ({ whisper: "Whisper", srt: "SRT", youtube_subs: t("src.yt"), youtube_auto: t("src.yt_auto"), none: t("src.none"), track: t("src.track"), sample: t("src.sample"), "asbplayer-disney": "asbplayer", netflix: "Netflix", disney: "Disney+", web: t("src.web"), "-": "—" });

// source badge (top left of the thumbnail)
function sourceBadge(s) {
  const p = (s.film_page || s.page_url || "").toLowerCase();
  if (s.source_type === "stream" && p.includes("youtube")) return { t: "YouTube", c: "yt" };
  if (s.source_type === "stream" && (p.includes("3cat") || p.includes("ccma"))) return { t: "3cat", c: "tv" };
  if (s.source_type === "stream") return { t: t("lib.stream"), c: "st" };
  if (s.source_type === "youtube") return { t: "YouTube", c: "yt" };
  if (s.source_type === "url") return { t: t("lib.link"), c: "st" };
  if (s.source_type === "text") return { t: t("lib.book"), c: "txt" };
  // the video of any other page: its site
  if (s.source_type === "asbplayer" && p) return { t: p.replace(/^https?:\/\/(www\.)?/, "").replace(/[/:?#].*$/, ""), c: "st" };
  if (s.source_type === "asbplayer")
    return { t: ["asbplayer-disney", "disney"].includes(s.srt_source) ? "Disney+" : "Netflix", c: "tv" };
  return { t: t("lib.local"), c: "loc" };
}

function fmtTime(t) {
  const m = Math.floor(t / 60), s = Math.floor(t % 60);
  const h = Math.floor(m / 60);
  return h ? `${h}:${String(m % 60).padStart(2, "0")}:${String(s).padStart(2, "0")}`
           : `${m}:${String(s).padStart(2, "0")}`;
}

function renderSessionCards(box, list) {
  box.innerHTML = list.map((s) => `
    <article class="scard" data-id="${s.id}">
      <div class="thumb" style="${s.thumb ? `background-image:url('${s.thumb}')` : ""}">
        ${s.thumb ? "" : `<svg class="ic thumb-ph"><use href="#i-${s.source_type === "asbplayer" ? "tv" : "folder"}"/></svg>`}
        <span class="src-badge src-${sourceBadge(s).c}">${esc(sourceBadge(s).t)}</span>
        ${onSite(s) && s.srt_source !== "none" ? `<button class="scard-read" title="${esc(t("lib.lines"))}" aria-label="${esc(t("lib.lines"))}"><svg class="ic"><use href="#i-captions"/></svg></button>` : ""}
        <button class="scard-del" title="${esc(t("lib.delete"))}" aria-label="${esc(t("lib.delete"))}"><svg class="ic"><use href="#i-trash"/></svg></button>
        ${s.duration_secs ? `<span class="dur">${s.source_type === "text"
            ? t("lib.sentences", Math.round(s.duration_secs))
            : fmtTime(s.duration_secs)}</span>` : ""}
        ${videoPos(s) && s.duration_secs ? `<span class="resume-bar" style="width:${Math.min(100, videoPos(s) / s.duration_secs * 100).toFixed(1)}%"></span>` : ""}
      </div>
      <div class="scard-body">
        <div class="scard-title" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="scard-sub">${[
          s.comp_pct !== null && s.comp_pct !== undefined ? `<span class="n-known">${t("pill.known", s.comp_pct)}</span>` : "",
          s.new_words || (s.new_words === 0 && box.dataset.sort === "fresh") ? `<span class="n-new">${t("pill.new", s.new_words)}</span>` : "",
          SRC_LABEL()[s.srt_source] ?? s.srt_source,
        ].filter(Boolean).join(", ")}</div>
      </div>
    </article>`).join("");
  for (const card of box.children) {
    card.onclick = () => keepGo(card.dataset.id);
    const read = card.querySelector(".scard-read"), del = card.querySelector(".scard-del");
    if (read) read.onclick = (e) => { e.stopPropagation(); openSession(card.dataset.id); };
    del.onclick = (e) => {
      e.stopPropagation();                 // don't open the session on delete
      deleteSession(card.dataset.id, card.querySelector(".scard-title").textContent);
    };
  }
}

async function loadSessions() {
  renderLibrary(await api("/api/sessions"));
  refreshWatch();
  syncSampleCta();
  refreshOnboarding();
}

// The films over a page go on in Chrome: on coming back to this window, where they are now.
// A moment later, so as not to take away what is being clicked.
async function refreshLibrary() {
  if (VIEW !== "list") return;            // closing the session brings it
  const all = await api("/api/sessions").catch(() => null);
  if (VIEW !== "list" || !Array.isArray(all) || JSON.stringify(all) === LIB_SEEN) return;
  renderLibrary(all);
  syncSampleCta();
}
if (!EMBED) window.addEventListener("focus", () => setTimeout(refreshLibrary, 300));

function renderLibrary(all) {
  LIB_SEEN = JSON.stringify(all);
  renderBooks(all.filter((s) => s.source_type === "text"));      // in Reader
  const list = LIB = all.filter((s) => s.source_type !== "text");
  renderVideos();
  renderKeep();
  const episodes = list.filter((s) => s.source_type === "asbplayer");   // on Netflix too
  renderSessionCards($("nf-episodes"), episodes);
  $("nf-episodes-sec").hidden = episodes.length === 0;
  $("library-empty").hidden = list.length > 0;
  $("yours-h").hidden = list.length === 0;
  $("lib-search-sec").hidden = all.length === 0;        // search the books too
}

// the sample only makes sense with an empty library, and only where there are
// validated sentences for that language. At startup, sessions and settings
// arrive in any order: decide every time either of the two arrives
// (when only the sessions were checked, the button was missing on first run)
function syncSampleCta() {
  // without its language downloaded, the sample's words would have no meaning
  $("sample-cta").hidden = !($("library-empty").hidden === false && SETTINGS?.has_sample
    && (!GUIDE.st || langReady()));
  syncLibraryPrimary();
}

// ---------- any page with a player: the main way in ----------
// The extension is only seen once it opens over a video. Whoever has episodes has had it
// working; from another machine it can't be installed.
async function refreshWatch() {
  if (EMBED || !SETTINGS) return;        // the sessions can arrive first
  const st = await api("/api/netflix/guide").catch(() => null);
  if (!st || st.error) return;
  $("ext-notice").hidden = !st.here || st.ext || st.episodes > 0 || SETTINGS.ext_notice === false;
  syncLibraryPrimary();
}
$("wa-netflix").onclick = () => openSite("netflix");
$("wa-disney").onclick = () => openSite("disney");
$("ext-install").onclick = () => { showPage("netflix", { push: true }); $("nfp-guide").onclick(); };
$("ext-notice-close").onclick = () => {
  $("ext-notice").hidden = true;
  syncLibraryPrimary();
  guideSave({ ext_notice: false });
};
// they come back from Chrome with the extension working
window.addEventListener("focus", () => {
  if (PAGE === "biblioteca" && !$("ext-notice").hidden) refreshWatch();
});

// Only one filled button in the library, by priority: the sample, the first-run
// download and the extension. A link or a file is never the main one.
function syncLibraryPrimary() {
  const sampleShown = !$("sample-cta").hidden;
  const dlShown = !$("onboarding").hidden && !$("onb-download").hidden;
  // "Try it with a sample" stays filled: it only shows when it is the main action
  $("onb-download").classList.toggle("primary", !sampleShown);
  const resumeShown = !$("onb-resume").hidden && !langReady();
  $("onb-resume-do").classList.toggle("primary", resumeShown);
  $("ext-install").classList.toggle("primary", !sampleShown && !dlShown && !resumeShown);
}

async function deleteSession(sid, title) {
  if (!confirm(t("lib.delete_confirm", title))) return;
  const r = await api("/api/sessions/" + sid, { method: "DELETE" }).catch(() => null);
  if (r && r.ok) { toast(t("lib.deleted")); loadSessions(); }
  else toast(t("lib.delete_err"), "err");
}

// ---------- subtitle search ----------
let SEARCH_TIMER = null;
$("lib-search").oninput = () => {
  clearTimeout(SEARCH_TIMER);
  SEARCH_TIMER = setTimeout(runSearch, 250);
};
$("lib-search").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { $("lib-search").value = ""; runSearch(); }
});

async function runSearch() {
  const q = $("lib-search").value.trim();
  const box = $("search-results");
  if (q.length < 2) {
    box.hidden = true; box.innerHTML = "";
    delete $("app").dataset.search;
    $("session-list").hidden = false;
    return;
  }
  const r = await api("/api/search?q=" + encodeURIComponent(q)).catch(() => null);
  const results = (r && r.results) || [];
  $("app").dataset.search = "on";       // what was found, at the top and alone
  $("session-list").hidden = true;
  box.hidden = false;
  if (!results.length) {
    box.innerHTML = `<p class="dim search-none">${esc(t("search.none", q))}</p>`;
    return;
  }
  const re = new RegExp("(" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig");
  const total = results.reduce((n, g) => n + g.hits.length, 0);
  box.innerHTML =
    `<p class="dim search-count">${t("search.count", total, results.length)}</p>` +
    results.map((g) => `
      <div class="search-group">
        <div class="search-gt">${esc(sourceBadge(g).t)} · ${esc(g.title)}</div>
        ${g.hits.map((h) => `
          <button class="search-hit" data-sid="${g.session_id}" data-seg="${h.index}" data-start="${h.start}">
            <span class="search-ts">${fmtTime(h.start)}</span>
            <span class="search-tx">${esc(h.text).replace(re, "<mark>$1</mark>")}</span>
          </button>`).join("")}
      </div>`).join("");
  for (const b of box.querySelectorAll(".search-hit"))
    b.onclick = () => openSession(b.dataset.sid, { seg: +b.dataset.seg, start: +b.dataset.start });
}

// ---------- first-run wizard ----------
// resolved when painting, not on load: as a fixed object it would stay in
// whatever language was active at startup
const onbLabel = (k) => [t("onb." + k), t("onb." + k + "_hint")];
const ONB_ORDER = ["ffmpeg", "translator", "dictionary", "forms", "spacy", "anki", "tts", "espeak"];
const ONB_OPTIONAL = new Set(["espeak", "tts"]);
let ONB_DISMISSED = false;
async function refreshOnboarding() {
  const s = await api("/api/setup-status").catch(() => null);
  if (!s) { syncLibraryPrimary(); return; }
  if (s.job && s.job !== GUIDE.job) followSetup(s.job);   // the page was reloaded mid-download
  const guided = await syncGuide(s);      // the first time, one step per screen
  paintLangMenu();                        // what is downloaded counts as chosen
  // Someone who already uses the app is only told what's missing for it to work:
  // the language or ffmpeg. That Anki is closed is already shown in the sidebar.
  const needsDl = !langReady(s);
  const show = guided || (!ONB_DISMISSED && s.has_sessions && (needsDl || !s.checks.ffmpeg));
  $("onboarding").hidden = !show;
  syncResume();
  $("onb-list").hidden = guided;
  $("onb-title").textContent = t(guided ? "onb.title" : "onb.missing_t");
  if (!show || guided) { syncLibraryPrimary(); return; }
  $("onb-msg").textContent = t(needsDl ? "onb.lang_missing" : "onb.ffmpeg_missing");
  $("onb-checks").innerHTML = ONB_ORDER.map((k) => {
    const ok = s.checks[k];
    const [label, hint] = onbLabel(k);
    const dot = ok ? "ok" : (ONB_OPTIONAL.has(k) ? "opt" : "warn");
    return `<li class="${ok ? "ok" : ""}"><span><span class="onb-dot ${dot}"></span>${label}</span>${ok ? "" : `<small>${hint}</small>`}</li>`;
  }).join("");
  $("onb-download").hidden = !needsDl;
  $("onb-download").disabled = GUIDE.busy;
  syncLibraryPrimary();
}

// Closed the guide halfway, or left to add their video: where to come back in.
function syncResume() {
  const st = GUIDE.st;
  $("onb-resume").hidden = !($("onboarding").hidden && st && !st.has_sessions
    && (GUIDE.away || !langReady()));
  syncSampleCta();
}

async function setupDownload() {
  const r = await api("/api/setup/download", { method: "POST" }).catch(() => null);
  if (!r?.job_id) { toast(errMsg(r, t("err.net")), "err"); return; }
  await followSetup(r.job_id);
}

async function followSetup(jid) {
  GUIDE.job = jid; GUIDE.busy = true;
  if (!$("guide").hidden) renderGuide();
  let res = null;
  try { res = await pollJob(jid, t("job.downloading")); } finally { GUIDE.busy = false; }
  if (res) toast(t(res.spacy === false ? "ts.dl_no_model" : "ts.dl_done"), res.spacy === false ? "err" : "ok");
  refreshAnki();                          // the failure strip, without what's already there
  refreshOnboarding();
}
$("onb-download").onclick = setupDownload;
$("onb-recheck").onclick = () => { refreshAnki(); refreshOnboarding(); };
$("onb-dismiss").onclick = () => {
  ONB_DISMISSED = true; $("onboarding").hidden = true; syncLibraryPrimary();
  closeGuide(); syncResume();
};
initGuide();

$("file-input").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  const r = await uploadWithProgress("/api/sessions/upload", fd).catch(() => null);
  e.target.value = "";
  if (!r || r.error) { showProgress(1, errMsg(r, t("job.upload_err")), true); return; }
  const res = await pollJob(r.job_id, t("job.processing"));
  if (res) openNew(res.session_id);
};

$("yt-btn").onclick = async () => {
  const url = $("yt-url").value.trim();
  if (!url) return;
  const { job_id } = await api("/api/sessions/youtube", { method: "POST", body: JSON.stringify({ url }) });
  const res = await pollJob(job_id, t("job.yt"));
  if (res) openNew(res.session_id);
};

$("url-btn").onclick = async () => {
  const url = $("yt-url").value.trim();
  if (!url) return;
  const r = await api("/api/sessions/stream", { method: "POST", body: JSON.stringify({ url }) });
  if (r.error) { showProgress(1, errMsg(r), true); return; }
  const res = await pollJob(r.job_id, t("job.resolving"));
  if (res) openNew(res.session_id);
};

// From the overlay over a page, "Open it in LinguaMiner": the link waits in the app,
// and whoever takes it is the only one. From there on, like one pasted by hand.
async function openLink(id) {
  const r = await api("/api/streaming/link/take", { method: "POST", body: JSON.stringify({ id }) }).catch(() => null);
  if (!r || !r.url) return;
  showPage("biblioteca", { push: true });
  $("yt-url").value = r.url;
  $("url-btn").onclick();
}

// ---------- jobs (global progress, visible on the home page too) ----------
function showProgress(v, msg, isError = false) {
  const pill = $("progress-pill");
  pill.hidden = false;
  pill.classList.toggle("err", isError);
  $("gp-bar").hidden = isError;
  // with nothing to measure yet it moves without a figure: a 0 that lasts looks hung
  if (v < 0) $("gp-bar").removeAttribute("value"); else $("gp-bar").value = v || 0;
  $("gp-msg").textContent = msg || "";
  $("gp-close").hidden = !isError;   // can only be closed in the error state
}
function hideProgress() {
  $("progress-pill").hidden = true;
  $("progress-pill").classList.remove("err", "stays");
}
$("gp-close").onclick = hideProgress;

// The server sends key + arguments as well as the text. Translating here is the
// only thing that makes the bar speak your language: `j.message` always comes
// in Spanish, and it was what you stared at during the minutes of a
// transcription. With no key (an error with the exception text) the text is shown as is.
// Same as jobMsg, for error responses: the server sends
// error_key + error_args as well as the Spanish text. With no key (an internal
// failure) the text is shown, which is better than nothing.
function errMsg(r, porDefecto = "") {
  if (!r) return APP_GONE ? t("err.app_gone") : porDefecto;
  if (r.error_key) return t(r.error_key, ...(r.error_args || []));
  return r.error || porDefecto;
}

function jobMsg(j, label) {
  if (j.key) return t(j.key, ...(j.args || []));
  return j.message || label;
}

// Time left from this machine's real pace, not from a fixed figure: an old
// laptop and a new Mac differ several times over. Only for tasks that advance
// steadily (transcribing); downloads in phases jump.
function etaText(start, p) {
  if (!start || p - start.p < 0.01) return "";
  const rate = (p - start.p) / (Date.now() - start.t);      // fraction per ms
  const min = Math.round((1 - p) / rate / 60000);
  return " · " + (min < 1 ? t("job.eta_short") : t("job.eta", min));
}

const inFilm = (j) => (j.key || "").startsWith("job.live");

async function pollJob(jid, label, { eta = false, onTick = null, say = jobMsg } = {}) {
  showProgress(0, label);
  let start = null;
  while (true) {
    const j = await api("/api/jobs/" + jid).catch(() => null);
    if (!j || j.error) {                 // server restarted: the job is gone
      showProgress(1, t("job.lost"), true);
      return null;
    }
    const p = j.progress || 0;
    // the pace is measured once there is real progress (after loading the model), and
    // again when what is counted is another thing: the first lines, what is left of the
    // film, the rest of it; or when it is counted from somewhere else, after a jump
    const film = inFilm(j) && j.key;
    if (start && (start.film !== film || p < start.p)) start = null;
    if (eta && !start && (film || p >= 0.03)) start = { p, film, t: Date.now() };
    const left = eta ? etaText(start, p) : "", what = say(j, label);
    showProgress(p, left ? what.replace(/\.$/, "") + left : what);
    // onTick can return false to stop following (another session is open)
    if (onTick && onTick(j) === false) return null;
    if (j.status === "done") { hideProgress(); return j.result; }
    if (j.status === "error") {
      // persistent error in the pill (not a toast that vanishes)
      showProgress(1, jobMsg(j, t("job.failed")), true);
      return null;
    }
    await new Promise((r) => setTimeout(r, 800));
  }
}

// upload with a real percentage (fetch doesn't expose upload progress)
function uploadWithProgress(url, fd) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", url);
    x.upload.onprogress = (e) => {
      if (e.lengthComputable)
        showProgress(e.loaded / e.total,
          t("job.uploading", Math.round((100 * e.loaded) / e.total)));
    };
    x.onload = () => { try { resolve(JSON.parse(x.responseText)); } catch (err) { reject(err); } };
    x.onerror = () => reject(new Error(t("err.net")));
    x.send(fd);
  });
}

// ---------- session ----------
let PENDING_SEEK = 0;                    // resume / jump from search
// The word window lives inside the player so it can be seen with the video in
// full screen (outside the full-screen element nothing is painted). But in the
// reader the player is hidden, and the window with it: it "opened" at 0×0
// pixels. It moves to the reader and back.
const FLOATERS = ["word-pop"].map((id) => {
  const el = $(id);
  return { el, parent: el.parentNode, next: el.nextSibling };
});
let FLOAT_READER = false;
function placeFloaters(inReader) {
  FLOAT_READER = inReader;
  for (const f of FLOATERS) {
    if (inReader) $("reader").append(f.el);
    else if (f.el.parentNode !== f.parent) f.parent.insertBefore(f.el, f.next);
  }
  placeCard();
}

// ---------- the card editor ----------
// It lives in the column (#side-panel). It floats only where the column isn't
// painted: in the reader (it has none) and in full screen (real or fake: only
// #video-col is painted).
let CARD_SAVE = null;       // { mode, shown }: what was there before it was opened in the column
function cardHost() {
  if (FLOAT_READER) return $("reader");
  if (document.fullscreenElement || $("video-col").classList.contains("fake-fs")) return $("video-col");
  return $("side-panel");
}
const cardHome = () => $("card-panel").parentNode === $("side-panel");   // closed or open
const cardInColumn = () => !$("card-panel").hidden && cardHome();
// Puts the open editor in its place. Called on opening it and on every change of
// host (text session, entering or leaving full screen): idempotent.
function placeCard() {
  const card = $("card-panel");
  if (card.hidden) return;
  const host = cardHost();
  if (card.parentNode !== host) host.append(card);
  if (host === $("side-panel")) {
    const entering = !CARD_SAVE;        // entering the column now (opening, or coming back from full screen)
    if (entering) CARD_SAVE = { mode: PANEL_MODE === "card" ? PANEL_TAB : PANEL_MODE, shown: columnShown() };
    showColumn();
    setPanelMode("card");
    if (entering) cardToTop();          // only on entry: repeated, it won't move someone typing lower down
  } else if (CARD_SAVE) {
    restoreColumn();                    // floating: the column goes back as it was
  }
}
// #side-panel has scroll-behavior: smooth; the editor must appear at the top, not glide
function cardToTop() {
  $("side-panel").scrollTo({ top: 0, behavior: "instant" });
}
function restoreColumn() {
  const s = CARD_SAVE;
  CARD_SAVE = null;
  if (!s) return;
  if (s.shown) showColumn(); else hideColumn();
  const mode = s.mode === "empty" && SEGS.length ? PANEL_TAB : s.mode;
  setPanelMode(mode);
  if (mode === "empty") renderEmpty();
  if (mode === "subs") scrollBrowserTo(CUR);
}
function openCard() {
  const card = $("card-panel");
  const was = !card.hidden;             // "‹+" / "+›" reopen it while already open
  card.hidden = false;
  HOVER_MUTE = { x: PTR.x, y: PTR.y };     // the line shifts: the word left underneath doesn't open by itself
  placeCard();
  if (was) return;
  // below 760 px the column goes under the video: bring the column into view (not
  // the card, taller than it: it would scroll the column to the end of the editor)
  if (cardInColumn() && !EMBED && window.matchMedia("(max-width: 759.98px)").matches)
    $("side-panel").scrollIntoView({ block: "nearest" });
}
function closeCard() {
  const card = $("card-panel");
  if (card.hidden) return;
  card.hidden = true;
  const s = CARD_SAVE;
  if (s) restoreColumn();
}
// the editor's column is never left unpainted while the editor is open
function keepCardPainted() {
  if (cardInColumn() && !columnShown()) showColumn();
}

// ---------- transcribing while watching ----------
// MINING counts how many previews / mines are in flight: meanwhile the list of
// lines can't change (the index was already sent, the panel doesn't exist yet).
let MINING = 0;
const popupsOpen = () => MINING > 0 || !$("word-pop").hidden || !$("card-panel").hidden;

// Up to where there are lines, when the video is already past them; if not, "".
function linesBehind() {
  if (CUR >= 0 || !SEGS.length) return "";
  let done = [];
  try { done = JSON.parse(SESSION.whisper_done || "[]"); } catch (e) { /* without it, nothing to say */ }
  const now = lineAt(V.currentTime), before = done.filter((c) => c[1] <= now).pop();
  return !before || done.some((c) => c[0] <= now && now < c[1]) ? "" : fmtTime(filmAt(before[1]));
}
const backKey = () => ((SETTINGS?.keymap || DEFAULT_KEYMAP).prev || "←").toUpperCase();

// Follows the open session's transcription job and, every time a chunk is
// saved (rev), repositions the lines without touching the video.
async function followLive(sid, jid, label) {
  if (LIVE && LIVE.jid === jid && LIVE.sid === sid) return;   // already followed
  const me = LIVE = { sid, jid, rev: 0, dirty: false, busy: false };
  if (!SEGS.length) renderSegs();                // "the first lines are coming…"
  // lines for what has already gone by don't show: unsaid, it looks as if nothing worked
  const say = (j, l) => {
    const upTo = inFilm(j) && LIVE === me && SESSION?.id === sid ? linesBehind() : "";
    $("progress-pill").classList.toggle("stays", !!upTo);
    return upTo ? t("job.behind", upTo, backKey()) : jobMsg(j, l);
  };
  const res = await pollJob(jid, label, { eta: true, say, onTick: (j) => {
    if (LIVE !== me || SESSION?.id !== sid) return false;
    if (j.rev !== undefined && j.rev !== me.rev) { me.rev = j.rev; me.dirty = true; }
    // with the popup or the editor open, wait for the next round
    if (me.dirty && !me.busy && !popupsOpen()) {
      me.dirty = false; me.busy = true;          // a new rev during the reload repeats it
      refreshTranscript().then((ok) => { if (!ok) me.dirty = true; })
        .catch(() => { me.dirty = true; })
        .finally(() => { me.busy = false; });
    }
  } });
  if (LIVE !== me) { if (!LIVE) hideProgress(); return res; }
  // end (or error: what was saved up to there is shown too): last reload
  for (let n = 0; n < 5 && LIVE === me && SESSION?.id === sid; n++) {
    while (popupsOpen() || me.busy) await new Promise((r) => setTimeout(r, 300));
    if (LIVE !== me || SESSION?.id !== sid) break;
    if (await refreshTranscript()) break;       // false: a popup opened in between
  }
  if (LIVE === me) {
    LIVE = null;
    if (!SEGS.length) renderSegs();
    const now = lineAt(V.currentTime);
    if (res && CUR < 0 && SEGS.length && SEGS.every((g) => g.end < now)) toast(t("job.live_done", backKey()));
  }
  return res;
}

// Rereads the session and swaps in the new lines. Repositions the active one by
// its start (earlier lines arrive and the numbers shift). Doesn't touch the video.
async function refreshTranscript() {
  const sid = SESSION?.id;
  if (!sid) return false;
  const gen = SEG_GEN;
  const s = await api("/api/sessions/" + sid).catch(() => null);
  if (!s || s.error || SESSION?.id !== sid) return false;
  if (SEG_GEN !== gen) return false;            // session was reopened (e.g. own .srt): don't overwrite it
  if (popupsOpen()) return false;               // opened while being read
  clearTimeout(HOVER_TIMER);                    // a pending hover would point at another line
  const map = SegMap.remap(SEGS, s.transcript);
  const cur = CUR >= 0 ? map(CUR) : -1;
  if (HOVER) { const h = map(HOVER.segIndex); HOVER = h < 0 ? null : { ...HOVER, segIndex: h }; }
  // other lines come without the offset of the ones before; a change on its way stays
  if (!SYNC_SAVE) setSync(s.sub_offset ?? OFFSET, s.sub_rate ?? RATE);
  for (const f of ["transcript", "srt_source", "model_size", "whisper_done", "live_job", "kept", "language", "seems"])
    SESSION[f] = s[f];
  SEGS = s.transcript; CUR = DICT ? dictLines(cur) : cur; SEG_GEN++;
  for (const k in ES_CACHE) delete ES_CACHE[k];
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  const base = SETTINGS?.base_language_effective || "es";
  SEGS.forEach((seg, i) => {
    if (seg.text_es && (seg.es_b || "es") === base) ES_CACHE[i] = seg.text_es;
  });
  renderSegs(); renderSeekMarks(); updateComp(); renderOverlay();
  otherLanguage();                 // there may be enough of them now to know (other-language.js)
  scrollBrowserTo(CUR);
  // among other lines the one of before isn't there; and in pause no time goes by to look
  if (CUR < 0 && V.paused) V.dispatchEvent(new Event("timeupdate"));
  return true;
}

// opts.reload: repaint the open session without changing page or touching the
// history (a change in Settings, your own subtitles).
// opts.fromHistory: Back or Forward opens it, and those already have their entry.
async function openSession(sid, opts = {}) {
  const s = await api("/api/sessions/" + sid);
  // Back can lead to an already deleted session
  if (!s || s.error) { toast(errMsg(s), "err"); return; }
  stopDict();
  if (s.id !== SESSION?.id) { resetSync(); if (!EMBED) osClose(); TRACKS = null; watchEnd(null); }
  resetBest();
  if (s.id !== SESSION?.id) closeCard();   // another session: its card no longer applies (the same one, reloaded, keeps it)
  SESSION = s; SEGS = s.transcript; STATUS = s.word_statuses || {};
  CUR = -1; POP = null; HOVER = null; PINNED = false; $("word-pop").hidden = true;
  if (!opts.reload) HIDE_CA = false;       // another video starts with the line in view
  LIVE = null; SEG_GEN++;               // following of another session (or this one) is cut
  setSync(s.sub_offset || 0, s.sub_rate || 1);          // each film, as it was left
  // where to jump on load: searched line > resume where left off > start
  PENDING_SEEK = 0;
  if (opts.start != null && !isNaN(opts.start)) {
    // by the start: if a window arrived after the search, the number is no longer valid
    const hit = SEGS.find((g) => Math.abs(g.start - opts.start) <= 0.001);
    PENDING_SEEK = filmAt(hit ? hit.start : opts.start);
  } else if (opts.seg != null && SEGS[opts.seg]) PENDING_SEEK = filmAt(SEGS[opts.seg].start);
  else {
    const rp = s.resume_pos || 0;
    if (rp > 5 && rp < (s.duration_secs || 0) - 15) PENDING_SEEK = rp;
  }
  for (const k in ES_CACHE) delete ES_CACHE[k];
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  // only the translation cache of the active base language is usable (it is the
  // old one if unmarked); another base re-translates it on demand
  const base = SETTINGS?.base_language_effective || "es";
  SEGS.forEach((seg, i) => {
    if (seg.text_es && (seg.es_b || "es") === base) ES_CACHE[i] = seg.text_es;
  });
  // text sessions have no video: they go to the reader, not to the player.
  // Netflix (asbplayer) doesn't either: the video is in Chrome, subtitles here.
  // Unless embedded over Netflix: there the player drives that video.
  const lector = !EMBED && (s.source_type === "text" || s.source_type === "asbplayer");
  placeFloaters(lector);
  otherLanguage();
  if (lector) {
    stopPlayback();                     // we came from a video: turn it off
    // each page shows its own: Reader, the book; Library, its list
    $("home").hidden = false; $("player").hidden = true;
    $("books").hidden = true; $("reader").hidden = false;
    READ_ONE = -1;                      // each book starts in page mode
    $("reader-mode").classList.remove("on");
    $("reader-say").hidden = true;
    $("reader-auto").hidden = false;
    $("reader-auto-cb").checked = !!SETTINGS?.reader_mark_known;
    $("reader-watch").hidden = !byExt();
    $("reader-nf").hidden = !isNF() || byExt();
    READ_PAGE = Math.floor((s.resume_pos || 0) / READ_PER_PAGE);
    if (opts.seg != null) READ_PAGE = Math.floor(opts.seg / READ_PER_PAGE);
    renderReader();
    enterSession("reader", opts);
    return;
  }
  $("home").hidden = true; $("player").hidden = false;
  $("books").hidden = false; $("reader").hidden = true;
  // before requesting the video, as until now: the player comes up at once, and
  // if the page changes while it loads, the entry is already in its place
  enterSession("player", opts);
  STALLS = [];
  if (EMBED) {
    PENDING_SEEK = 0;                   // Netflix already resumes by itself: don't move it
  } else if (s.source_type === "stream") {
    await loadStreamUrl(sid, 0);        // fresh URL (yt-dlp ones expire)
  } else {
    $("quality-btn").hidden = true;
    await setVideoSrc(s.media_url, s.is_hls);   // direct link (mp4 or HLS)
  }
  // default preferences from the settings
  const under = SETTINGS?.dual_default ?? DUAL;
  setDual(blurOn() || under);             // blurred, it's there to be asked for
  if (blurOn() && !under) ES_BROUGHT = { dual: false, hide: false };
  // over a page, the next episode goes on as the one before
  if (!EMBED || !EMBED_FILM) setAutopause(SETTINGS?.autopause_default ?? AUTOPAUSE);
  if (!EMBED) {                         // Netflix's speed is left alone
    const sp = SETTINGS?.speed_default ?? 1;
    $("video").playbackRate = sp;
    SPEED_IX = Math.max(0, SPEEDS.indexOf(sp));
    $("speed-btn").textContent = sp + "×";
  }
  if (!EMBED && !SEGS.length) showColumn();   // the transcribe offer has to be visible, also in a narrow window
  renderSegs();
  renderOverlay();
  renderSeekMarks();
  updateComp();
  sampleTip();
  syncStatuses();
  // transcription running (back to the session, page reload): hook back into it
  if (s.live_job) followLive(sid, s.live_job, t("job.tr_start"));
  loadTracks(sid);
}

// subtitle markers on the bar (Language Reactor style)
function renderSeekMarks() {
  const el = $("seek-marks");
  const dur = SESSION?.duration_secs || 0;
  if (!SEGS.length || dur <= 0) { el.innerHTML = ""; return; }
  // sample up to ~400 marks so as not to flood the DOM on long videos
  const step = Math.ceil(SEGS.length / 400);
  let html = "";
  for (let i = 0; i < SEGS.length; i += step) {
    const left = Math.min(100, (filmAt(SEGS[i].start) / dur) * 100);
    html += `<i style="left:${left.toFixed(3)}%"></i>`;
  }
  el.innerHTML = html;
}
// ---------- streaming (fresh URL + quality + auto-downgrade) ----------
let STREAM_HEIGHTS = [], STREAM_H = 0, STALLS = [];

// Play HLS (.m3u8) on any platform: Safari/WKWebView does it natively;
// Chrome/Firefox/Android need hls.js (loaded only if needed, vendored in
// /vendor to work offline and under the PWA's CSP).
let HLS = null, _hlsLib = null;
function ensureHls() {
  if (window.Hls) return Promise.resolve(window.Hls);
  if (!_hlsLib) _hlsLib = new Promise((res, rej) => {
    const sc = document.createElement("script");
    sc.src = "/vendor/hls.min.js";
    sc.onload = () => res(window.Hls); sc.onerror = rej;
    document.head.appendChild(sc);
  });
  return _hlsLib;
}
// Chrome (since ~v141) and WebView2 (the app window on Windows) answer "maybe"
// to application/vnd.apple.mpegurl, but their native HLS doesn't play every
// manifest: DW's gives MEDIA_ERR_SRC_NOT_SUPPORTED and the video stays at 0:00
// without a word. Native is only reliable in Safari/WKWebView.
const IS_CHROMIUM = /Chrome\/|Chromium\/|Edg\//.test(navigator.userAgent);
async function setVideoSrc(url, isHls) {
  if (HLS) { HLS.destroy(); HLS = null; }
  const wantHls = isHls || /\.m3u8(\?|$)/i.test(url || "");
  if (wantHls && (IS_CHROMIUM || !V.canPlayType("application/vnd.apple.mpegurl"))) {
    const Hls = await ensureHls().catch(() => null);
    if (Hls && Hls.isSupported()) {
      HLS = new Hls({ enableWorker: true, backBufferLength: 30 });
      HLS.on(Hls.Events.ERROR, (_e, d) => {
        if (d.fatal) showProgress(1, t("job.hls_err"), true);
      });
      HLS.loadSource(url); HLS.attachMedia(V);
      return;
    }
  }
  V.src = url;                            // native (Safari/WKWebView) or fallback
}

// Leaving the player without this left the video playing in the background and,
// with HLS, hls.js downloading segments forever. There are two ways out (back to
// the library and opening a book), so the shutdown lives in one place.
function stopPlayback() {
  try { V.pause(); } catch (e) {}
  if (HLS) { HLS.destroy(); HLS = null; }
  V.removeAttribute("src");
  try { V.load(); } catch (e) {}        // releases the buffer and cuts the download
}

async function loadStreamUrl(sid, height) {
  showProgress(0.5, t("ts.loading_video"));
  const r = await api(`/api/sessions/${sid}/stream-url?height=${height || 0}`);
  hideProgress();
  if (r.error) { showProgress(1, errMsg(r), true); return; }
  const at = V.currentTime || 0, playing = !V.paused;
  STREAM_HEIGHTS = r.is_hls ? [] : (r.heights || []);   // HLS: automatic ABR
  STREAM_H = r.height || 0;
  await setVideoSrc(r.url, r.is_hls);
  if (height) {   // quality change: keep the position
    V.addEventListener("loadedmetadata", () => {
      V.currentTime = at; if (playing) V.play();
    }, { once: true });
  }
  renderQualityMenu();
}

function renderQualityMenu() {
  const btn = $("quality-btn");
  if (STREAM_HEIGHTS.length < 2) { btn.hidden = true; return; }
  btn.hidden = false;
  btn.textContent = STREAM_H ? STREAM_H + "p" : "Auto";
  $("quality-menu").innerHTML = STREAM_HEIGHTS
    .slice().sort((a, b) => b.height - a.height)
    .map((h) => `<button data-h="${h.height}" class="${h.height === STREAM_H ? "on" : ""}">${esc(h.label)}</button>`).join("");
  for (const b of $("quality-menu").querySelectorAll("button"))
    b.onclick = () => { $("quality-menu").hidden = true; loadStreamUrl(SESSION.id, +b.dataset.h); };
}
$("quality-btn").onclick = () => { $("quality-menu").hidden = !$("quality-menu").hidden; };

// auto-downgrade: if it stalls repeatedly, drop one quality step
$("video").addEventListener("waiting", () => {
  if (SESSION?.source_type !== "stream" || STREAM_HEIGHTS.length < 2) return;
  const now = Date.now();
  STALLS = STALLS.filter((t) => now - t < 12000);
  STALLS.push(now);
  if (STALLS.length >= 3) {
    STALLS = [];
    const lower = STREAM_HEIGHTS.filter((h) => h.height < STREAM_H)
      .sort((a, b) => b.height - a.height)[0];
    if (lower) { toast(t("ts.quality_down", lower.label)); loadStreamUrl(SESSION.id, lower.height); }
  }
});

// Close the video or book and go back to the page it was opened from: "‹" and
// Back. Each view shuts down its own, as their two back buttons did.
function closeSession({ fromHistory = false } = {}) {
  closeCard();                          // in the reader too: would not be painted
  releaseFocus([$("player"), $("reader")]);
  if (VIEW === "player") {
    stopDict();
    saveResume(true);                   // remember where we left off (before releasing the src)
    LIVE = null;                        // stop following the transcription (it goes on in the server)
    stopPlayback();
    if (document.fullscreenElement) document.exitFullscreen();
    $("quality-menu").hidden = true; closeMoreMenu();
    setFakeFs(false);
    $("player").hidden = true;
    $("word-pop").hidden = true;
    hideLineToast();
    $("comp").hidden = true; $("rec-chip").hidden = true;
    $("lib-search").value = ""; $("search-results").hidden = true;
    $("session-list").hidden = false;   // back to a clean library
  } else if (VIEW === "reader") {
    $("reader").hidden = true;
    watchEnd(null);
    if (RD_AUDIO) { RD_AUDIO.pause(); RD_AUDIO = null; }
  }
  $("home").hidden = false; $("books").hidden = false;
  // no session: the history and whatever repaints (Settings, Anki) no longer see
  // it. The pending hover (180 ms) would open the window of a closed session.
  clearTimeout(HOVER_TIMER);
  SESSION = null;
  setView("list");
  sbStep("closeSession");
  if (!fromHistory) { showPage(ORIGIN); pushEntry(ORIGIN); }
  loadSessions();
}

$("transcribe-btn").onclick = async () => {
  const btn = $("transcribe-btn");
  if (btn.disabled) return;                 // a transcription is already running
  btn.disabled = true;
  try {
    const model = $("model-select").value;
    // large models take hours on CPU: nobody should find that out halfway
    if (!model.includes("small") && !confirm(t("tr.slow_confirm"))) return;
    // starts where the video is: Whisper works on the media clock, with no offset
    const start = Math.max(0, V.currentTime || 0);
    const r = await api(`/api/sessions/${SESSION.id}/transcribe`,
      { method: "POST", body: JSON.stringify({ model, start }) });
    if (r.error) { toast(errMsg(r), "err"); return; }
    if (r.already_running) toast(t("tr.already"));
    if (LIVE && LIVE.jid === r.job_id) return;     // already followed: no second loop
    REDO = !!REDO;                                 // its first lines take the place of the list of tracks
    await followLive(SESSION.id, r.job_id, t("job.tr_start"));
  } finally { btn.disabled = false; }
};

// ---------- the "More" menu ----------
// the pointer: while HOVER_MUTE is set, hovering a word doesn't open its card
let HOVER_MUTE = null;
const PTR = { x: 0, y: 0 };
document.addEventListener("mousemove", (e) => {
  PTR.x = e.clientX; PTR.y = e.clientY;
  if (HOVER_MUTE && (e.clientX !== HOVER_MUTE.x || e.clientY !== HOVER_MUTE.y)) HOVER_MUTE = null;
}, true);
const menuItems = () => [...$("more-menu").querySelectorAll("button:not([hidden]):not(:disabled)")]
  .filter((b) => !b.closest("[hidden]"));
function openMoreMenu() {
  $("tracks-btn").hidden = !TRACKS?.tracks.length;
  $("retranscribe-btn").disabled = !!(LIVE && LIVE.sid === SESSION?.id);   // already being transcribed
  $("retranscribe-btn").querySelector("span").textContent =
    t(!SEGS.length ? "pl.transcribe" : SESSION?.srt_source === "whisper" ? "pl.retranscribe" : "pl.transcribe_instead")
    + (SEGS.length ? "" : "…");
  // opens upwards: with a small video it doesn't fit whole and scrolls inside
  const top = inFullscreen() ? 0 : $("titlebar").getBoundingClientRect().bottom;
  $("more-menu").style.maxHeight =
    Math.max(120, $("more-btn").getBoundingClientRect().top - top - 14) + "px";
  setSync(OFFSET, RATE);                 // if they drift, how much is another one by now
  $("more-menu").hidden = false;
  $("more-btn").setAttribute("aria-expanded", "true");
  menuItems()[0]?.focus();
}
function closeMoreMenu() {
  if ($("more-menu").hidden) return;
  HOVER_MUTE = { x: PTR.x, y: PTR.y };     // when the menu goes, the word below doesn't open by itself
  const hadFocus = $("more-menu").contains(document.activeElement);
  $("more-menu").hidden = true;
  $("more-btn").setAttribute("aria-expanded", "false");
  if (hadFocus) $("more-btn").focus();
  wakeControls();                         // in full screen the timer to hide them starts counting again
}
$("more-btn").onclick = () => ($("more-menu").hidden ? openMoreMenu() : closeMoreMenu());
// a click outside closes it; so does choosing an action (toggles and settings don't)
document.addEventListener("click", (e) => {
  if ($("more-menu").hidden || e.target.closest("#more-wrap")) return;
  closeMoreMenu();
});
$("more-menu").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || b.getAttribute("role") === "menuitemcheckbox" || b.hasAttribute("data-keep")) return;
  if (b.closest("#quality-menu") || b.getAttribute("role") === "menuitem") closeMoreMenu();
});
// arrows inside the menu: they move focus and don't reach the player's keys
$("more-menu").addEventListener("keydown", (e) => {
  if (!e.key.startsWith("Arrow") && e.key !== "Home" && e.key !== "End") return;
  e.preventDefault(); e.stopPropagation();
  const items = menuItems(), i = items.indexOf(document.activeElement);
  if (!items.length) return;
  const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
  const next = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1
    : (i + step + items.length) % items.length;
  items[next].focus();
});
$("shortcuts-btn").onclick = () => { leaveFullscreen(); toggleHelp(); };
$("attach-btn").onclick = () => $("subs-input").click();   // the file picker requires a gesture: right here
$("retranscribe-btn").onclick = () => {
  if (LIVE && LIVE.sid === SESSION?.id) return;            // one is already running: don't offer another
  if (cardInColumn()) return;                              // the column is the editor's
  leaveFullscreen();                                       // the column isn't painted in full screen
  REDO = true;
  showColumn();
  setPanelMode("empty"); renderEmpty();
  $("model-select").focus();
};
$("redo-cancel").onclick = () => setPanelMode(PANEL_TAB);

// ---------- the subtitles a video carries inside ----------
let TRACKS = null;                 // {tracks, pictures}: those of the open file, once known
let TRACK_READING = "";            // the session one of them is being read for

async function loadTracks(sid) {
  if (EMBED || SESSION?.id !== sid || SESSION.source_type !== "local") return;
  const r = await api(`/api/sessions/${sid}/tracks`).catch(() => null);
  if (!r?.tracks || SESSION?.id !== sid) return;
  TRACKS = r;
  if (PANEL_MODE === "empty") renderEmpty();
}

// What each one is called: by its language and, if the file doesn't say, by its title.
function trackRows() {
  return (TRACKS?.tracks || []).map((x, i) => {
    const lang = x.lang && webLang(x.lang), name = lang || x.title || t("pl.track_n", i + 1);
    return { index: x.index, name: name[0].toUpperCase() + name.slice(1),
      note: (lang && x.title) || (x.forced ? t("pl.track_forced") : x.deaf ? t("pl.track_deaf") : ""),
      on: SESSION?.srt_source === "track" && SESSION.model_size === String(x.index) };
  });
}

function renderTracks() {
  const rows = trackRows();
  $("tracks").hidden = !rows.length;
  $("tracks-list").replaceChildren(...rows.map((r) => {
    const b = document.createElement("button"), note = document.createElement("small");
    b.type = "button";
    b.textContent = r.name;
    note.textContent = r.note;
    if (r.note) b.appendChild(note);
    if (r.on) b.setAttribute("aria-current", "true");
    b.disabled = TRACK_READING === SESSION?.id;
    b.onclick = () => useTrack(r.index);
    return b;
  }));
}

async function useTrack(index) {
  const sid = SESSION.id;
  if (TRACK_READING === sid) return;
  if (trackRows().some((r) => r.on && r.index === index)) { setPanelMode(PANEL_TAB); return; }
  const say = (text) => { if (SESSION?.id === sid) $("tracks-says").textContent = text; };
  TRACK_READING = sid;
  renderTracks();
  let r = null;
  try {
    r = await syncJob(await api(`/api/sessions/${sid}/track`, { method: "POST", body: JSON.stringify({ index }) }).catch(() => null), say);
  } finally {
    TRACK_READING = "";
    say("");
  }
  if (r?.status === "done") { linesReplaced(sid, r.result.segments); return; }
  toast(r?.status ? jobMsg(r, t("job.failed")) : errMsg(r, t("err.net")), "err");
  if (SESSION?.id === sid) renderTracks();
}

$("tracks-btn").onclick = () => {
  if (cardInColumn()) return;                              // the column is the editor's
  leaveFullscreen();
  REDO = "tracks";
  showColumn();
  setPanelMode("empty"); renderEmpty();
  ($("tracks-list").querySelector("[aria-current]") || $("tracks-list").querySelector("button"))?.focus();
};

// What was transcribed before putting on others. If it was left halfway, it goes on.
$("kept-btn").onclick = async () => {
  const sid = SESSION.id;
  const r = await api(`/api/sessions/${sid}/transcribe`, { method: "POST",
    body: JSON.stringify({ model: $("model-select").value, start: Math.max(0, V.currentTime || 0), kept: true }) }).catch(() => null);
  if (!r || r.error) { toast(errMsg(r, t("err.net")), "err"); return; }
  if (SESSION?.id === sid) openSession(sid, { reload: true });
};

// A video just brought in. If it came with subtitles, they are on; and it is said that it
// can be transcribed instead, for whoever doesn't like them.
async function openNew(sid) {
  await openSession(sid);
  if (SESSION?.id !== sid || !SEGS.length || SESSION.srt_source === "whisper") return;
  if (!$("other-lang").hidden) return;       // that they are in another language comes first
  const instead = () => { if (SESSION?.id === sid) $("retranscribe-btn").onclick(); };
  const label = t("pl.transcribe");
  toast(t("tr.has_subs"), "ok", { label, fn: instead }, 15000);
}

$("subs-input").addEventListener("cancel", (e) => e.target.blur());
$("subs-input").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.blur();                      // with focus here the player keys don't respond
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  const sid = SESSION.id;
  const r = await fetch(`/api/sessions/${sid}/subtitles`, { method: "POST", body: fd }).then((x) => x.json());
  if (r.error) { toast(errMsg(r), "err"); return; }
  linesReplaced(sid, r.segments);
};

function linesReplaced(sid, n) {
  toast(t("ts.subs_loaded", n), "ok");
  if (SESSION?.id === sid) {
    LIVE = null; hideProgress();        // the running transcription stops: your subtitles win
    return openSession(SESSION.id, { reload: true });
  }
}

// name of the study language in the interface language ("French")
function activeLangName() { return langName(SETTINGS?.language || "ca"); }
function langName(lc) {
  const ln = t("lang." + lc);
  if (ln !== "lang." + lc) return ln;
  return (SETTINGS?.languages || []).find((l) => l.code === lc)?.name || lc;  // no i18n key → profile name
}

// after bulk-marking words, the open video or book repaints with the new states
async function refreshStatuses() {
  if (!SESSION) return;
  const s = await api("/api/sessions/" + SESSION.id);
  STATUS = s.word_statuses || {};
  renderSegs(); renderOverlay(); updateComp();
}

// seed vocabulary from an Anki deck you already study
async function loadSeedDecks() {
  const sel = $("seed-deck");
  try {
    const r = await api("/api/anki/decks");
    const decks = r.decks || [];
    // with no decks (Anki closed) only the Anki part is hidden: the frequency
    // level and the word list work without it
    $("seed-anki").hidden = !decks.length;
    $("seed-note").hidden = !decks.length;
    const prev = sel.value;  // the chosen deck survives the rebuild
    sel.innerHTML = decks.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
    if (decks.includes(prev)) sel.value = prev;
    // without Anki nothing is written; with decks, the status is the import button's
    if (!decks.length) $("seed-status").textContent = "";
  } catch { $("seed-anki").hidden = true; $("seed-status").textContent = ""; $("seed-note").hidden = true; }
}
// Your level: how many words you know and how many you're learning, with a bar
async function loadLevel() {
  loadSeedDecks();
  let sc = null;
  try {
    const r = await api("/api/stats");
    if (r && !r.error) sc = r.status_counts || null;
  } catch { sc = null; }
  if (!sc) {
    $("lvl-known").textContent = t("stats.error");
    $("lvl-learning").textContent = "";
    $("lvl-bar").removeAttribute("aria-label");
    $("lvl-bar").children[0].style.width = "0%";
    $("lvl-bar").children[1].style.width = "0%";
    return;
  }
  const known = sc.known || 0, learning = sc.learning || 0;
  const total = known + learning;
  const msg = t("level.known", known.toLocaleString(UILANG), activeLangName());
  $("lvl-known").textContent = msg;
  $("lvl-learning").textContent = t("level.learning", learning.toLocaleString(UILANG));
  const bar = $("lvl-bar");
  bar.setAttribute("aria-label", msg);
  // with no words (new install) both segments measure 0 %, never NaN
  bar.children[0].style.width = (total ? (known / total) * 100 : 0) + "%";
  bar.children[1].style.width = (total ? (learning / total) * 100 : 0) + "%";
}
const refreshLevel = () => { if (PAGE === "nivel") loadLevel(); };

$("seed-btn").onclick = async () => {
  const deck = $("seed-deck").value;
  if (!deck) return;
  const btn = $("seed-btn");
  btn.disabled = true;
  $("seed-status").textContent = t("seed.working");
  try {
    const r = await api("/api/words/seed-anki", {
      method: "POST", body: JSON.stringify({ deck }),
    });
    if (r.error) { $("seed-status").textContent = errMsg(r); return; }
    const res = await pollJob(r.job_id, t("seed.working"));
    if (!res) return;
    // no studied cards, or no field in the language: nothing was marked
    const ok = res.read > 0 && res.fields.length > 0;
    const msg = !res.read ? t("seed.none")
      : !ok ? t("seed.no_field", activeLangName())
      : t("seed.done", res.known, res.learning, res.fields.join(", "), res.skipped);
    $("seed-status").textContent = msg;
    toast(msg, ok ? "ok" : "err");
    if (ok) { await refreshStatuses(); refreshLevel(); }
  } catch { $("seed-status").textContent = t("seed.err"); }
  finally { btn.disabled = false; }
};

// public sources in the study language: find content without knowing any URLs
// They open in Chrome, where the extension is, and not in the default browser.
const SRC_ICON = { tv: "i-tv", pod: "i-wave", archive: "i-folder", film: "i-captions", learn: "i-star" };
function renderSources() {
  const list = SETTINGS?.sources || [];
  $("sources-sec").hidden = !list.length;
  if (!list.length) return;
  $("sources-note").textContent = [t("src.note", activeLangName()),
    ...(list.some((s) => s.kind === "pod") ? [t("src.note_pod")] : [])].join(" ");
  $("sources-list").innerHTML = list.map((s) => `
    <a class="src-card" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" data-chrome="source" data-name="${esc(s.name)}">
      <svg class="ic"><use href="#${SRC_ICON[s.kind] || "i-globe"}"/></svg>
      <span class="src-name">${esc(s.name)}</span>
      <span class="src-note dim">${esc((UILANG === "en" && s.note_en) || s.note || "")}</span>
    </a>`).join("");
}

// condensed audio: only the dialogue, in an mp3 for passive listening
$("condensed-dl").onclick = async () => {
  if (!SESSION) return;
  if (!SEGS.length) { toast(t("cond.need_transcript"), "err"); return; }
  const btn = $("condensed-dl");
  btn.disabled = true;
  try {
    const r = await api(`/api/sessions/${SESSION.id}/condensed`, { method: "POST" });
    if (r.error) { toast(errMsg(r), "err"); return; }
    const res = await pollJob(r.job_id, t("cond.working"));
    if (!res) return;
    const mins = (s) => Math.round(s / 60);
    toast(t("cond.done", mins(res.seconds), mins(res.total)), "ok");
    const a = document.createElement("a");     // direct download
    a.href = res.file; a.download = res.name;
    document.body.appendChild(a); a.click(); a.remove();
  } catch { toast(t("cond.err"), "err"); }
  finally { btn.disabled = false; }
};

// ---------- word states ----------
function stOf(lemma) { return STATUS[lemma] || "unknown"; }

const stLabel = (st) => t("stx." + st);

async function setStatus(lemma, status) {
  if (!lemma) return;
  const r = await api("/api/words/status", {
    method: "POST", body: JSON.stringify({ lemma, status }),
  });
  if (r.error) { toast(errMsg(r), "err"); return; }
  if (status === "unknown") delete STATUS[r.lemma];
  else STATUS[r.lemma] = status;
  renderSegs(); renderOverlay(); updateComp();
  if (POP && POP.lemma === r.lemma) markStatusButtons(status);
  lineToast(`"${r.lemma}" → ${t("stx." + status)}`);
}

// Migaku-style comprehension: of the content's words (leaving out the ignored
// ones), how many you know, how many you're learning ("tracking" counts here)
// and how many are new; newCount = distinct new lemmas.
function compStats() {
  let total = 0, known = 0, learning = 0, unknown = 0;
  const newLemmas = new Set();
  for (const seg of SEGS)
    for (const t of (seg.tokens || []))
      if (t.is_word && t.lemma) {
        const st = stOf(t.lemma);
        if (st === "ignored") continue;
        total++;
        if (st === "known") known++;
        else if (st === "unknown") { unknown++; newLemmas.add(t.lemma); }
        else learning++;                     // learning and tracking
      }
  return { total, known, learning, unknown, newCount: newLemmas.size };
}

// is the content at your level? LinguaMiner's scale (Dec-2026): only marked or
// mined words count as known, so what is really understood is more; that's why
// it isn't the 95–98 % one from research.
function compLevel(pct) {
  return pct >= 90 ? "easy" : pct >= 75 ? "fit" : pct >= 60 ? "hard" : "vhard";
}

// the comprehension meter: painted the same in the title bar (#comp) and over
// Netflix (#nf-bar). The usual figures: % known and new words.
function renderComp(root, s) {
  if (!s.total) { root.hidden = true; return; }
  const part = (n) => ((n / s.total) * 100).toFixed(1) + "%";
  root.querySelector(".comp-k").style.width = part(s.known);
  root.querySelector(".comp-l").style.width = part(s.learning);
  root.querySelector(".comp-n").style.width = part(s.unknown);
  const pct = Math.round((s.known / s.total) * 100);
  const lvl = compLevel(pct);
  const text = root.querySelector(".comp-text");
  text.textContent = t("comp.text", pct);
  for (const [cls, msg] of [["comp-level", t("lvl." + lvl)], ["comp-new", t("comp.new", s.newCount)]]) {
    const el = document.createElement("span");
    el.className = cls; el.textContent = msg;
    text.append(el);
  }
  root.dataset.level = lvl;
  root.hidden = false;
}

function updateComp() {
  const s = compStats();
  if (EMBED) renderNfBar(s);
  renderComp($("comp"), s);
  // "you know 0 %" in their first minute tells nobody anything
  if (SESSION?.srt_source === "sample") $("comp").hidden = true;
  if (!s.total) return;
  updateRecs();
  if (!$("side-panel").hidden && PANEL_TAB === "words") renderWords();
  if (!$("side-panel").hidden && PANEL_TAB === "best") renderBest();
}

// the top bar over Netflix (see nfBarHover in embed.js)
function renderNfBar(s) {
  const bar = $("nf-bar");
  if (!bar) return;
  renderComp(bar, s);
  if (!s.total) return;
  if (NFB_WANT) nfBarShow(bar);              // mouse was already at top
}

// ---------- toggles ----------
$("dual-btn").onclick = () => setDual(!DUAL);
$("blur-btn").onclick = () => setBlur(!blurOn(), true);
// over a page, where there is no menu. Pressed with the mouse it lets go of the keyboard,
// or Enter would press it again; reached with the keyboard, it keeps it
$("nf-blur").onclick = (e) => { setBlur(!blurOn(), true); if (e.detail) e.currentTarget.blur(); };
$("autopause-btn").onclick = () => setAutopause(!AUTOPAUSE);
$("nf-pause").onclick = (e) => { setAutopause(!AUTOPAUSE, true); if (e.detail) e.currentTarget.blur(); };
$("condensed-btn").onclick = () => setCondensed(!CONDENSED);
$("offset-minus").onclick = () => bumpOffset(-0.1);
$("offset-plus").onclick = () => bumpOffset(0.1);
$("browser-btn").onclick = () => {
  if (inFullscreen()) { leaveFullscreen(); showColumn(); } else toggleBrowser();
};
$("fs-btn").onclick = () => toggleFullscreen();
$("speed-btn").onclick = () => {
  SPEED_IX = (SPEED_IX + 1) % SPEEDS.length;
  $("video").playbackRate = SPEEDS[SPEED_IX];
  $("speed-btn").textContent = SPEEDS[SPEED_IX] + "×";
};

// W hides the line and ⇧W the translation. It sits next to A, S and D: without
// saying anything, hitting it by accident looked like the subtitles had gone.
function toggleHidden(es) {
  if (es && !DUAL) return;
  if (es) { HIDE_ES = !HIDE_ES; $("overlay-es").hidden = HIDE_ES; }
  else { HIDE_CA = !HIDE_CA; renderOverlay(); }
  const key = (SETTINGS?.keymap?.subs || "w").toUpperCase();
  if (es ? HIDE_ES : HIDE_CA) lineToast(t(es ? "ts.subs_es_hidden" : "ts.subs_hidden", key));
  else hideLineToast();
}
// ↑ and ↓ with the mouse over the column, or with the word list just used,
// scroll it: going up through it was hiding the subtitles
function arrowsScrollList(e) {
  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return false;
  const p = $("side-panel");
  return p.matches(":hover") || (["words", "best"].includes(PANEL_MODE) && p.contains(document.activeElement));
}

function setDual(v) {
  DUAL = v;
  ES_BROUGHT = null;
  if (v) HIDE_ES = false;                // asking for it = wanting to see it
  $("dual-btn").classList.toggle("on", v);
  $("dual-btn").setAttribute("aria-checked", v);
  $("overlay-es").hidden = !v || HIDE_ES;
  if (v) fillDual(CUR);
}
// The translation, there but blurred until it's asked for: with the mouse on it, its key
// or a tap. It's a setting, so the next film and the layer over a page start the same way.
const blurOn = () => !!SETTINGS?.dual_blur;
const esPeek = () => blurOn() && ES_OVER;
function paintBlur() {
  const on = blurOn(), es = $("overlay-es");
  $("blur-btn").classList.toggle("on", on);
  $("blur-btn").setAttribute("aria-checked", on);
  $("nf-blur").setAttribute("aria-pressed", on);
  $("set-blur").checked = on;
  // uncovered by hand, until there is another line (in a gap there is none)
  const line = SEGS[CUR] ? `${SESSION?.id} ${SEGS[CUR].start}` : "";
  if (line && line !== ES_SHOWN) ES_SHOWN = "";
  const covered = on && !ES_OVER && !ES_SHOWN;
  es.classList.toggle("covered", covered);
  if (covered) es.setAttribute("aria-hidden", "true"); else es.removeAttribute("aria-hidden");
}
// say: next to the line, how to see it (in Settings it's written underneath)
async function setBlur(v, say) {
  SETTINGS.dual_blur = v;
  ES_SHOWN = "";
  const was = v ? { dual: DUAL, hide: HIDE_ES } : ES_BROUGHT;
  if (v && (!DUAL || HIDE_ES)) {         // with nothing to blur it seemed to do nothing
    setDual(true);
    ES_BROUGHT = was;
  } else if (!v && was) {                // it only came to be blurred: it goes too
    setDual(was.dual);
    HIDE_ES = was.hide;
    $("overlay-es").hidden = !DUAL || HIDE_ES;
  }
  paintBlur();
  const km = SETTINGS.keymap || DEFAULT_KEYMAP;
  if (say) lineToast(v ? t("ts.blur_on", revealKey()) : !was ? t("ts.blur_off")
    : t("ts.blur_gone", (was.dual ? "⇧" + km.subs : km.dual).toUpperCase()));
  // not saveSettings: it paints every text again, also what the open menu says
  const r = await api("/api/settings", { method: "POST", body: JSON.stringify({ dual_blur: v }) });
  // a guest can't change the settings: for them it lasts until they leave
  if (r.error && r.error_key !== "err.host_only") toast(errMsg(r), "err");
}
const revealKey = () => (SETTINGS?.keymap?.reveal || DEFAULT_KEYMAP.reveal).toUpperCase();
function revealEs() {
  if (!blurOn() || !DUAL || HIDE_ES || !SEGS[CUR]) return;
  ES_SHOWN = ES_SHOWN ? "" : `${SESSION?.id} ${SEGS[CUR].start}`;
  paintBlur();
}
// (a finger also "enters", and never leaves: a tap is a click)
$("overlay-es").onpointerenter = (e) => { if (e.pointerType !== "touch") { ES_OVER = true; paintBlur(); } };
$("overlay-es").onpointerleave = () => {
  const waiting = esPeek() && !$("video-wrap").classList.contains("hide-ctl");
  ES_OVER = false;
  paintBlur();
  if (waiting) wakeControls();           // the controls that were waiting can hide now
};
$("overlay-es").onclick = revealEs;
// say: tell it, and with which keys to go on
function setAutopause(v, say = false) {
  AUTOPAUSE = v;
  STOPPED = null;
  $("autopause-btn").classList.toggle("on", v);
  $("autopause-btn").setAttribute("aria-checked", v);
  $("nf-pause").setAttribute("aria-pressed", v);
  if (!say) return;
  const key = (act) => ((SETTINGS?.keymap || DEFAULT_KEYMAP)[act] || "").toUpperCase();
  lineToast(v ? t("ts.autopause_on", key("next"), key("replay")) : t("ts.autopause_off"));
}
function setCondensed(v) {
  CONDENSED = v;
  $("condensed-btn").classList.toggle("on", v);
  $("condensed-btn").setAttribute("aria-checked", v);
  if (v) lineToast(t("ts.condensed_on"));
}
// from 1100 px the column always shows and G hides it; below that it starts
// hidden and G (or the editor) gives it #stage.col-open
const WIDE = window.matchMedia("(min-width: 1100px)");
function columnShown() {
  const p = $("side-panel");
  if (EMBED || WIDE.matches) return !p.hidden;
  return $("stage").classList.contains("col-open");
}
function syncBrowserBtn() {
  $("browser-btn").classList.toggle("on", columnShown());
  $("browser-btn").setAttribute("aria-checked", columnShown());
}
function showColumn() {
  if (EMBED || WIDE.matches) $("side-panel").hidden = false;
  else $("stage").classList.add("col-open");
  syncBrowserBtn();
}
function hideColumn() {
  if (EMBED || WIDE.matches) $("side-panel").hidden = true;
  else $("stage").classList.remove("col-open");
  syncBrowserBtn();
}
function toggleBrowser() {
  if (cardInColumn()) return;           // with the editor open the column is its own
  if (EMBED || WIDE.matches) $("side-panel").hidden = !$("side-panel").hidden;
  else $("stage").classList.toggle("col-open");
  syncBrowserBtn();
  if (columnShown()) scrollBrowserTo(CUR);
}
// each size hides the column its own way: crossing 1100 px moves from one to the
// other, and what was hidden with G when wide is remembered for when it returns
let WIDE_HIDDEN = false;
function crossWide() {
  if (EMBED) return;
  const p = $("side-panel"), st = $("stage").classList;
  if (WIDE.matches) { p.hidden = WIDE_HIDDEN && !st.contains("col-open"); return; }
  WIDE_HIDDEN = p.hidden;
  if (p.hidden) st.remove("col-open");
  p.hidden = false;
}
WIDE.addEventListener("change", () => { crossWide(); keepCardPainted(); syncBrowserBtn(); });
if (EMBED) $("side-panel").hidden = true;        // the Netflix overlay opens it with G
syncBrowserBtn();
function toggleFullscreen() {
  if (EMBED) { embedPost({ type: "cmd", op: "fullscreen" }); return; }   // the Netflix one
  const col = $("video-col");
  if (document.fullscreenElement) { document.exitFullscreen(); return; }
  if (col.classList.contains("fake-fs")) { setFakeFs(false); return; }
  const p = col.requestFullscreen ? col.requestFullscreen() : Promise.reject();
  Promise.resolve(p).catch(() => setFakeFs(true));
}
// what opens outside the video (the column, shortcuts) isn't visible in full screen
const inFullscreen = () => !!document.fullscreenElement || $("video-col").classList.contains("fake-fs");
function leaveFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  if ($("video-col").classList.contains("fake-fs")) setFakeFs(false);
}
// fake full screen (class on #video-col): the open editor changes host
function setFakeFs(on) {
  $("video-col").classList.toggle("fake-fs", on);
  $("fs-btn").classList.toggle("alt", on);
  placeCard();
}
document.addEventListener("fullscreenchange", () => {
  $("fs-btn").classList.toggle("alt", !!document.fullscreenElement);
  placeCard();
});

// ---------- render ----------
// friendly label for a lemma to display: Apertium contractions
// («de+el» → «del») and numbered homographs from the dictionary («nit1» → «nit»)
const CONTR_LABEL = { "de+el": "del", "de+els": "dels", "a+el": "al",
                      "a+els": "als", "per+el": "pel", "per+els": "pels" };
function lemmaLabel(l) {
  return CONTR_LABEL[l] || String(l || "").replace(/(\D)\d+$/, "$1");
}

// old transcriptions without "ws": rebuild it by locating each token in the
// original text (so «dels» isn't shown split as «d els»)
function reconstructWs(seg) {
  if (seg._ws !== undefined) return seg._ws;
  const txt = seg.text || "";
  let cur = 0;
  for (const t of seg.tokens) {
    const idx = txt.indexOf(t.t, cur);
    if (idx < 0) return (seg._ws = false);        // no mapping → legacy join
    cur = idx + t.t.length;
    t.ws = /\s/.test(txt[cur] || "") ? " " : "";
  }
  return (seg._ws = true);
}

function tokenHtml(seg) {
  if (!(seg.tokens && seg.tokens.length)) return esc(seg.text);
  const hasWs = seg.tokens[0].ws !== undefined || reconstructWs(seg);
  // Migaku-style recommendation at WORD level: if the sentence has 1 or 2 new
  // words, those target words are marked (green=i+1, blue=i+2)
  const tier = segRecTier(seg);
  let prevJoined = false;                    // previous token is joined to this one
  return seg.tokens.map((t, k) => {
    // nsr/nsl: no padding at the joint, so that «d»+«els» reads as «dels»
    const joined = hasWs && t.ws === "" && k < seg.tokens.length - 1;
    const st = t.is_word ? stOf(t.lemma) : "";
    // only the word worth recommending is highlighted (frequent + not a proper noun)
    const rec = (tier && isRecWord(t)) ? " rec-w" + tier : "";
    const cls = (joined ? " nsr" : "") + (prevJoined ? " nsl" : "") + rec;
    const html = t.is_word
      ? `<span class="t st-${st}${cls}" data-l="${esc(t.lemma)}">${esc(t.t)}</span>`
      : `<span>${esc(t.t)}</span>`;
    prevJoined = joined;
    // "ws" = original spacing; without it, a space before each word (legacy)
    if (hasWs) return html + (t.ws ? " " : "");
    return (k > 0 && t.is_word ? " " : "") + html;
  }).join("");
}

function bindTokenEvents(container, segIndex) {
  // a word of the line on screen (not of the list or the reader): its popup keeps
  // that line in place while the video is paused
  const onLine = container.id === "overlay-ca";
  for (const tok of container.querySelectorAll(".t")) {
    tok.onclick = (ev) => {
      ev.stopPropagation();
      clearTimeout(HOVER_TIMER);       // the pending hover must not clobber this popup
      const sel = window.getSelection().toString().trim();
      openPopup(segIndex, sel || tok.textContent, tok, true, onLine);
    };
    tok.onmouseenter = () => {
      if (HOVER_MUTE) return;
      HOVER = { segIndex, text: tok.textContent, lemma: tok.dataset.l, el: tok };
      clearTimeout(CLOSE_TIMER);
      if (PINNED) return;
      clearTimeout(HOVER_TIMER);
      HOVER_TIMER = setTimeout(
        () => { if (!PINNED) openPopup(segIndex, tok.textContent, tok, false, onLine); }, 180);
    };
    tok.onmouseleave = () => {
      if (HOVER && HOVER.el === tok) HOVER = null;
      clearTimeout(HOVER_TIMER);
      if (!PINNED && !$("word-pop").hidden) scheduleClose();
    };
  }
  container.onclick = (ev) => {
    // Dragging from one word to another fires neither one's click: the browser
    // sends it to the common ancestor, this container. Without this, marking a
    // whole sentence opened nothing. stopPropagation: the document's click
    // would close the popup just opened.
    const s = window.getSelection();
    const sel = s.toString().trim();
    if (!sel || !container.contains(s.anchorNode)) return;
    ev.stopPropagation();
    // When dragging, the mouse has just entered the last word and its hover
    // (180 ms) is still pending: without cancelling it, it replaced the
    // sentence's popup with that single word's.
    clearTimeout(HOVER_TIMER);
    const first = s.anchorNode.parentElement?.closest(".t") || container.querySelector(".t");
    if (first) openPopup(segIndex, sel, first, true, onLine);
  };
}

function scheduleClose() {
  clearTimeout(CLOSE_TIMER);
  CLOSE_TIMER = setTimeout(() => { if (!PINNED) closePopup(); }, 250);
}

// the column with no lines: the transcribe offer, or the wait if this session is
// being transcribed
function renderEmpty() {
  const live = !!(LIVE && LIVE.sid === SESSION?.id);
  // with no duration Whisper doesn't go by windows: nothing arrives until the end
  const wait = live ? ((SESSION?.duration_secs || 0) > 0 ? "pl.live_wait" : "job.tr_start") : "";
  // "Transcribe again…": with lines already done, the same offer warns the new ones
// replace them
  const redo = REDO && SEGS.length > 0;
  $("empty-title").hidden = $("empty-hint").hidden = live || redo;
  $("redo-title").hidden = $("redo-hint").hidden = $("redo-cancel").hidden = !redo;
  $("model-select").hidden = $("transcribe-btn").hidden = live;
  $("empty-wait").hidden = !live || redo;
  $("empty-wait").textContent = live ? t(wait) : "";
  const own = TRACKS?.tracks.length;
  $("empty-title").textContent = t(own ? "pl.tracks_title" : "pl.empty_title");
  $("empty-hint").textContent = t(own ? "pl.tracks_hint" : TRACKS?.pictures ? "pl.tracks_pictures" : "pl.empty_hint");
  $("redo-title").textContent = t(own ? "pl.redo_tracks" : "pl.redo_title");
  $("kept-btn").hidden = EMBED || live || !SESSION?.kept || SESSION.srt_source === "whisper";
  $("os-btn").hidden = EMBED || live || !osOn();
  renderTracks();
}

function renderSegs() {
  const el = $("subs");
  if (!SEGS.length) {
    el.innerHTML = "";
    setPanelMode("empty");
    renderEmpty();
    return;
  }
  // the lines of a transcription on its way don't close the list of tracks being looked at
  if (PANEL_MODE === "empty" && !(LIVE && REDO === "tracks")) setPanelMode(PANEL_TAB);
  el.innerHTML = SEGS.map((seg, i) => {
    const low = seg.logprob < -1.0 ? " lowconf" : "";
    return `<div class="seg${low}${i === CUR ? " active" : ""}" id="seg-${i}" data-i="${i}">
      <span class="time">${fmtTime(seg.start)}</span>${tokenHtml(seg)}</div>`;
  }).join("");
  for (const div of el.querySelectorAll(".seg")) {
    const i = +div.dataset.i;
    div.querySelector(".time").onclick = () => gotoSeg(i);
    bindTokenEvents(div, i);
  }
  reanchorPopup();
}

function renderOverlay() {
  // With a text session there is no subtitle to paint: what has to be repainted
  // is the page. It's delegated here and not at every caller, because there are
  // three and it was easy to forget one.
  if (!$("reader").hidden) { renderReader(); reanchorPopup(); return; }
  const ca = $("overlay-ca");
  if (CUR < 0 || !SEGS[CUR]) { ca.innerHTML = ""; $("overlay-es").textContent = ""; return; }
  const long = SEGS[CUR].text.length > 140;
  ca.classList.toggle("longtext", long);
  $("overlay-es").classList.toggle("longtext", long);
  ca.style.display = HIDE_CA ? "none" : "";
  ca.innerHTML = tokenHtml(SEGS[CUR]);   // highlighting is per word (see tokenHtml)
  bindTokenEvents(ca, CUR);
  // the open popup follows its word after the re-render (its span died)
  reanchorPopup();
  paintBlur();                           // before its text: the new line comes covered
  if (DUAL && !HIDE_ES) fillDual(CUR);
  dictMarks();
}

async function fillDual(i) {
  const es = $("overlay-es");
  // closeSession() already released the session, but the timeupdate fired by
  // V.load() in stopPlayback() still arrives: no session, nothing to translate
  if (!SESSION) return;
  if (i < 0 || !SEGS[i]) { es.textContent = ""; return; }
  const gen = SEG_GEN;
  // the start goes along with the index: if the list changes on the way, the
  // server translates the line asked for and not the one now holding that number
  const tr = (k) => api(`/api/sessions/${SESSION.id}/segments/${k}/translate?start=${SEGS[k].start}`,
    { method: "POST" });
  if (ES_CACHE[i] === undefined) {
    ES_CACHE[i] = "";
    const r = await tr(i);
    if (gen !== SEG_GEN) return;        // list changed: reply from another list
    ES_CACHE[i] = r.text_es || "";
    if (!SESSION) return;               // closed while translating
  }
  if (i === CUR) es.textContent = ES_CACHE[i];
  for (const j of [i + 1, i + 2])
    if (j < SEGS.length && ES_CACHE[j] === undefined) {
      ES_CACHE[j] = "";
      tr(j).then((r) => {
        if (gen !== SEG_GEN) return;
        ES_CACHE[j] = r.text_es || ""; if (j === CUR) es.textContent = ES_CACHE[j];
      });
    }
}

function scrollBrowserTo(i) {
  const panel = $("side-panel");
  // with the editor or "Words" in the column, the lines are hidden: don't touch the scroll
  if (panel.hidden || PANEL_MODE !== "subs" || i < 0) return;
  const row = $("seg-" + i);
  if (!row) return;
  panel.scrollTop = row.offsetTop - panel.clientHeight / 2 + row.offsetHeight / 2;
}

// ---------- video ----------
// embedded over Netflix, the "video" is Netflix's (see embed.js)
const V = EMBED ? new RemoteVideo() : $("video");
V.addEventListener("click", () => { V.paused ? V.play() : V.pause(); });
V.addEventListener("play", () => { $("play-btn").classList.add("alt"); RESUME = false; });
V.addEventListener("pause", () => { $("play-btn").classList.remove("alt"); });

// auto-hiding controls (player style): visible with the mouse or when paused;
// they fade after 2.6 s of playback, and on leaving the video.
let CTL_TIMER = null;
// real height of the bar (changes with flex-wrap) → CSS var so the subtitle
// rises above the controls when they are visible
function syncCtlH() {
  $("video-wrap").style.setProperty("--ctl-h", ($("controls").offsetHeight + 10) + "px");
}
function wakeControls() {
  syncCtlH();
  $("video-wrap").classList.remove("hide-ctl");
  clearTimeout(CTL_TIMER);
  if (!V.paused)
    CTL_TIMER = setTimeout(() => {
      // with the menu open they don't hide; nor with the mouse on a blurred translation:
      // in full screen the line comes down with them, and a word ended up under the mouse
      if (!$("more-menu").hidden || esPeek()) return;
      $("video-wrap").classList.add("hide-ctl");
    }, 2600);
}
// in full screen the controls float on top but are no longer inside #video-wrap
for (const id of ["video-wrap", "controls"]) {
  $(id).addEventListener("mousemove", wakeControls);
  $(id).addEventListener("touchstart", wakeControls, { passive: true });
}
window.addEventListener("resize", syncCtlH);
// opening the popup pauses the video → controls appear → the subtitle rises
// (lift): re-attach the popup to the word when the transition ends
$("overlay-sub").addEventListener("transitionend", (e) => {
  if (e.propertyName === "bottom" && POP && POP.anchor) positionPopup(POP.anchor);
});
for (const id of ["video-wrap", "controls"]) {
  $(id).addEventListener("mouseleave", (e) => {
    // moving from the video to the controls (or back) doesn't hide them
    if (e.relatedTarget?.closest?.("#video-wrap, #controls")) return;
    if (!V.paused && $("more-menu").hidden) { clearTimeout(CTL_TIMER); $("video-wrap").classList.add("hide-ctl"); }
  });
}
V.addEventListener("play", wakeControls);
V.addEventListener("pause", wakeControls);
V.addEventListener("seeked", wakeControls);   // jumps with A/D show them too
// With a transcription running, a jump tells the server: the next chunk starts
// there. At most one notice every 2 s (the last jump isn't lost).
let FOCUS_AT = 0, FOCUS_TIMER = null;
function sendFocus() {
  FOCUS_TIMER = null; FOCUS_AT = Date.now();
  if (!LIVE || LIVE.sid !== SESSION?.id) return;
  api(`/api/sessions/${LIVE.sid}/transcribe/focus`, { method: "POST",
    body: JSON.stringify({ t: Math.max(0, V.currentTime || 0) }) }).catch(() => {});
}
V.addEventListener("seeked", () => {
  if (!LIVE || LIVE.sid !== SESSION?.id || FOCUS_TIMER) return;
  const wait = 2000 - (Date.now() - FOCUS_AT);
  if (wait <= 0) sendFocus(); else FOCUS_TIMER = setTimeout(sendFocus, wait);
});
V.addEventListener("loadedmetadata", () => { $("time-dur").textContent = fmtTime(V.duration || 0); });

// resume / jump: apply the pending position once the video has a duration
V.addEventListener("loadedmetadata", () => {
  if (PENDING_SEEK > 0) {
    const target = PENDING_SEEK; PENDING_SEEK = 0;
    V.currentTime = target;
    setCur(SegMap.at(SEGS, lineAt(target), -1));
    if (target > 5) toast(t("ts.resumed", fmtTime(target)));
  }
});

// save the position for resuming (at most once / 5 s, and on pause/leave). Over a page, for
// "Keep watching": the site goes back to its own, or it is offered (embedLeft).
let LAST_SAVE = 0;
function saveResume(force) {
  if (!SESSION || !V.duration || V.currentTime < 1 || (EMBED && (!embedKnows() || EMBED_FILM.left))) return;
  const now = Date.now();
  if (!force && now - LAST_SAVE < (EMBED ? 10000 : 5000)) return;
  LAST_SAVE = now;
  const body = JSON.stringify({ pos: V.currentTime, film: EMBED, page: EMBED && EMBED_ID === "web" ? WEB.tab : undefined });
  const url = "/api/sessions/" + SESSION.id + "/position";
  if (force && navigator.sendBeacon)
    navigator.sendBeacon(url, new Blob([body], { type: "application/json" }));
  else
    api(url, { method: "POST", body }).catch(() => {});
}
V.addEventListener("timeupdate", () => saveResume(false));
V.addEventListener("pause", () => saveResume(true));
window.addEventListener("pagehide", () => saveResume(true));
$("play-btn").onclick = () => { V.paused ? V.play() : V.pause(); };
$("prev-btn").onclick = () => prevSeg();
$("next-btn").onclick = () => nextSeg();
$("replay-btn").onclick = () => replaySeg();

function setCur(i) {
  if (DICT) i = DICT.i;                  // it stays on its line until the person goes on
  if (i === CUR) return;
  // reading the translations with the mouse left there: the next one may be shorter, and
  // the word that ends up under it doesn't open by itself
  if (esPeek()) HOVER_MUTE = { x: PTR.x, y: PTR.y };
  CUR = i;
  document.querySelectorAll(".seg.active").forEach((d) => d.classList.remove("active"));
  if (i >= 0) $("seg-" + i)?.classList.add("active");
  scrollBrowserTo(i);
  renderOverlay();
}

function gotoSeg(i) {
  if (!SEGS.length) return;
  const j = Math.min(SEGS.length - 1, Math.max(0, i));
  if (DICT) { const k = dictFind(j); if (k < 0 || k === DICT.i) dictPlay(); else dictGo(k); return; }
  V.currentTime = filmAt(SEGS[j].start) + 0.01;
  STOPPED = null;
  setCur(j);                     // now: until the next timeupdate the old one would still be on view
  V.play();
}
// In gaps between subtitles CUR = -1: navigate by time, never to segment 0.
function nextSeg() {
  if (!SEGS.length) return;
  if (DICT) { dictNext(); return; }
  const i = SegMap.next(SEGS, lineAt(V.currentTime), CUR);
  if (i >= 0) { gotoSeg(i); return; }
  // on the last one, repeating it looked like the key failed
  lineToast(t(LIVE && LIVE.sid === SESSION?.id ? "ts.more_lines_soon" : "ts.last_line"));
}
function prevSeg() {
  if (!SEGS.length) return;
  if (DICT) { dictPrev(); return; }
  if (CUR >= 0) { gotoSeg(CUR - 1); return; }
  const t = lineAt(V.currentTime);
  for (let i = SEGS.length - 1; i >= 0; i--)
    if (SEGS[i].end < t) { gotoSeg(i); return; }
  gotoSeg(0);
}
function replaySeg() {
  if (CUR < 0) return;
  if (DICT) { dictPlay(); return; }
  V.currentTime = filmAt(SEGS[CUR].start) + 0.01;
  STOPPED = null;
  V.play();
}

let seeking = false;
$("seek").oninput = () => { seeking = true; };
$("seek").onchange = () => {
  V.currentTime = ($("seek").value / 1000) * (V.duration || 0);
  seeking = false;
  // update CUR now: otherwise auto-pause would stop at the end of the old line
  setCur(SegMap.at(SEGS, lineAt(V.currentTime), -1));
};

// ---------- stopping at the end of each line ----------
const LINE_TAIL = 0.2;           // s: the last sound goes on a little after the line
let STOPPED = null;              // the line (its start) where it stopped: going on from there, not again
let STOP_TIMER = 0;

// the second of the film where line i is over, without going into the next one
function lineOver(i) {
  const { end } = SEGS[i], next = SEGS[i + 1];
  const to = next ? Math.min(end + LINE_TAIL, Math.max(end, next.start - 0.05)) : end + LINE_TAIL;
  // not the very end of the film: from there, play starts it over
  return Math.min(filmAt(to), (V.duration || Infinity) - 0.05);
}

// The film says where it is four times a second. For the end of a line that isn't
// enough, and the next one began to be heard: close to it, a timer takes over.
// true: it has just stopped.
function stopAtEnd() {
  clearTimeout(STOP_TIMER);
  const seg = SEGS[CUR];
  // while a line is recorded (by playing it) or the tab is heard, the film is theirs
  if (!AUTOPAUSE || DICT || NF_CAPTURING || SYNC_EAR || V.paused || !seg) return false;
  const t = V.currentTime;
  if (STOPPED === seg.start && t >= filmAt(seg.end) - 0.1) return false;
  STOPPED = null;
  const left = (lineOver(CUR) - t) / (V.playbackRate || 1);
  if (left > 0.02) {
    if (left < 0.5) STOP_TIMER = setTimeout(stopAtEnd, left * 1000);
    return false;
  }
  if (left < -1.5) return false;         // it was moved by the page's own bar
  V.pause();
  STOPPED = seg.start;
  // back inside the line, so that it stays on view
  const at = Math.max(filmAt(seg.end) - 0.02, filmAt(seg.start));
  if (V.rest) V.rest(at); else V.currentTime = at;
  return true;
}

function filmPlays() {
  if (DICT) dictOnPlay();
}

function filmMoves() {
  const t = V.currentTime;
  if (!seeking && V.duration) $("seek").value = Math.round((t / V.duration) * 1000);
  $("time-cur").textContent = fmtTime(t);
  if (DICT) { dictTick(); return; }
  const te = lineAt(t);                  // time on the subtitle clock
  let i = SegMap.at(SEGS, te, CUR);
  const busy = NF_CAPTURING || SYNC_EAR;
  if (stopAtEnd()) return;
  // the line is over, but not its last sound
  if (AUTOPAUSE && !busy && !V.paused && i < 0 && CUR >= 0 && t >= filmAt(SEGS[CUR].end) && t < lineOver(CUR)) i = CUR;
  // condensed: in a gap with no dialogue, jump to the start of the next segment
  // (with transcription running, what isn't transcribed yet isn't silence)
  if (CONDENSED && SEGS.length && !(LIVE && LIVE.sid === SESSION?.id) &&
      !busy && !V.paused && !AUTOPAUSE && i < 0) {
    const nxt = SEGS.find((s) => s.start > te);
    if (nxt) { V.currentTime = filmAt(nxt.start); }
    else if (te > SEGS[SEGS.length - 1].end) { V.pause(); }
  }
  // With the popup of a word in the line open and the video paused, the line
  // stays. Hover pauses 180 ms after entering the word (and over Netflix the
  // pause travels by messages): if the line ended in that time, the popup was
  // left on its own (real test on Netflix, Dec-2026).
  if (V.paused && POP?.hold && !$("word-pop").hidden) i = POP.segIndex;
  const before = CUR;
  setCur(i);
  if (i !== before) stopAtEnd();         // a very short one may not be seen again
}
V.addEventListener("play", filmPlays);
V.addEventListener("timeupdate", filmMoves);

// ---------- word popup ----------
function markStatusButtons(st) {
  for (const b of $("wp-status").querySelectorAll("button")) {
    b.classList.toggle("on", b.dataset.st === st);
    b.setAttribute("aria-pressed", b.dataset.st === st ? "true" : "false");
  }
}

async function openPopup(segIndex, selection, anchorEl, pin, onLine = false) {
  if (pin && POP && !$("word-pop").hidden &&
      POP.selection === selection && POP.segIndex === segIndex) {
    // opened by hovering: the click pins it. Another click closes it
    if (PINNED) { closePopup(); return; }
    PINNED = true; RESUME = false; clearTimeout(CLOSE_TIMER);
    return;
  }
  if (!V.paused) { V.pause(); RESUME = !pin; }
  PINNED = !!pin;
  // where the word comes from: the anchor span dies on repaint and its
  // equivalent is looked for in that same place (refindAnchor)
  const from = anchorEl.closest("#overlay-ca") ? "overlay"
    : anchorEl.closest("#reader-page") ? "reader" : "segs";
  POP = { segIndex, selection, anchor: anchorEl, hold: onLine, from,
          lemma: (anchorEl.dataset?.l || selection).toLowerCase() };
  // the word's line had already gone (the hover arrived at its end): it comes
  // back, and the popup re-anchors to its word (refindAnchor)
  if (onLine && CUR !== segIndex) setCur(segIndex);
  $("wp-body").scrollTop = 0;             // another word starts from the top
  $("wp-word").textContent = selection;
  $("wp-ipa").textContent = "";
  $("wp-meta").textContent = "…";
  $("wp-say").hidden = $("wp-conj-btn").hidden = true;
  $("wp-senses").innerHTML = "";
  $("wp-userdefs").hidden = true;
  $("wp-more").hidden = true;
  $("wp-examples").innerHTML = "";
  $("wp-gloss").hidden = true; $("wp-gloss").innerHTML = "";
  $("wp-def").hidden = true; $("wp-def").textContent = "";
  $("wp-sentence-es").textContent = "";
  paintWhy();
  markStatusButtons(stOf(POP.lemma));
  positionPopup(anchorEl);
  $("word-pop").classList.add("loading");
  $("word-pop").hidden = false;

  const gen = SEG_GEN;
  const key = segIndex + ":" + selection;
  let r = LOOKUP_CACHE[key];
  if (!r) {
    r = await api("/api/lookup", {
      method: "POST",
      body: JSON.stringify({ selection, sentence: SEGS[segIndex].text,
        session_id: SESSION.id, segment_index: segIndex,
        seg_start: SEGS[segIndex].start }),
    });
    if (gen !== SEG_GEN) return;        // list changed: that number is another line
    // with a dictionary half downloaded, next time there will be more to show
    if (!r.pending) LOOKUP_CACHE[key] = r;
    // the dual line shows the same translation as the window
    if (r.sentence_by) {
      ES_CACHE[segIndex] = r.sentence_es;
      if (segIndex === CUR && $("overlay-es").textContent) $("overlay-es").textContent = r.sentence_es;
    }
  }
  if (!POP || POP.selection !== selection || POP.segIndex !== segIndex) return;
  POP.lookup = r;
  POP.lemma = r.lemma;
  markStatusButtons(stOf(r.lemma));
  renderPopupLookup(r);
  paintWhy();
  if (POP.anchor) positionPopup(POP.anchor);   // reposition with the final height
}

function zipfLevel(z) { return z >= 5.5 ? 5 : z >= 5 ? 4 : z >= 4.3 ? 3 : z >= 3.3 ? 2 : 1; }

// The category in words and in the interface language. spaCy (NOUN…), Apertium
// (n, vblex…) and WikDict (noun, verb…) say the same with different names;
// punctuation, symbols and tags that aren't here are not shown.
const POS_KEY = new Map(Object.entries({
  NOUN: "noun", n: "noun", noun: "noun", PROPN: "propn", np: "propn", name: "propn",
  VERB: "verb", vblex: "verb", verb: "verb", AUX: "aux", vbser: "aux", vbhaver: "aux", vbmod: "aux",
  ADJ: "adj", adj: "adj", ADV: "adv", adv: "adv", preadv: "adv",
  PRON: "pron", prn: "pron", DET: "det", det: "det", detnt: "det", predet: "det",
  ADP: "adp", pr: "adp", CCONJ: "conj", SCONJ: "conj",
  cnjcoo: "conj", cnjsub: "conj", cnjadv: "conj",
  NUM: "num", num: "num", INTJ: "intj", ij: "intj", PART: "part", rel: "rel",
  pron: "pron", article: "det", prep: "adp", postp: "adp", conj: "conj", intj: "intj", particle: "part",
}));
// "argot", "verlan"…: where a sense that isn't the usual one comes from
const slangLabel = (s) => (s.label ? t("slang." + s.label) : "");
const posLabel = (pos) => (POS_KEY.has(pos) ? t("pos." + POS_KEY.get(pos)) : "");
// "common" / "medium" / "rare" from nlp.freq_badge. What comes from the Freq
// field of an asbplayer note can be anything: that goes as is.
const freqLabel = (f) => (["common", "medium", "rare"].includes(f) ? t("freq." + f) : f);

// "plural of clau, feminine noun, common": which word the form is of
// («der Handschuh», «anfangen»), its category and whether it comes up a lot
function whatIsIt(r, pos) {
  const head = r.headword || lemmaLabel(r.lemma), g = r.grammar || {};
  const name = ["NOUN", "ADJ"].includes(r.pos);
  // «die Kugel (pl. Kugeln)» is «Kugel» itself, with its article and plural
  const bare = head.replace(/\s*\(.*$/, "").replace(/^(der|die|das) /, "");
  const same = (s) => s.toLowerCase() === r.selection.toLowerCase();
  const form = r.own_form || same(head) ? "" : same(bare) ? head
    : t(name && g.plural ? "wp.plural_of" : "wp.form_of", head);
  const gender = r.pos === "NOUN" && ["f", "m", "n"].includes(g.gender) ? " " + t("wp.gender_" + g.gender) : "";
  return [form, pos + gender, t("freq.l" + zipfLevel(r.zipf))].filter(Boolean).join(", ");
}

function renderPopupLookup(r) {
  $("word-pop").classList.remove("loading");
  $("wp-ipa").textContent = (SETTINGS?.ipa_enabled ?? true) ? (r.ipa || "") : "";
  const pos = posLabel(r.pos);
  $("wp-meta").textContent = whatIsIt(r, pos);
  $("wp-sentence-es").innerHTML = esc(r.sentence_es || "")
    + (r.sentence_es && r.sentence_by === "deepl" ? ` <small title="${esc(t("wp.by_deepl"))}">DeepL</small>` : "");
  // The senses, numbered: clicking one makes the card with that translation.
  // With no senses the glosses will do (German has nothing else) or the single
  // translation, which is all there is with a base other than Spanish.
  const gl = (r.glosses || []).slice(0, 4).map((g) => ({ es: g.es, pos: "" }));
  const x = r.expression;                    // «faire semblant»: «fingir» (to pretend)
  const senses = r.senses.length ? r.senses
    : r.word_es ? [{ es: r.word_es, pos: "" }, ...gl.filter((g) => g.es !== r.word_es)] : gl;
  const xRow = !x ? "" : `<button type="button" class="sense expr${x.first ? " active" : ""}" data-es="${esc(x.es)}" data-word="${esc(x.entry)}"><span><b>${esc(x.entry)}</b> ${
    esc(x.es)} <small>${esc([slangLabel(x), t("wp.expression")].filter(Boolean).join(", "))}</small></span></button>`;
  const rows = senses.slice(0, 5).map((s, i) => {
    const p = [slangLabel(s), posLabel(s.pos) === pos ? "" : posLabel(s.pos)].filter(Boolean).join(", ");
    return `<button type="button" class="sense${i === r.active && !x?.first ? " active" : ""}" data-es="${esc(s.es)}"><i>${i + 1}.</i><span>${esc(s.es)}${
      p ? ` <small>${esc(p)}</small>` : ""}</span></button>`;
  }).join("");
  $("wp-senses").innerHTML = (x?.first ? xRow + rows : rows + xRow) || `<p class="dim">${esc(t("wp.no_senses"))}</p>`;
  if (r.pending) $("wp-senses").insertAdjacentHTML("beforeend", `<p class="dim">${esc(t("wp.pending"))}</p>`);
  for (const sp of $("wp-senses").querySelectorAll(".sense")) {
    sp.title = t(sp.dataset.word ? "wp.expression_tip" : "wp.sense_tip");
    sp.onclick = () => { POP.chosen = sp.dataset.es; POP.word = sp.dataset.word || POP.selection; mineFromPopup(); };
  }
  if (r.senses.length && r.active >= 0) POP.active_es = r.senses[r.active].es;
  const uds = (r.userdefs || []).slice(0, 4);
  $("wp-userdefs").hidden = !uds.length;
  $("wp-userdefs").innerHTML = uds.map((u) =>
    `<div class="wp-gl">${esc(u.text)} <small class="dim">${esc(u.source)}</small></div>`).join("");
  voiceButtons(r);
  // the rest is folded away
  // the slang's original definition: the translation is automatic
  const orig = [...(x ? [x] : []), ...r.senses.slice(0, 5)].filter((s) => s.en && s.en !== s.es);
  $("wp-gloss").hidden = !((r.senses.length && gl.length) || orig.length);
  $("wp-gloss").innerHTML = gl.map((g) => `<div class="wp-gl">${esc(g.es)}</div>`).join("")
    + orig.map((s) => `<div class="wp-gl">${esc(s.en)} <small class="dim">${esc(slangLabel(s))}</small></div>`).join("");
  $("wp-dict").hidden = !(SETTINGS?.online_enabled);
  $("wp-conj-btn").hidden = !r.verb;           // Catalan, French and Spanish have a table
  syncWpMore();
  renderExamples(r);
}

// "More about this word" only appears if there is something inside
function syncWpMore() {
  $("wp-more").hidden = ["wp-gloss", "wp-dict"].every((i) => $(i).hidden)
    && !$("wp-examples").innerHTML;
}
// on unfolding it the window grows: towards the side away from the word
$("wp-more").addEventListener("toggle", () => { if (POP?.anchor) positionPopup(POP.anchor); });

async function openConj(verb, clicked) {
  if (!verb) return;
  // studying the conjugation: the video stays still and the popup doesn't
  // auto-close behind (otherwise, moving the mouse out resumed the video).
  V.pause(); RESUME = false;
  PINNED = true; clearTimeout(CLOSE_TIMER);
  $("conj-title").textContent = t("conj.btn") + " — " + verb;
  $("conj-body").innerHTML = '<p class="dim">…</p>';
  $("conj-view").hidden = false;
  const table = await api("/api/conjugation?lemma=" + encodeURIComponent(verb));
  $("conj-body").innerHTML = renderConjTable(table, clicked);
}

// A block for each tense, with who beside each form. What the tense means, with a verb
// everybody knows («hablaba»); and the word that was clicked, marked wherever it is.
function renderConjTable(table, clicked = "") {
  if (!table?.moods?.length) return `<p class="dim">${esc(t("conj.none"))}</p>`;
  const word = clicked.toLowerCase().replace(/’/g, "'");
  const here = (form) => !!word && form.toLowerCase().split(", ").some((f) => f === word || f.startsWith(word + "-"));
  // «allées» is the participle of aller, and «cansada» that of cansar
  const agrees = (form) => [word.replace(/e?s?$/, ""), word.replace(/[oa]s?$/, "o")].includes(form.toLowerCase());
  const mark = (form, yes = here(form)) => (yes ? `<mark>${esc(form)}</mark>` : esc(form));
  const said = (key) => (UILANG === SETTINGS?.language ? "" : t("conj.h." + key));       // in one's own language there's nothing to explain
  const tense = (te) => `<section class="cj-t"><h4>${esc(te.tense)}</h4><p class="cj-h">${esc(said(te.key))}</p>${te.rows.map(([who, form]) =>
    `<div><span>${esc(who)}${who && !who.endsWith("'") ? " " : ""}</span>${mark(form)}</div>`).join("")}</section>`;
  return `<p class="conj-nf">${table.nonfinite.map((n, i) => `<span>${esc(n.name)} <b>${mark(n.form, here(n.form) || i === 2 && agrees(n.form))}</b></span>`).join("")}</p>`
    + (table.with_object ? `<p class="conj-nf">${esc(t("conj.with_object", table.with_object))}</p>` : "")
    + `<div class="cj-all">${table.moods.map((m) => `<section${m.tenses.length > 1 ? "" : ' class="one"'}><h3>${esc(m.mood)}</h3><div class="cj-g">${
      m.tenses.map(tense).join("")}</div></section>`).join("")}</div>`;
}
$("wp-conj-btn").onclick = () => openConj(POP?.lookup?.verb, POP?.selection);
function closeConj() { $("conj-view").hidden = true; closePopup(); }
$("conj-close").onclick = closeConj;
$("conj-view").onclick = (e) => { if (e.target === $("conj-view")) closeConj(); };

// sentences from the content itself where the same lemma appears (lazy load)
async function renderExamples(r) {
  if (!r._examples) {
    const ex = await api(`/api/examples?lemma=${encodeURIComponent(r.lemma)}` +
      `&session_id=${SESSION.id}&index=${POP ? POP.segIndex : -1}` +
      (POP && SEGS[POP.segIndex] ? `&start=${SEGS[POP.segIndex].start}` : ""));
    r._examples = ex.examples || [];
  }
  if (!POP || POP.lookup !== r) return;
  $("wp-examples").innerHTML = r._examples.slice(0, 3).map((e) =>
    `<div class="wp-ex" title="${esc(e.session_title)}">${esc(e.text)}</div>`).join("");
  syncWpMore();
}

for (const b of $("wp-status").querySelectorAll("button"))
  b.onclick = () => { if (POP) setStatus(POP.lemma, b.dataset.st); };

// if the overlay re-rendered (state change, sync…), the anchor span dies: the
// equivalent token is located again in the new DOM
function refindAnchor() {
  if (!POP) return null;
  // search only in the place of origin: the same word of the same sentence also
  // appears elsewhere (subtitle, transcript) and it must not jump there
  const where = POP.from === "reader" ? `#reader-page .rd-s[data-i="${POP.segIndex}"] .t`
    : POP.from === "segs" ? `#seg-${POP.segIndex} .t`
    : POP.segIndex === CUR ? "#overlay-ca .t"
    : null;                                        // other sentence: don't re-attach
  if (!where) return null;
  return [...document.querySelectorAll(where)]
    .find((e) => e.textContent === POP.selection && onScreen(e)) || null;
}
// A word that is still on the page but can't be seen (closed panel, hidden tab)
// measures zero, and the window went to the top left corner (8, 12): only a
// word that is visible will do for placing it.
function onScreen(el) {
  return !!el && el.isConnected && el.getClientRects().length > 0;
}

// after repainting (state change, sync…) the open popup follows its word
function reanchorPopup() {
  if (!POP || !POP.anchor || POP.anchor.isConnected) return;
  if (WP.hidden) return;                 // closed by the user: don't reopen
  positionPopup(POP.anchor);
}

// box around the word whose window is open (only one at a time)
function markPopWord(el) {
  for (const o of document.querySelectorAll(".t.wp-cur")) o.classList.remove("wp-cur");
  if (el) el.classList.add("wp-cur");
}

function positionPopup(anchorEl) {
  if (!onScreen(anchorEl)) {
    anchorEl = refindAnchor();
    if (!anchorEl) return;               // no anchor: keep the current position
    POP.anchor = anchorEl;
  }
  markPopWord(anchorEl);                 // the only place the anchor is set
  const pop = $("word-pop");
  const rect = anchorEl.getBoundingClientRect();
  pop.hidden = false;
  // with the word inside the video, the window doesn't leave it; outside (column,
  // word list, reader) the limits are those of the browser window
  const wrap = $("video-wrap");
  const inVideo = !!wrap && wrap.contains(anchorEl);
  const box = inVideo ? wrap.getBoundingClientRect()
    : { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight };
  pop.style.maxWidth = inVideo && box.right - box.left < 345 + 16
    ? (box.right - box.left - 16) + "px" : "";
  const w = pop.offsetWidth || 345, gap = 12;
  const x = Math.min(Math.max(box.left + 8, rect.left + rect.width / 2 - w / 2),
                     box.right - w - 8);
  pop.style.left = Math.round(x) + "px";   // with half a pixel, the button edges got clipped
  // R30: the window doesn't leave the screen or cover the title bar; if the
  // content doesn't fit, it scrolls inside. With the bar in view the top limit
  // is its lower edge; without it (embedded Netflix, fake or real full screen)
  // it is 8 px. Inside the video, the limits are also the video's.
  const tb = $("titlebar");
  const tbShown = !EMBED && !document.fullscreenElement &&
    !document.querySelector("#video-col.fake-fs") && tb && tb.offsetParent !== null;
  let topLimit = tbShown ? tb.getBoundingClientRect().bottom + 8 : 8;
  if (inVideo) topLimit = Math.max(topLimit, box.top + 8);
  const bottomLimit = inVideo ? box.bottom - 8 : window.innerHeight - 8;
  // Migaku style: it never covers the word. With room above, it anchors by its
  // LOWER edge (grows upwards as async content arrives); if not, it goes below
  // anchored by the top. So the popup never expands over the word.
  // Inside the video the side with more room inside the video is chosen.
  const roomAbove = rect.top - gap - topLimit, roomBelow = bottomLimit - rect.bottom - gap;
  const above = inVideo ? roomAbove >= roomBelow : rect.top >= window.innerHeight - rect.bottom;
  if (above) {
    pop.style.top = "auto";
    pop.style.bottom = Math.max(8, window.innerHeight - rect.top + gap) + "px";
  } else {
    pop.style.bottom = "auto";
    pop.style.top = Math.max(8, rect.bottom + gap) + "px";
  }
  const room = above ? roomAbove : roomBelow;
  pop.style.maxHeight = Math.max(120, room) + "px";
  // Migaku-style arrow pointing at the word: horizontally at the word's centre
  // (clipped to the popup's width), above or below depending on the side.
  const arrow = $("wp-arrow");
  if (arrow) {
    const cx = rect.left + rect.width / 2 - x;      // centre of the word rel. to the popup
    arrow.style.left = Math.min(Math.max(16, cx), w - 16) + "px";
    arrow.classList.toggle("down", above);          // popup above → arrow below
    arrow.classList.toggle("up", !above);
  }
}

function closePopup() {
  $("word-pop").hidden = true;
  POP = null; PINNED = false;
  clearTimeout(HOVER_TIMER); clearTimeout(CLOSE_TIMER);
  if (RESUME) { RESUME = false; V.play(); }
}
const WP = $("word-pop");
// six places hide the window without going through closePopup(): on hiding,
// always remove the box
new MutationObserver(() => { if (WP.hidden) markPopWord(null); })
  .observe(WP, { attributes: true, attributeFilter: ["hidden"] });
WP.onmouseenter = () => clearTimeout(CLOSE_TIMER);
WP.onmouseleave = () => { if (!PINNED) scheduleClose(); };
document.addEventListener("click", (e) => {
  if (!$("word-pop").hidden && !$("word-pop").contains(e.target) && !e.target.classList?.contains("t"))
    closePopup();
});
// In a book there is no recorded sentence: the speaker says the word (Piper
// voice or espeak), and a second icon doing the same is redundant. The
// phonetics stay.
function voiceButtons(r) {
  const book = VIEW === "reader", voice = !!(r.ipa || r.tts), b = $("wp-replay");
  $("wp-say").hidden = book ? !r.ipa : !voice;
  b.hidden = book && !voice;
  b.title = t(book ? "tip.wp_say" : "tip.wp_replay");
  b.setAttribute("aria-label", b.title);
}
// the sentence again: the video's or, when reading a book, the word in the app's voice
$("wp-replay").onclick = () => {
  if (!POP) return;
  if (VIEW === "reader") $("wp-say").click(); else gotoSeg(POP.segIndex);
};
$("wp-card").onclick = () => mineFromPopup();
$("wp-edit").onclick = () => editFromPopup();
$("wp-say").onclick = async () => {
  if (!POP) return;
  const r = await api("/api/tts?text=" + encodeURIComponent(POP.selection));
  if (r.file) new Audio("/media/" + r.file).play().catch(() => {});
};
$("wp-dict").onclick = async () => {
  if (!POP) return;
  $("wp-def").hidden = false; $("wp-def").textContent = "…";
  const r = await api("/api/define?word=" + encodeURIComponent(POP.lemma || POP.selection));
  $("wp-def").textContent = r.text || t("wp.no_dict");
};
// What the card is made from: what you clicked or, if the window shows an
// expression up front («faire semblant»), the whole expression, not the lone word
function popCard() {
  const x = POP.lookup?.expression;
  if (!POP.chosen && x?.first) return [x.entry, x.es];
  return [POP.word || POP.selection, POP.chosen || ""];
}

function mineFromPopup() {
  if (!POP) return;
  const { segIndex } = POP, [word, es] = popCard();
  closePopup();
  mineQuick(segIndex, word, es);
}

function editFromPopup() {
  if (!POP) return;
  const { segIndex } = POP, [word] = popCard();
  closePopup();
  mine(segIndex, word);
}

// background mining: creates + sends to Anki with no panel and no pause
async function mineQuick(segIndex, selection, paraula_es = "") {
  if (NF_CAPTURING) return;      // the key again, with the line still recording
  const segStart = SEGS[segIndex]?.start, sid = SESSION.id;    // before any waiting
  // over Netflix, asbplayer records the line first: the card comes with its audio
  if (EMBED && !SEGS[segIndex]?.audio_file) await nfCapture(segIndex);
  lineToast(t("ts.card_making"));
  MINING++;
  let r;
  try {
    r = await api("/api/cards/mine", {
      method: "POST",
      body: JSON.stringify({ session_id: sid, segment_index: segIndex,
        seg_start: segStart, selection, paraula_es, offset: OFFSET, rate: RATE, kind: cardKind() }),
    });
  } finally { MINING--; }
  if (r.error) { toast(errMsg(r), "err"); return; }
  if (r.word_status) STATUS[r.lema] = r.word_status;
  renderSegs(); renderOverlay(); updateComp(); refreshAnki();
  if (r.voiced) lineToast(t("ts.card_voiced", r.paraula), "ok");
  else if (r.duplicate) lineToast(t("ts.card_dup", r.paraula), "err");
  else lineToast(r.sent_now ? t("ts.card_sent", r.paraula) : t("ts.card_queued", r.paraula),
             r.sent_now ? "ok" : "err");
  if (!r.duplicate) sampleTip(r);
  nfCardToast({ ...r, sid, start: segStart });
  if (r.explain) explainMade({ sid, i: segIndex, start: segStart, word: selection });
}

// ---------- mining ----------
async function mine(segIndex, selection, padB = 0, padA = 0, extra = {}) {
  if (NF_CAPTURING) return;
  const segStart = SEGS[segIndex]?.start, sid = SESSION.id;    // before any waiting
  // over Netflix, asbplayer first records the line (plays it once, with the
  // overlay hidden): the editor opens with its audio and image already there
  if (EMBED && !SEGS[segIndex]?.audio_file) await nfCapture(segIndex);
  V.pause();
  PAD = { b: padB, a: padA };
  lineToast(t("ts.card_making"));
  MINING++;
  let p;
  try {
    p = await api("/api/cards/preview", {
      method: "POST",
      body: JSON.stringify({ session_id: sid, segment_index: segIndex,
        seg_start: segStart, selection, pad_before: padB, pad_after: padA, offset: OFFSET, rate: RATE }),
    });
  } finally { MINING--; }
  if (p.error) { toast(errMsg(p), "err"); return; }   // e.g. the line is gone: no empty editor
  CARD = { ...p, session_id: sid, segment_index: segIndex, seg_start: segStart };
  // the animated clip (WebP) replaces the static screenshot when there is one
  CARD.image_file = p.clip_file || p.image_file;
  $("c-paraula").value = p.paraula;
  $("c-paraula-es").value = extra.chosen || p.paraula_es;
  $("c-frase").value = p.frase;
  $("c-frase-es").value = p.frase_es;
  // "‹+" / "+›" redo the preview: what you already typed stays
  if (!padB && !padA) {
    $("c-definicio").value = p.definicio || "";
    $("c-exemples").value = p.exemples || "";
    $("c-notes").value = p.notes || "";         // what was explained of it (explain.js)
  }
  $("c-meta").textContent = [p.headword || p.lema, posLabel(p.pos),
    `${freqLabel(p.freq_rank)} (zipf ${p.freq_zipf.toFixed(1)})`, p.font].filter(Boolean).join(" · ");
  $("senses").innerHTML = p.senses.map((s) =>
    `<span class="sense" data-es="${esc(s.es)}">${esc(s.es)} <small>${esc([slangLabel(s), posLabel(s.pos)].filter(Boolean).join(", "))}</small></span>`).join("");
  for (const sp of $("senses").children)
    sp.onclick = () => { $("c-paraula-es").value = sp.dataset.es; };
  // An src="" leaves the broken image icon (and in some browsers requests the
  // page again). Book cards carry no image, so the element is hidden instead
  // of being left empty.
  const conAudio = !!p.audio_file, conImagen = !!CARD.image_file;
  $("c-audio").hidden = !conAudio;
  $("c-image").hidden = !conImagen;
  if (conAudio) $("c-audio").src = "/media/" + p.audio_file;
  else $("c-audio").removeAttribute("src");
  if (conImagen) $("c-image").src = "/media/" + CARD.image_file;
  else $("c-image").removeAttribute("src");
  openCard();
  if (!padB && !padA) explainEditor(p.explain ? { sid, i: segIndex, start: segStart, word: selection } : null);
  if (p.audio_file) $("c-audio").play().catch(() => {});
}

// the card's line is found by its start, not by its number
const cardLine = () => SEGS.findIndex((s) => s.start === CARD.seg_start);
function padCard(db, da) {
  if (!CARD) return;
  const i = cardLine();
  if (i < 0) { toast(t("ts.card_gone"), "err"); return; }
  mine(i, $("c-paraula").value, PAD.b + db, PAD.a + da);
}
$("pad-before").onclick = () => padCard(1, 0);
$("pad-after").onclick = () => padCard(0, 1);
$("c-cancel").onclick = () => closeCard();

async function sendCard() {
  if (!CARD) return;
  const body = {
    session_id: CARD.session_id, segment_index: CARD.segment_index,
    seg_start: CARD.seg_start,
    paraula: $("c-paraula").value, lema: CARD.lema, pos: CARD.pos,
    paraula_es: $("c-paraula-es").value,
    frase: $("c-frase").value, frase_es: $("c-frase-es").value,
    definicio: $("c-definicio").value, exemples: $("c-exemples").value,
    notes: $("c-notes").value,
    freq_rank: CARD.freq_rank, audio_file: CARD.audio_file,
    image_file: CARD.image_file, font: CARD.font, kind: cardKind(),
  };
  const why = EDIT_WHY;
  EDIT_WHY = null;                       // what comes from now on isn't in what is sent
  const r = await api("/api/cards", { method: "POST", body: JSON.stringify(body) });
  closeCard();
  if (r.word_status) STATUS[CARD.lema] = r.word_status;
  renderSegs();
  if (PANEL_MODE === "subs") scrollBrowserTo(CUR);
  renderOverlay();
  updateComp();
  refreshAnki();
  if (r.voiced) lineToast(t("ts.card_voiced", body.paraula), "ok");
  else if (r.duplicate) lineToast(t("ts.card_dup", body.paraula), "err");
  else lineToast(r.sent_now ? t("ts.card_added") : t("ts.card_queue"), r.sent_now ? "ok" : "err");
  if (!r.duplicate) sampleTip(r);
  nfCardToast({ ...r, paraula: body.paraula, sid: body.session_id, start: body.seg_start });
  if (!r.error && !r.duplicate && !r.voiced) explainSent(why);
}
$("c-send").onclick = sendCard;

// ---------- keyboard (Migaku map + states) ----------
// A/← previous · D/→ next · S/↓ repeat · W/↑ hide subs · shift+W hide ES ·
// G browser · C copy · Q mine · 1-4 state · E dual · P auto-pause · F full screen
// V see the blurred translation · shift+V blur it or not
document.addEventListener("keydown", (e) => {
  // the sidebar (⌃⌘S, or Ctrl+Shift+S off the Mac), also with focus in a field.
  // Embedded there is no sidebar: the key stays the player's.
  if (!EMBED && LMNav.isSidebarShortcut(e, IS_MAC)) {
    e.preventDefault(); sbStep("toggle"); return;
  }
  if (BEST_JOB?.tape) { bestTapeKey(e); return; }       // lines being played again (best.js)
  if (dictKey(e)) return;                // writing what is heard, no letter is a shortcut
  // the file input isn't a typing field: only Space and Enter belong to it
  const typing = e.target.tagName === "INPUT" && (e.target.type !== "file" || e.key === " " || e.key === "Enter");
  if (typing || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT" || e.target.isContentEditable) {
    // the half-made card stays in Library: Enter in a field on another page
    // doesn't send it
    if (e.key === "Enter" && !e.shiftKey && PAGE === LMNav.homeOf(VIEW) && !$("card-panel").hidden) { e.preventDefault(); sendCard(); }
    return;
  }
  if (e.key === "Escape" && !$("more-menu").hidden) {
    closeMoreMenu(); $("more-btn").focus();   // the menu is the topmost thing
    return;
  }
  if (e.key === "Escape") {
    // pages aren't closed with Esc: only what sits on top
    closePopup(); closeCard(); closeSync(); closeKeys(); if (WEB_CHOOSING) webClose();
    $("help-view").hidden = true; $("conj-view").hidden = true;
    if ($("video-col").classList.contains("fake-fs")) setFakeFs(false);
    sbStep("escape");                   // and the sidebar, if on top
    return;
  }
  if (e.key === "?") { e.preventDefault(); toggleHelp(); return; }
  // with focus on a menu item or on the list of words, Space and Enter activate it (they
  // don't pause the video)
  if ((e.key === " " || e.key === "Enter") && e.target.closest?.("#more-menu, #best-view")) return;
  // player and reader keys, only with it in view
  const target = LMNav.keysTarget({ page: PAGE, view: VIEW,
    blocked: CAPTURING || !!document.querySelector("dialog[open]") || !$("conj-view").hidden || !$("keys-view").hidden });
  if (target === "reader") { readerKey(e); return; }
  if (target !== "player") return;
  const k = e.key.toLowerCase();
  const statusKeys = { "1": "unknown", "2": "learning", "3": "known", "4": "ignored", "5": "tracking" };
  if (e.key === " ") { e.preventDefault(); V.paused ? V.play() : V.pause(); return; }
  if (statusKeys[e.key]) {
    const lemma = (POP && !$("word-pop").hidden) ? POP.lemma : HOVER?.lemma;
    if (lemma) setStatus(lemma, statusKeys[e.key]);
    else lineToast(t("ts.hover", e.key), "err");
    return;
  }
  if (e.key === "[") { e.preventDefault(); bumpOffset(-0.1); return; }
  if (e.key === "]") { e.preventDefault(); bumpOffset(0.1); return; }
  if (k === "k") { setCondensed(!CONDENSED); return; }
  if (arrowsScrollList(e)) return;
  // remappable letter keys (settings) + fixed arrows
  const act = KEY2ACTION[k] ||
    ({ ArrowLeft: "prev", ArrowRight: "next", ArrowDown: "replay", ArrowUp: "subs" })[e.key];
  if (act === "prev") { e.preventDefault(); prevSeg(); }
  else if (act === "next") { e.preventDefault(); nextSeg(); }
  else if (act === "replay") { e.preventDefault(); replaySeg(); }
  else if (act === "subs") {
    e.preventDefault();
    toggleHidden(e.shiftKey);
  }
  else if (act === "browser") toggleBrowser();
  else if (act === "copy" && CUR >= 0) {
    // embedded and with focus on Netflix, that page writes the clipboard
    if (EMBED && !document.hasFocus()) {
      embedPost({ type: "cmd", op: "copy", text: SEGS[CUR].text });
      lineToast(t("ts.copied"), "ok");
    } else navigator.clipboard.writeText(SEGS[CUR].text).then(() => lineToast(t("ts.copied"), "ok"));
  }
  else if (act === "mine") {
    const inPop = POP && !$("word-pop").hidden;
    const seg = inPop ? POP.segIndex : HOVER?.segIndex;
    const [sel, chosen] = inPop ? popCard() : [HOVER?.text, ""];
    if (sel === undefined) { lineToast(t("ts.hover", (SETTINGS?.keymap?.mine || "Q").toUpperCase()), "err"); return; }
    if (inPop) closePopup();
    if (e.shiftKey) mine(seg, sel);
    else mineQuick(seg, sel, chosen);
  }
  else if (act === "dual") setDual(!DUAL);
  else if (act === "reveal") { if (e.shiftKey) setBlur(!blurOn(), true); else revealEs(); }
  else if (act === "autopause") setAutopause(!AUTOPAUSE, true);
  else if (act === "dictation") { e.preventDefault(); toggleDict(true); }   // or the letter goes into the box
  else if (act === "fullscreen") toggleFullscreen();
  else if (act === "recommended") nextRec();
  else if (!act && k === "y") toggleSync();
  // Cancel and Make card already respond to Enter by themselves
  else if (e.key === "Enter" && !$("card-panel").hidden && !e.target.closest?.("#c-cancel, #c-send")) sendCard();
});

// ---------- settings ----------
// the order fixes how they're listed in settings and in help; the label is
// resolved when painting (a fixed object would stay in the load language)
const ACTIONS = ["prev", "next", "replay", "mine", "subs", "browser",
                 "copy", "dual", "reveal", "autopause", "dictation", "fullscreen", "recommended"];
const actionLabel = (a) => t("act." + a);

function rebuildKeymap() {
  KEY2ACTION = {};
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  for (const [act, key] of Object.entries(km)) KEY2ACTION[key] = act;
}

// the keys shown by the "More" menu are the ones the user has set
function syncMenuKeys() {
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  for (const a of ["dual", "autopause", "dictation", "browser"])
    $(a + "-btn").querySelector("kbd").textContent = (km[a] || "").toUpperCase();
  $("blur-btn").querySelector("kbd").textContent = "⇧" + revealKey();
  $("nf-blur").title = `${t("act.blur")} (⇧${revealKey()})`;
  $("blur-btn").title = $("set-blur-note").textContent = t("set.blur_note", revealKey());
  const mine = (km.mine || "").toUpperCase();
  $("wp-card").querySelector("kbd").textContent = mine;
  $("wp-edit").querySelector("kbd").textContent = mine && "⇧" + mine;
}

function applySettings() {
  document.documentElement.style.setProperty("--sub-scale", SETTINGS.sub_scale);
  setUILang(SETTINGS.ui_lang || "auto");         // "auto" → browser language
  renderTitlebar();                              // the page name, in the new language
  $("set-ui-lang").value = SETTINGS.ui_lang || "auto";
  $("set-card-layout").value = SETTINGS.card_layout || "reading";
  paintCards();
  $("set-card-sentences").value = String(SETTINGS.card_sentences || 1);
  $("set-card-examples").value = String(SETTINGS.card_examples ?? 2);
  // The server can't see navigator.languages, so it resolves "auto" as English.
  // On first run we fix the real value here: only someone with the interface
  // in Spanish translates into Spanish.
  if (SETTINGS.base_language === "auto") {
    saveSettings({ base_language: detectUILang() === "es" ? "es" : "en" });
  }
  rebuildKeymap();
  syncMenuKeys();
  renderKeyEditor();
  if (USERDICTS) renderUserdicts(USERDICTS);
  paintExplain();
  $("set-sub-scale").value = Math.round(SETTINGS.sub_scale * 100);
  $("set-sub-val").textContent = Math.round(SETTINGS.sub_scale * 100);
  $("set-dual").checked = SETTINGS.dual_default;
  paintBlur();
  $("set-autopause").checked = SETTINGS.autopause_default;
  $("set-speed").value = String(SETTINGS.speed_default);
  $("set-ipa").checked = SETTINGS.ipa_enabled;
  $("set-online").checked = SETTINGS.online_enabled;
  $("set-update-notice").checked = SETTINGS.update_notice;
  renderUpdateNotice();
  $("set-audio-trim").checked = SETTINGS.audio_trim;
  $("set-port").value = SETTINGS.anki_port ?? "";
  // language: the selector only appears when more than one profile can be activated
  const langs = (SETTINGS.languages || []).filter((l) => l.available);
  $("set-lang-section").hidden = langs.length <= 1;
  $("set-language").innerHTML = langs.map((l) =>
    `<option value="${l.code}"${l.code === SETTINGS.language ? " selected" : ""}>${l.name}</option>`).join("");
  paintLangMenu();
  // base language (translate into): only if the study language offers alternatives
  const bases = SETTINGS.bases || [{ code: "es", name: "Español" }];
  const activeBase = SETTINGS.base_language_effective || "es";
  const baseHidden = bases.length <= 1;
  $("set-base-section").hidden = baseHidden;
  $("set-base-note").hidden = baseHidden;   // the note goes below the rows, not inside
  $("set-base").innerHTML = bases.map((b) =>
    `<option value="${esc(b.code)}"${b.code === activeBase ? " selected" : ""}>${esc(b.name)}</option>`).join("");
  // recommendation level (minimum zipf): the saved value marks the option
  const rz = String(SETTINGS.rec_min_zipf ?? 3.5);
  const recSel = $("set-rec-level");
  recSel.value = [...recSel.options].some((o) => o.value === rz) ? rz : "3.5";
  // "ES" labels on the card and on dual subs → active base language
  const baseTag = activeBase.toUpperCase();
  $("lbl-word-es").textContent = t("card.word") + " " + baseTag;
  $("lbl-sentence-es").textContent = t("card.sentence") + " " + baseTag;
  $("dual-btn").title = t("dual.title", baseTag);
  // Whisper selector according to the active language (the Catalan AINA model
  // must not be offered for transcribing German, etc.)
  const wm = SETTINGS.whisper_models || [];
  if (wm.length) {
    const WLBL = {
      "catala-large": t("wh.catala"),
      "large-v3": t("wh.large"),
      "small": t("wh.small"),
      "yue-small": t("wh.yue_small"),
      "yue-large": t("wh.yue_large"),
    };
    $("model-select").innerHTML = wm.map((k) =>
      `<option value="${esc(k)}"${k === SETTINGS.default_whisper ? " selected" : ""}>${esc(WLBL[k] || k)}</option>`).join("");
  }
  renderSources();                    // where to watch, in the active language
  refreshWatch();
  syncSampleCta();                    // is there a sample in this language?
  if (PAGE === "tutoriales") loadTutorials();
}

async function loadSettings() {
  SETTINGS = await api("/api/settings");
  applySettings();
}

async function saveSettings(partial) {
  const r = await api("/api/settings", { method: "POST", body: JSON.stringify(partial) });
  if (r.error) { toast(errMsg(r), "err"); return; }
  SETTINGS = r;
  applySettings();
}

// ---------- report a problem ----------
// Nothing is sent by itself: the text is prepared and shown, and opening GitHub
// (where you have to press "Submit") is the user's decision.
async function buildReport() {
  const what = $("report-what").value.trim();
  const r = await api("/api/diagnostics?extra=" + encodeURIComponent(what));
  if (r.error) { toast(errMsg(r), "err"); return null; }
  $("report-text").textContent = r.report;
  $("report-preview").hidden = false;
  return r;
}
$("report-open").onclick = async () => {
  const r = await buildReport();
  if (r) window.open(r.issue_url, "_blank", "noopener");
};
$("report-copy").onclick = async () => {
  const r = await buildReport();
  if (!r) return;
  try {
    await navigator.clipboard.writeText(r.report);
    toast(t("ts.report_copied"), "ok");
  } catch {
    toast(t("ts.report_manual"), "err");
  }
};

function renderKeyEditor() {
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  $("set-keys").innerHTML = ACTIONS.map((a) =>
    `<div class="set-row"><label>${actionLabel(a)}</label>
     <button class="keybtn" data-act="${a}">${CAPTURING === a ? t("keys.press") : (km[a] || "?").toUpperCase()}</button></div>`).join("");
  for (const b of $("set-keys").querySelectorAll(".keybtn"))
    b.onclick = () => { CAPTURING = b.dataset.act; renderKeyEditor(); };
}

// ---------- shortcut help overlay (? key) ----------
// resolved when painting so it follows the active language
const helpFixed = () => [
  [t("keys.space"), t("hf.space")],
  ["1 – 5", t("hf.states")],
  ["Q / ⇧Q", t("hf.card")],
  ["[  ]", t("hf.sync")],
  ...(syncKey() ? [["Y", t("sync.title")]] : []),
  ["K", t("hf.condensed")],
  ["⏎", t("hf.send")],
  ["? ", t("hf.help")],
];
function renderHelp(target = $("help-body")) {
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  const row = (k, d) => `<div class="help-row"><kbd>${k}</kbd><span>${d}</span></div>`;
  const remap = ACTIONS
    .map((a) => row((km[a] || "?").toUpperCase(), actionLabel(a))).join("");
  const fixed = helpFixed().map(([k, d]) => row(k, d)).join("");
  target.innerHTML =
    `<div class="help-cols">
       <div><h3>${t("help.playback")}</h3>${remap}</div>
       <div><h3>${t("help.fixed")}</h3>${fixed}</div>
     </div>
     <h3>${t("help.rec_title")}</h3>
     <div class="rec-legend">
       <span><i class="rec-sw green"></i>${t("help.rec_green", (km.recommended || "r").toUpperCase())}</span>
       <span><i class="rec-sw blue"></i>${t("help.rec_blue")}</span>
     </div>
     <p class="dim">${t("help.rec_note")}</p>
     <p class="dim">${t("help.remap_note")}</p>
     <p class="dim">${t("help.reader_note")}</p>`;
}
async function loadTutorials() {
  renderChapters();
  renderHelp($("tut-keys"));
  $("tut-first").hidden = !SETTINGS?.has_sample;
  $("tut-first-p").textContent = t("tut.first_p", activeLangName());
  await Promise.all([refreshNeeds(), refreshKeys()]);
}
function toggleHelp() {
  const v = $("help-view");
  if (v.hidden) renderHelp();
  v.hidden = !v.hidden;
}
$("help-close").onclick = () => { $("help-view").hidden = true; };
$("help-view").onclick = (e) => { if (e.target === $("help-view")) $("help-view").hidden = true; };

// capturing a new key (capture phase: it beats the global handler)
document.addEventListener("keydown", (e) => {
  if (!CAPTURING) return;
  e.preventDefault(); e.stopPropagation();
  const k = e.key.toLowerCase();
  const act = CAPTURING; CAPTURING = null;
  if (!/^[a-z]$/.test(k)) { toast(t("ts.keys_az"), "err"); renderKeyEditor(); return; }
  saveSettings({ keymap: { [act]: k } });
}, true);

$("set-keys-reset").onclick = () => saveSettings({ keymap: { ...DEFAULT_KEYMAP } });

let USERDICTS = null;                    // the last ones that arrived, to repaint on language change
function renderUserdicts(dicts) {
  USERDICTS = dicts;
  $("set-userdict-list").innerHTML = dicts.length
    ? dicts.map((d) => `<div class="set-row"><label>${esc(d.name)} <small class="dim">(${esc(d.entries === 1 ? t("set.userdict_n.one") : t("set.userdict_n", fmtInt(d.entries)))})</small></label><button class="small ud-rm" data-slug="${esc(d.slug)}">${esc(t("set.userdict_rm"))}</button></div>`).join("")
    : `<p class="dim">${esc(t("set.userdict_none"))}</p>`;
  for (const b of $("set-userdict-list").querySelectorAll(".ud-rm"))
    b.onclick = async () => {
      const r = await api("/api/userdict/remove", { method: "POST", body: JSON.stringify({ slug: b.dataset.slug }) });
      renderUserdicts(r.dicts || []);
    };
}
// ---------- the macOS translator ----------
async function refreshMacTranslator() {
  let mac = "";
  try { mac = (await api("/api/translator")).mac; } catch { /* noop */ }
  $("sec-ajustes-mac").hidden = !mac;
  if (mac) $("set-mac-status").textContent = t(mac === "installed" ? "set.mac_on" : "set.mac_get");
}
// ---------- DeepL with each person's own key ----------
let DEEPL = { set: false };              // what is saved, without the key: GET /api/deepl
function renderDeepl(r) {
  DEEPL = r;
  $("set-deepl-new").hidden = r.set;
  $("set-deepl-on").hidden = !r.set;
  if (!r.set) return;
  const n = (x) => x.toLocaleString(UILANG);
  $("set-deepl-status").textContent = r.problem
    ? t({ quota: "set.deepl_quota", key: "set.deepl_badkey", net: "set.deepl_net" }[r.problem])
    : r.limit ? t("set.deepl_used", n(r.used), n(r.limit)) : t("set.deepl_on");
}
async function refreshDeepl() {
  try { renderDeepl(await api("/api/deepl")); } catch { /* noop */ }
}
// "", or what went wrong. The key is put in in the window of the three steps (keys.js)
async function changeDeepl(path, body) {
  $("set-deepl-remove").disabled = true;
  try {
    const r = await api(path, { method: "POST", body: JSON.stringify(body) });
    if (r.error) return errMsg(r);
    // what was already looked up was translated with the other translator
    for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
    renderDeepl(r);
    return "";
  } catch {
    return t("err.deepl_net");
  } finally { $("set-deepl-remove").disabled = false; }
}
$("set-deepl-remove").onclick = async () => {
  const bad = await changeDeepl("/api/deepl/remove", {});
  toast(bad || t("set.deepl_removed"), bad ? "err" : "ok", null, bad ? 6000 : null);
};

async function refreshUserdicts() {
  try { renderUserdicts((await api("/api/userdict/list")).dicts || []); } catch { /* noop */ }
}
$("set-userdict-import").onclick = async () => {
  const path = $("set-userdict-path").value.trim();
  if (!path) return;
  $("set-userdict-import").disabled = true;
  toast(t("ts.dict_import"));
  const r = await api("/api/userdict/import", { method: "POST", body: JSON.stringify({ path }) });
  $("set-userdict-import").disabled = false;
  if (r.error) { toast(errMsg(r), "err"); return; }
  toast(t("ts.dict_done", r.name, r.entries), "ok");
  $("set-userdict-path").value = "";
  renderUserdicts(r.dicts || []);
};

// Pasting paths by hand failed for half of humanity (Linux file managers
// copy file:///…). The picker avoids the problem at the root.
$("set-userdict-pick").onclick = () => $("set-userdict-file").click();
$("set-userdict-file").onchange = async () => {
  const inp = $("set-userdict-file");
  const files = [...(inp.files || [])];
  if (!files.length) return;
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f));
  $("set-userdict-pick").disabled = true;
  toast(t("ts.dict_import"));
  const r = await api("/api/userdict/upload", { method: "POST", body: fd });
  $("set-userdict-pick").disabled = false;
  inp.value = "";                       // choose the same file again
  if (r.error) { toast(errMsg(r), "err"); return; }
  toast(t("ts.dict_done", r.name, r.entries), "ok");
  renderUserdicts(r.dicts || []);
};

async function openSettings() {
  refreshShare();
  refreshUserdicts();
  refreshDeepl(); refreshExplain(); refreshMacTranslator(); refreshCardDesign(); refreshNoteTypes(); oldRefresh();
  const st = await api("/api/anki/status");
  // the active language's deck may not exist in Anki yet (it's created with the
  // first card): if it isn't added, the dropdown showed another one
  const names = [...new Set([...(st.decks || []), st.deck || SETTINGS?.deck].filter(Boolean))];
  $("set-deck").innerHTML = names.map((d) =>
    `<option${d === st.deck ? " selected" : ""}>${esc(d)}</option>`).join("");
}

function renderShare(s) {
  $("set-share").checked = s.running;
  const info = $("share-info");
  info.hidden = !(s.running && s.urls.length);
  $("share-urls").innerHTML = (s.running ? s.urls : []).map((u) => `
    <div class="share-url">
      <img class="share-qr" alt="QR ${u.label}" src="/api/share/qr?url=${encodeURIComponent(u.url)}">
      <div class="share-url-body">
        <div class="share-url-label">${u.label}</div>
        <code>${u.url}</code>
        <button class="small share-copy" data-url="${u.url}">Copiar enlace</button>
      </div>
    </div>`).join("");
  info.querySelectorAll(".share-copy").forEach((b) => {
    b.onclick = () => { navigator.clipboard?.writeText(b.dataset.url); toast(t("ts.link_copied"), "ok"); };
  });
  let note = "";
  if (s.running) note += t("share.warn") + " ";
  if (!s.tailscale) note += t("share.ts_missing");
  else if (!s.tailscale_up) note += t("share.ts_off");
  else note += t("share.ts_on");
  $("share-note").textContent = note;
}

async function refreshShare() {
  try { renderShare(await api("/api/share/status")); }
  catch { $("share-section").hidden = true; }
}

$("set-share").onchange = async () => {
  $("set-share").disabled = true;
  const path = $("set-share").checked ? "/api/share/start" : "/api/share/stop";
  try {
    const s = await api(path, { method: "POST" });
    renderShare(s);
    toast(s.running ? t("ts.share_on") : t("ts.share_off"), s.running ? "ok" : "");
  } catch { toast(t("ts.share_err"), "err"); refreshShare(); }
  $("set-share").disabled = false;
};

// ---------- updates (host machine only; guests: 403) ----------
if (["localhost", "127.0.0.1"].includes(location.hostname))
  $("update-section").hidden = false;
$("update-check").onclick = async () => {
  $("update-status").textContent = t("set.upd_checking");
  $("update-apply").hidden = true;
  try {
    const r = await api("/api/update/check");
    if (r.error) { $("update-status").textContent = `${t("set.upd_err")}: ${errMsg(r)}`; return; }
    if (!r.git) { $("update-status").textContent = t("set.upd_nogit"); return; }
    if (r.behind > 0) {
      $("update-status").textContent = t("set.upd_avail", r.behind, r.latest);
      $("update-apply").hidden = false;
    } else {
      $("update-status").textContent = t("set.upd_ok", r.current);
    }
  } catch { $("update-status").textContent = t("set.upd_err"); }
};
// From Settings and from the window of a new version. True if it is in.
async function applyUpdate(says) {
  says.textContent = t("set.upd_updating");
  try {
    const r = await api("/api/update/apply", { method: "POST" });
    if (r.error) { says.textContent = `${t("set.upd_err")}: ${errMsg(r)}`; return false; }
    // the one installed with the .exe closes, and its installer opens it again.
    // Dependencies installed by the app itself (Mac/Linux): a restart is enough
    says.textContent = r.closing ? t("set.upd_closing")
      : r.deps_changed && !r.deps_installed ? t("set.upd_done_deps", r.installer) : t("set.upd_done");
    return true;
  } catch { says.textContent = t("set.upd_err"); return false; }
}
$("update-apply").onclick = async () => {
  $("update-apply").disabled = true;
  if (await applyUpdate($("update-status"))) $("update-apply").hidden = true;
  $("update-apply").disabled = false;
};

// A new version: a window when the app opens, and a line at the foot of the sidebar
let NEW_VERSION = "";
function renderUpdateNotice() {
  $("update-notice").hidden = !NEW_VERSION;
  $("update-notice").lastElementChild.textContent = NEW_VERSION && t("nav.update", NEW_VERSION);
}
async function refreshUpdateNotice({ opening = false } = {}) {
  let r = {};
  try { r = await api("/api/update/notice"); NEW_VERSION = r.latest || ""; } catch {}
  renderUpdateNotice();
  // not over a video already on: it will come the next time
  if (opening && NEW_VERSION && !r.later && !inSession() && !document.querySelector("dialog[open]")) openNewVersion();
}
function openNewVersion() {
  $("new-title").textContent = t("new.title", NEW_VERSION);
  $("new-says").textContent = "";
  $("new-go").hidden = false;
  $("new-later").textContent = t("new.later");
  $("new-dlg").showModal();
}
$("new-go").onclick = async () => {
  $("new-go").disabled = $("new-later").disabled = true;
  const done = await applyUpdate($("new-says"));
  $("new-go").disabled = $("new-later").disabled = false;
  if (!done) return;
  $("new-go").hidden = true;
  $("new-later").textContent = t("tip.close");
  NEW_VERSION = "";
  renderUpdateNotice();
};
$("new-later").onclick = () => $("new-dlg").close();
$("new-dlg").oncancel = (e) => { if ($("new-go").disabled) e.preventDefault(); };      // half way
// closed without updating, with the button or with Escape: not again for a week
$("new-dlg").onclose = () => {
  if (NEW_VERSION) api("/api/update/later", { method: "POST" }).catch(() => {});
};
$("update-notice").onclick = () => {
  showPage("ajustes", { push: true });
  $("update-section").scrollIntoView({ block: "start" });
  $("update-check").onclick();
};
$("set-update-notice").onchange = async () => {
  await saveSettings({ update_notice: $("set-update-notice").checked });
  refreshUpdateNotice();
};

$("set-deck").onchange = async () => {
  await api("/api/anki/deck", { method: "POST", body: JSON.stringify({ deck: $("set-deck").value }) });
  toast(t("ts.deck", $("set-deck").value), "ok");
};
$("set-port").onchange = async () => {
  const v = $("set-port").value.trim();
  const r = await api("/api/anki/port", { method: "POST", body: JSON.stringify({ port: v === "" ? null : parseInt(v, 10) }) });
  toast(r.port ? t("ts.anki_port", r.port) : t("ts.anki_none"), r.port ? "ok" : "err");
  refreshAnki(); refreshCardDesign(); refreshNoteTypes();
};
$("set-sub-scale").oninput = () => {
  const v = $("set-sub-scale").value;
  $("set-sub-val").textContent = v;
  document.documentElement.style.setProperty("--sub-scale", v / 100);
};
$("set-sub-scale").onchange = () => saveSettings({ sub_scale: $("set-sub-scale").value / 100 });
$("set-dual").onchange = () => saveSettings({ dual_default: $("set-dual").checked });
$("set-blur").onchange = () => setBlur($("set-blur").checked);
$("set-autopause").onchange = () => saveSettings({ autopause_default: $("set-autopause").checked });
$("set-speed").onchange = () => saveSettings({ speed_default: parseFloat($("set-speed").value) });
$("set-ipa").onchange = () => saveSettings({ ipa_enabled: $("set-ipa").checked });
$("set-online").onchange = () => saveSettings({ online_enabled: $("set-online").checked });
$("set-ui-lang").onchange = async () => {
  await saveSettings({ ui_lang: $("set-ui-lang").value });
  refreshAnki(); loadSessions(); refreshOnboarding(); refreshShare();     // what isn't painted on entering its page
};
$("set-card-layout").onchange = async () => {
  await saveSettings({ card_layout: $("set-card-layout").value });
  await refreshCardDesign();
};
// The person's own design of the cards stays: it is said under the setting that
// would have changed it, with a button for ours. Theirs is kept, and another
// button puts it back.
function renderCardDesign(d) {
  const theirs = d.cards || d.css, msg = $("set-design-msg");
  msg.dataset.i18n = d.cards ? "set.design_own" : d.css ? "set.design_own_css" : "set.design_kept";
  msg.textContent = t(msg.dataset.i18n);
  $("set-design-ours").hidden = !theirs;
  $("set-design-own").hidden = theirs;
  $("set-design").hidden = !(theirs || d.kept);
  $("set-layout-note").hidden = d.cards;        // "it also changes the cards already in Anki"
}
async function refreshCardDesign() {
  try { renderCardDesign(await api("/api/anki/design")); } catch { /* noop */ }
}
async function changeCardDesign(button, path) {
  button.disabled = true;
  const r = await api(path, { method: "POST" }).catch(() => null);
  button.disabled = false;
  if (!r || r.error) toast(errMsg(r, t("err.anki_design")), "err", null, 6000);
  else renderCardDesign(r);
  // it went with the button; the other one is there now
  [button, $("set-design-ours"), $("set-design-own")].find((b) => !b.hidden).focus();
  return r && !r.error ? r : null;
}
$("set-design-ours").onclick = async () => {
  const r = await changeCardDesign($("set-design-ours"), "/api/anki/design");
  if (!r) return;
  const undo = r.kept ? { label: t("rd.undo"), fn: $("set-design-own").onclick } : null;
  toast(t("ts.design_ours"), "ok", undo);
};
$("set-design-own").onclick = async () => {
  if (await changeCardDesign($("set-design-own"), "/api/anki/design/own")) toast(t("ts.design_own"), "ok");
};
$("set-card-sentences").onchange = () => saveSettings({ card_sentences: parseInt($("set-card-sentences").value, 10) });
$("set-card-examples").onchange = () => saveSettings({ card_examples: parseInt($("set-card-examples").value, 10) });
$("set-audio-trim").onchange = () => saveSettings({ audio_trim: $("set-audio-trim").checked });
$("set-language").onchange = () => pickLanguage($("set-language").value);          // lang-menu.js
$("set-base").onchange = async () => {
  await saveSettings({ base_language: $("set-base").value });
  oldRefresh();
  toast(t("set.base_changed"));
  // re-translate what's visible into the new base language
  if (SESSION) openSession(SESSION.id, { reload: true });
};
$("set-rec-level").onchange = async () => {
  await saveSettings({ rec_min_zipf: parseFloat($("set-rec-level").value) });
  // re-evaluate the recommendations live with the new threshold
  if (SEGS.length) { renderSegs(); renderOverlay(); updateComp(); }
};
$("set-import").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const data = JSON.parse(await f.text());
    // Only the export envelope has metadata. A bare legacy word map can
    // contain a word literally named "language".
    const wrapped = data.statuses && typeof data.statuses === "object" && !Array.isArray(data.statuses);
    const r = await api("/api/words/import", {
      method: "POST",
      body: JSON.stringify({ statuses: wrapped ? data.statuses : data, overwrite: false,
                             language: wrapped ? data.language : undefined }),
    });
    if (r.error) { toast(errMsg(r), "err"); return; }
    toast(t("ts.imported", r.imported, r.skipped), "ok");
    if (SESSION) openSession(SESSION.id, { reload: true });
  } catch { toast(t("ts.bad_json"), "err"); }
  finally { e.target.value = ""; }
};

// ---------- word panel (Language Reactor) ----------
let RANKS = null, RANKS_LANG = "", PANEL_TAB = "subs", PANEL_MODE = "subs", REDO = false;

async function loadRanks() {
  const lang = SETTINGS?.language || "";
  if (!RANKS || RANKS_LANG !== lang) {      // each language has its own
    RANKS = (await api("/api/vocab/ranks")).ranks || {};
    RANKS_LANG = lang;
  }
  return RANKS;
}

// the column shows a single thing: the lines, the words, the editor or the
// transcribe offer
function setPanelMode(mode) {
  // with the editor in the column only closeCard() closes it: a view change
  // (renderSegs: "empty" with no lines, PANEL_TAB on arrival) only fixes where it returns
  if (mode !== "card" && cardInColumn() && CARD_SAVE) {
    CARD_SAVE.mode = mode;
    if (["subs", "words", "best"].includes(mode)) PANEL_TAB = mode;
    return;
  }
  PANEL_MODE = mode;
  if (mode !== "empty") { REDO = false; osClose(); }      // the "Transcribe again" offer ends when you leave
  if (["subs", "words", "best"].includes(mode)) PANEL_TAB = mode;
  for (const tab of ["subs", "words", "best"]) $("tab-" + tab).classList.toggle("on", mode === tab);
  $("subs").hidden = mode !== "subs";
  $("words-view").hidden = mode !== "words";
  $("best-view").hidden = mode !== "best";
  if (cardHome()) $("card-panel").hidden = mode !== "card";   // floating, it isn't the column's
  $("panel-tabs").hidden = mode === "card";                      // the editor closes with Cancel, Esc or creating
  $("subs-empty").hidden = mode !== "empty";
  $("subs-input").tabIndex = mode === "empty" ? 0 : -1;          // without the offer, Tab skips a control that can't be seen
  if (mode === "words") renderWords();
  if (mode === "best") renderBest();       // best.js
}
function setPanelTab(t) {
  if (t === "subs" && !SEGS.length) {   // no lines, nothing to list: the offer (or the wait)
    setPanelMode("empty"); PANEL_TAB = "subs"; renderEmpty();
    return;
  }
  setPanelMode(t);
}
$("tab-subs").onclick = () => setPanelTab("subs");
$("tab-words").onclick = () => setPanelTab("words");

const BANDS = [[1, 100], [101, 300], [301, 1000], [1001, 5000], [5001, 15000]];

async function renderWords() {
  if (!RANKS) $("words-list").innerHTML = `<p class="dim">${esc(t("lvl.loading"))}</p>`;
  await loadRanks();
  // lemmas of the video: first appearance + maximum zipf
  const first = {}, zmax = {};
  SEGS.forEach((seg, i) => {
    for (const t of (seg.tokens || []))
      if (t.is_word && t.lemma) {
        if (!(t.lemma in first)) first[t.lemma] = i;
        zmax[t.lemma] = Math.max(zmax[t.lemma] || 0, t.zipf || 0);
      }
  });
  const lemmas = Object.keys(first);
  if (!lemmas.length) { $("words-list").innerHTML = `<p class="dim">${esc(t("words.empty"))}</p>`; return; }
  const bandOf = (l) => {
    const r = RANKS[l];
    if (!r) return BANDS.length;
    for (let b = 0; b < BANDS.length; b++) if (r <= BANDS[b][1]) return b;
    return BANDS.length;
  };
  const groups = Array.from({ length: BANDS.length + 1 }, () => []);
  for (const l of lemmas) groups[bandOf(l)].push(l);
  for (const g of groups)
    g.sort((a, b) => (RANKS[a] || 1e9) - (RANKS[b] || 1e9) || (zmax[b] - zmax[a]));
  const label = (b) => b < BANDS.length
    ? t("words.band", BANDS[b][0], BANDS[b][1]) : t("words.rest");
  $("words-list").innerHTML = groups.map((g, b) => g.length ? `
    <div class="wband"><div class="wband-h">${label(b)} · ${g.length}</div>
      <div class="wband-words">${g.map((l) =>
        `<span class="w st-${stOf(l)}" data-l="${esc(l)}">${esc(lemmaLabel(l))}</span>`).join("")}</div></div>` : "").join("");
  for (const w of $("words-list").querySelectorAll(".w")) {
    w.onclick = (ev) => {
      ev.stopPropagation();
      openPopup(first[w.dataset.l], w.dataset.l, w, true);
    };
    w.oncontextmenu = (ev) => {
      ev.preventDefault();
      const st = stOf(w.dataset.l);
      setStatus(w.dataset.l, st === "known" ? "unknown" : "known");
    };
  }
}

// ---------- your level, list by list ----------
// As in Language Reactor: the words are shown and you say how far you know them
// all. The lists are short at the start, where each one counts for more.
const LV_ENDS = [100, 200, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000,
  6000, 7000, 8000, 9000, 10000, 11000, 12000, 13000, 14000, 15000];
// Roughly how many words each level reaches. From A1 to B2, Milton and Alexiou
// (2009), with learners of English; C1 and C2, Milton (2022): "a bit over
// 5,000" and "8,000 or 9,000". In French the same levels ask for fewer.
const LV_CEFR = [["A1", 1500], ["A2", 2500], ["B1", 3500], ["B2", 5000], ["C1", 8000], ["C2", Infinity]];
const lvCefr = (n) => LV_CEFR.find((l) => n <= l[1])[0];
// words: [lemma, how it's shown, state]; at: the list on view (the earlier ones
// are those you know); skip: the ones you've said you don't know
let LV = { words: [], ends: [], at: 0, skip: new Set() };

const lvFrom = (i) => (i ? LV.ends[i - 1] : 0);
const lvBand = (i) => LV.words.slice(lvFrom(i), LV.ends[i]);
const lvFixed = (w) => w[2] && w[2] !== "known";       // learning, ignored…: leave untouched

async function openLevel() {
  LV = { words: [], ends: [], at: 0, skip: new Set() };
  $("lv-words").innerHTML = `<p class="dim">${esc(t("lvl.loading"))}</p>`;
  renderLevel();
  $("level-dlg").showModal();
  const r = await api("/api/vocab/words").catch(() => null);
  if (!r?.words?.length) {
    $("lv-words").innerHTML = `<p class="dim">${esc(t("lvl.fail"))}</p>`;
    return;
  }
  LV.words = r.words;
  LV.ends = LV_ENDS.filter((n, i) => (LV_ENDS[i - 1] || 0) < r.words.length).map((n) => Math.min(n, r.words.length));
  // lists you already passed another day aren't repeated; what's still unmarked
  // in them is what you said you didn't know
  while (LV.at < LV.ends.length && lvBand(LV.at).filter((w) => w[2]).length > lvBand(LV.at).length / 2) {
    for (const w of lvBand(LV.at)) if (!w[2]) LV.skip.add(w[0]);
    LV.at++;
  }
  renderLevel();
  $("lv-next").focus();
}

function renderLevel() {
  const n = LV.ends.length, end = LV.at >= n, seen = Math.min(LV.at, n - 1);
  const passed = LV.words.slice(0, lvFrom(LV.at));
  const known = passed.filter((w) => !LV.skip.has(w[0]) && !lvFixed(w));
  const fresh = known.filter((w) => !w[2]);
  const lost = passed.filter((w) => w[2] === "known" && LV.skip.has(w[0]));
  const num = (x) => x.toLocaleString(UILANG);
  const bar = (to, i) =>
    `<button type="button" class="${i < LV.at ? "done" : i === seen ? "on" : ""}" data-i="${i}"${i === seen ? ' aria-current="true"' : ""}` +
    ` title="${esc(t("lvl.band", num(lvFrom(i) + 1), num(to)))}" aria-label="${esc(t("lvl.band", num(lvFrom(i) + 1), num(to)))}"></button>`;
  $("lv-bands").innerHTML = LV_CEFR.map(([name]) => {
    const mine = LV.ends.map((to, i) => [to, i]).filter(([to]) => lvCefr(to) === name);
    if (!mine.length) return "";
    const now = mine.some(([, i]) => i === seen);
    return `<div class="lv-group${now ? " on" : ""}" style="flex:${mine.length}"><div class="lv-bars">${mine.map(([to, i]) => bar(to, i)).join("")}</div>` +
      `<button type="button" class="lv-name" data-i="${mine[0][1]}" title="${esc(t("lvl.jump", name))}">${name}</button></div>`;
  }).join("");
  for (const b of $("lv-bands").querySelectorAll("button")) b.onclick = () => levelGo(+b.dataset.i);
  $("lv-back").disabled = !LV.at;
  $("lv-next").disabled = !n;
  $("lv-next").hidden = n > 0 && end;
  $("lv-sum").textContent = LV.at ? t("lvl.sum", num(known.length), activeLangName(), lvCefr(known.length)) : "";
  $("lv-save").textContent = fresh.length || !lost.length ? t("lvl.mark", num(fresh.length)) : t("lvl.save");
  $("lv-save").disabled = !fresh.length && !lost.length;
  $("lv-range").textContent = n ? t("lvl.band", num(lvFrom(seen) + 1), num(LV.ends[seen])) : "";
  $("lv-next").textContent = t("lvl.all");
  if (!n) return;
  const band = lvBand(seen);
  if (band.some((w) => LV.skip.has(w[0]))) $("lv-next").textContent = t("lvl.rest");
  $("lv-words").innerHTML = band.map((w) => {
    const no = LV.skip.has(w[0]);
    return `<button type="button" class="w st-${w[2] || "new"}${no ? " no" : ""}"${lvFixed(w) ? " disabled" : ""}` +
      ` aria-pressed="${no}" data-l="${esc(w[0])}">${esc(w[1])}</button>`;
  }).join("");
  for (const b of $("lv-words").querySelectorAll("button")) b.onclick = () => levelTap(b.dataset.l, b);
}

function levelTap(lemma, el) {
  if (!LV.skip.delete(lemma)) LV.skip.add(lemma);
  const top = $("lv-words").scrollTop;
  renderLevel();
  $("lv-words").scrollTop = top;                       // the long list doesn't jump on tap
  if (el) [...$("lv-words").querySelectorAll("button")].find((b) => b.dataset.l === lemma)?.focus({ preventScroll: true });
}

function levelGo(i) {
  LV.at = Math.max(0, Math.min(i, LV.ends.length));
  renderLevel();
  $("lv-words").scrollTop = 0;
}

async function levelSave() {
  const top = lvFrom(LV.at), skip = LV.words.slice(0, top).map((w) => w[0]).filter((l) => LV.skip.has(l));
  $("level-dlg").close();
  toast(t("ts.marking"));
  const r = await api("/api/words/bulk-known", { method: "POST", body: JSON.stringify({ top_n: top, skip }) })
    .catch(() => null);
  if (!r || r.error) { toast(errMsg(r), "err"); return; }
  toast(t("ts.marked", r.marked), "ok",
        { label: t("rd.undo"), fn: () => undoLevel(r) });
  $("set-level-status").textContent = t("ts.marked", r.marked);
  await refreshStatuses();
  refreshLevel();
}

async function undoLevel(r) {
  const send = (lemmas, undo) => lemmas.length && api("/api/words/page-known",
    { method: "POST", body: JSON.stringify({ lemmas, undo }) }).catch(() => null);
  await send(r.lemmas || [], true);
  await send(r.forgotten || [], false);
  toast(t("rd.undone", r.marked), "ok");
  $("set-level-status").textContent = "";
  await refreshStatuses();
  refreshLevel();
}

// the same window from the Words panel and from Your level
$("vocab-level-btn").onclick = openLevel;
$("set-level-btn").onclick = openLevel;
$("lv-back").onclick = () => levelGo(Math.min(LV.at, LV.ends.length) - 1);
$("lv-next").onclick = () => { levelGo(LV.at + 1); };
$("lv-cancel").onclick = () => $("level-dlg").close();
$("lv-save").onclick = levelSave;

// ---------- reader (text sessions) ----------
// Reuses the player's tokenHtml() and bindTokenEvents(): same colours, same
// popup, same i+1 recommendation. The only thing of its own is paging.
const READ_PER_PAGE = 12;         // sentences per page, ~a comfortable screen
let READ_PAGE = 0;
let READ_ONE = -1;                // >= 0 = sentence mode, on that sentence
let RD_AUDIO = null;
const readerOne = () => READ_ONE >= 0;

function readerPages() {
  return Math.max(1, Math.ceil(SEGS.length / READ_PER_PAGE));
}

function renderReader() {
  if (readerOne()) { renderSentence(); return; }
  $("reader-page").classList.remove("one");
  const total = readerPages();
  READ_PAGE = Math.min(Math.max(0, READ_PAGE), total - 1);
  const desde = READ_PAGE * READ_PER_PAGE;
  const frases = SEGS.slice(desde, desde + READ_PER_PAGE);
  // Sentences of the same paragraph run together inside a <p>: if each takes its
  // own line, this reads like a list of subtitles and not like a book. Each
  // sentence keeps its own <span> so it can be mined.
  let html = "", parAbierto = null;
  frases.forEach((seg, k) => {
    const np = isNF() ? desde + k : (seg.para ?? (desde + k));
    if (np !== parAbierto) {
      if (parAbierto !== null) html += "</p>";
      html += isNF() ? '<p class="rd-p nf">' : '<p class="rd-p">';
      parAbierto = np;
    }
    html += (isNF() ? nfStamp(seg, desde + k) : "")
      + `<span class="rd-s" data-i="${desde + k}">${tokenHtml(seg)}</span> `;
  });
  if (parAbierto !== null) html += "</p>";
  $("reader-page").innerHTML = html;
  for (const fr of $("reader-page").querySelectorAll(".rd-s")) {
    bindTokenEvents(fr, Number(fr.dataset.i));
  }
  bindNfStamps();
  $("reader-pos").textContent = `${READ_PAGE + 1} / ${total}`;
  $("reader-fill").style.width = ((READ_PAGE + 1) / total * 100) + "%";
  $("reader-prev").disabled = READ_PAGE === 0;
  $("reader-next").disabled = READ_PAGE >= total - 1;
  $("reader-page").scrollTop = 0;
  updateComp();
  saveReadPos(desde);
}

// saveResume() depends on the <video> element, which doesn't exist here. The
// reader's position is the index of the page's first sentence: it fits
// resume_pos because text segments carry the index as their "time". Those of a film
// don't, and the place in the film goes apart (film_pos).
function saveReadPos(idx) {
  if (!SESSION) return;
  const end = SESSION.source_type === "text"
    && (readerOne() ? READ_ONE >= SEGS.length - 1 : READ_PAGE >= readerPages() - 1);
  if (end && SESSION.resume_pos >= SEGS.length) idx = SEGS.length;      // already read: it stays read
  SESSION.resume_pos = idx;
  watchEnd(end && idx < SEGS.length ? idx : null);
  api("/api/sessions/" + SESSION.id + "/position",
      { method: "POST", body: JSON.stringify({ pos: idx }) }).catch(() => {});
}

// A text is read when its last page has been in view for as long as it takes to read it,
// not when it is only opened: its position is then the end, 100 %. With the first sentence
// of the page, a text of a single page was at 0 % for ever.
const WORD_MS = 150;              // 400 words a minute: nobody goes faster in a language they learn
let READ_END = null;              // {at, timer}
function watchEnd(idx) {          // null: the last page isn't in view
  const at = idx === null ? undefined : `${SESSION.id} ${idx}`;
  if (at === READ_END?.at) return;                 // painted again, because of a word
  clearTimeout(READ_END?.timer);
  READ_END = null;
  if (idx === null) return;
  const words = SEGS.slice(idx, idx + (readerOne() ? 1 : READ_PER_PAGE))
    .reduce((n, seg) => n + (seg.tokens || []).filter((tk) => tk.is_word).length, 0);
  READ_END = { at, timer: setTimeout(() => {
    READ_END = null;
    if (PAGE !== "lector" || document.hidden) { watchEnd(idx); return; }   // nobody is looking
    saveReadPos(SEGS.length);
  }, Math.max(5000, words * WORD_MS)) };
}

// Sentence mode: one sentence up front, large, with its audio. The same
// tokenHtml() paints the text, so colours, popup and recommendation are as usual.
function renderSentence() {
  READ_ONE = Math.min(Math.max(0, READ_ONE), Math.max(0, SEGS.length - 1));
  const seg = SEGS[READ_ONE];
  const caja = $("reader-page");
  caja.classList.add("one");
  if (!seg) { caja.innerHTML = ""; return; }
  caja.innerHTML = `<p class="rd-p rd-one">${isNF() ? nfStamp(seg, READ_ONE) : ""}`
    + `<span class="rd-s" data-i="${READ_ONE}">` + tokenHtml(seg) + "</span></p>";
  bindNfStamps();
  bindTokenEvents(caja.querySelector(".rd-s"), READ_ONE);
  const total = SEGS.length || 1;
  $("reader-pos").textContent = `${READ_ONE + 1} / ${total}`;
  $("reader-fill").style.width = ((READ_ONE + 1) / total * 100) + "%";
  $("reader-prev").disabled = READ_ONE === 0;
  $("reader-next").disabled = READ_ONE >= SEGS.length - 1;
  caja.scrollTop = 0;
  updateComp();
  saveReadPos(READ_ONE);
}

function setReaderMode(frase) {
  if (frase && !readerOne()) READ_ONE = READ_PAGE * READ_PER_PAGE;
  else if (!frase && readerOne()) {
    READ_PAGE = Math.floor(READ_ONE / READ_PER_PAGE);
    READ_ONE = -1;
  }
  $("reader-mode").classList.toggle("on", frase);
  $("reader-say").hidden = !frase;
  // in sentence mode there is no "rest of the page", so the toggle would have
  // nothing to refer to
  $("reader-auto").hidden = frase;
  $("word-pop").hidden = true;
  renderReader();
}

async function saySentence() {
  const i = readerOne() ? READ_ONE : -1;
  if (i < 0 || !SEGS[i]) return;
  if (isNF() && !byExt()) { nfSeek(i); return; }   // the voice is the show's, on Netflix
  const btn = $("reader-say"), own = byExt() && SEGS[i].audio_file;     // recorded for a card
  btn.disabled = true;
  try {
    const r = own ? { file: own } : await api("/api/tts?text=" + encodeURIComponent(SEGS[i].text));
    if (!r.file) { toast(t("rd.novoice"), "err"); return; }
    if (RD_AUDIO) RD_AUDIO.pause();
    RD_AUDIO = new Audio("/media/" + r.file);
    RD_AUDIO.play().catch(() => {});
  } catch { toast(t("rd.novoice"), "err"); }
  finally { btn.disabled = false; }
}

// The words on the page still with no state: exactly what LingQ would mark
// silently on turning the page.
function pageUnknownLemmas() {
  const desde = READ_PAGE * READ_PER_PAGE;
  const s = new Set();
  for (const seg of SEGS.slice(desde, desde + READ_PER_PAGE))
    for (const tk of (seg.tokens || []))
      if (tk.is_word && tk.lemma && stOf(tk.lemma) === "unknown") s.add(tk.lemma);
  return [...s];
}

async function markPageKnown(lemas) {
  const r = await api("/api/words/page-known",
      { method: "POST", body: JSON.stringify({ lemmas: lemas }) }).catch(() => null);
  if (!r?.marked) return;
  for (const lm of r.lemmas) STATUS[lm] = "known";
  renderReader();
  toast(t("rd.marked", r.marked), "ok",
        { label: t("rd.undo"), fn: () => undoPageKnown(r.lemmas) });
}

async function undoPageKnown(lemas) {
  const r = await api("/api/words/page-known",
      { method: "POST", body: JSON.stringify({ lemmas: lemas, undo: true }) })
      .catch(() => null);
  if (!r) return;
  for (const lm of (r.lemmas || [])) delete STATUS[lm];
  renderReader();
  toast(t("rd.undone", r.marked || 0), "ok");
}

// The reader was born without a keyboard, and its buttons already promised A/←
// and D/→. It uses the same remappable map as the player; keys that mean nothing
// here (pause, subtitles, full screen) simply do nothing.
function readerKey(e) {
  const estados = { "1": "unknown", "2": "learning", "3": "known",
                    "4": "ignored", "5": "tracking" };
  if (estados[e.key]) {
    const lemma = (POP && !$("word-pop").hidden) ? POP.lemma : HOVER?.lemma;
    if (lemma) setStatus(lemma, estados[e.key]);
    else lineToast(t("ts.hover", e.key), "err");
    return;
  }
  const k = e.key.toLowerCase();
  const act = KEY2ACTION[k] ||
    ({ ArrowLeft: "prev", ArrowRight: "next", ArrowDown: "replay" })[e.key];
  if (act === "prev") { e.preventDefault(); readerGo(-1); }
  else if (act === "next") { e.preventDefault(); readerGo(1); }
  else if (act === "replay") { e.preventDefault(); saySentence(); }
  else if (act === "copy") {
    const txt = readerOne() ? (SEGS[READ_ONE]?.text || "")
                            : $("reader-page").textContent.trim();
    if (txt) navigator.clipboard.writeText(txt)
        .then(() => lineToast(t("ts.copied"), "ok"));
  }
  else if (act === "mine") {
    const inPop = POP && !$("word-pop").hidden;
    const seg = inPop ? POP.segIndex : HOVER?.segIndex;
    const [sel, chosen] = inPop ? popCard() : [HOVER?.text, ""];
    if (sel === undefined) {
      lineToast(t("ts.hover", (SETTINGS?.keymap?.mine || "Q").toUpperCase()), "err");
      return;
    }
    if (inPop) closePopup();
    if (e.shiftKey) mine(seg, sel);
    else mineQuick(seg, sel, chosen);
  }
}

function readerGo(delta) {
  if (readerOne()) {
    const antes = READ_ONE;
    READ_ONE += delta;
    renderReader();
    if (READ_ONE !== antes) $("word-pop").hidden = true;
    return;
  }
  const antes = READ_PAGE;
  // computed BEFORE moving: these are the words of the page you leave behind
  const lemas = (delta > 0 && READ_PAGE < readerPages() - 1
                 && $("reader-auto-cb").checked) ? pageUnknownLemmas() : [];
  READ_PAGE += delta;
  renderReader();
  if (READ_PAGE !== antes) $("word-pop").hidden = true;
  if (READ_PAGE !== antes && lemas.length) markPageKnown(lemas);
}

$("text-input").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  const r = await uploadWithProgress("/api/sessions/text", fd).catch(() => null);
  e.target.value = "";
  if (!r?.job_id) return;
  openRead(r.job_id, t("hero.text"));
};

$("reader-prev").onclick = () => readerGo(-1);
$("reader-next").onclick = () => readerGo(1);
$("reader-mode").onclick = () => setReaderMode(!readerOne());
$("reader-say").onclick = saySentence;
$("reader-auto-cb").onchange = (e) =>
  saveSettings({ reader_mark_known: e.target.checked });

// ---------- i+1 recommended ----------
// ideal sentence to mine = exactly 1 unknown lemma (Migaku style)
function segNewLemmas(seg) {
  const s = new Set();
  for (const t of (seg.tokens || []))
    if (t.is_word && t.lemma && stOf(t.lemma) === "unknown") s.add(t.lemma);
  return s.size;
}

// Migaku doesn't recommend just any unknown word: it favours USEFUL vocabulary.
// A word is worth recommending if it is unknown, FREQUENT (by the chosen level)
// and NOT a proper noun (names/places aren't vocabulary).
function recFloor() { return SETTINGS?.rec_min_zipf ?? 3.5; }
function isRecWord(t) {
  return !!(t.is_word && t.lemma) && stOf(t.lemma) === "unknown"
      && t.pos !== "PROPN" && (t.zipf || 0) >= recFloor();
}

// sentence recommendation level: 1 (green) = i+1 with the new word worth
// recommending · 2 (blue) = i+2 with at least one worth recommending · 0 = no
function segRecTier(seg) {
  const unk = new Set();
  let anyRec = false;
  for (const t of (seg.tokens || []))
    if (t.is_word && t.lemma && stOf(t.lemma) === "unknown") {
      unk.add(t.lemma);
      if (isRecWord(t)) anyRec = true;
    }
  if (!anyRec) return 0;
  return unk.size === 1 ? 1 : unk.size === 2 ? 2 : 0;
}

function updateRecs() {
  RECS = [];
  SEGS.forEach((seg, i) => { if (segRecTier(seg) === 1) RECS.push(i); });
  const chip = $("rec-chip");
  if (!SEGS.length || !RECS.length) chip.hidden = true;
  else {
    // the number is apart from the words: with a very narrow bar only the number stays
    const [pre, post] = t("chip.recs", "\u0001").split("\u0001");
    chip.innerHTML = `<svg class="ic ic-xs"><use href="#i-star"/></svg>`
      + `<span class="rec-words">${esc(pre)}</span><span class="rec-num">${RECS.length}</span><span class="rec-words">${esc(post)}</span>`;
    chip.setAttribute("aria-label", t("chip.recs", RECS.length));
    chip.hidden = false;
  }
  // subtitle browser rows: green (i+1) / blue (i+2)
  document.querySelectorAll(".seg.rec-1, .seg.rec-2")
    .forEach((d) => d.classList.remove("rec-1", "rec-2"));
  SEGS.forEach((seg, i) => {
    const tier = segRecTier(seg);
    if (tier) $("seg-" + i)?.classList.add("rec-" + tier);
  });
}

function nextRec() {
  if (!RECS.length) { lineToast(t("ts.no_recs"), "err"); return; }
  const now = lineAt(V.currentTime);
  const nxt = RECS.find((i) => SEGS[i].start > now + 0.05) ?? RECS[0];
  gotoSeg(nxt);
}
$("rec-chip").onclick = openBest;

// ---------- navigation: pages, history and sidebar ----------
// The rules are in nav.js (LMNav, no DOM); here they are applied. Embedded over
// Netflix none of this touches the history: initNav() doesn't run, and
// pushEntry() and replaceEntry() don't write. Otherwise, every line opened would
// leave entries in the Netflix tab and its Back would never leave the episode.
const PAGE_TITLE = { biblioteca: "nav.library", netflix: "nav.netflix",
  lector: "nav.reader", palabras: "nav.words",
  estadisticas: "nav.stats", nivel: "nav.level", tutoriales: "nav.tutorials",
  ajustes: "nav.settings" };
// what each page loads on entry and what it stops on leaving
// the search waits until typing stops
let WL_TIMER = 0;
$("wl-search").oninput = (e) => {
  WL.q = e.target.value.trim();
  clearTimeout(WL_TIMER);
  WL_TIMER = setTimeout(loadWords, 180);
};
$("wl-sort").onchange = (e) => { WL.sort = e.target.value; loadWords(); };
$("wl-more").onclick = () => loadWords({ more: true });
new ResizeObserver(redrawCharts).observe($("stats-body"));

const PAGE_LOADERS = { netflix: openNfGuide, palabras: openWords, estadisticas: openStats, nivel: loadLevel, tutoriales: loadTutorials, ajustes: openSettings };
const PAGE_LEAVERS = { netflix: closeNfGuide };

// The title bar: with a video or book open, the arrow to the page it was opened
// from and its title; otherwise, the page name.
const inSession = () => VIEW !== "list" && PAGE === LMNav.homeOf(VIEW);
function renderTitlebar() {
  $("crumb").hidden = !inSession();
  $("crumb-label").textContent = t(PAGE_TITLE[ORIGIN]);
  $("page-title").textContent = inSession() ? (SESSION?.title || "") : t(PAGE_TITLE[PAGE]);
}

// What gets hidden doesn't keep focus: Space would hit the video behind and a
// letter would do typeahead in a dropdown. It's only released; focus isn't sent
// elsewhere (a ring would appear on every page change).
function releaseFocus(hiding) {
  if (EMBED) return;
  const el = document.activeElement;
  if (el && el !== document.body && (el.id === "crumb" || hiding.some((n) => n?.contains(el)))) el.blur();
}

function showPage(page, { push = false, section = null } = {}) {
  if (!LMNav.PAGES.includes(page)) page = "biblioteca";
  const old = PAGE;
  // Changing page doesn't close the session: the video and the reader's sentence
  // wait, paused. Without RESUME, closing the word window (the click on the
  // sidebar closes it) doesn't press play again on the sly.
  if (old !== page && old === LMNav.homeOf(VIEW)) {
    try { V.pause(); } catch (e) {}
    if (RD_AUDIO) RD_AUDIO.pause();
    RESUME = false;
  }
  if (old !== page) { PAGE_LEAVERS[old]?.(); releaseFocus([$("page-" + old)]); }
  PAGE = page;
  $("app").dataset.page = page;
  for (const p of LMNav.PAGES) $("page-" + p).hidden = p !== page;
  for (const a of document.querySelectorAll("#sidebar a[data-page]")) {
    if (a.dataset.page === page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  renderTitlebar();
  // after showing it: refreshNfGuide() doesn't paint the hidden page
  if (old !== page) PAGE_LOADERS[page]?.();
  // the window is what scrolls: a new page starts at the top, or at its section.
  // Back and Forward (no push) let the browser restore the position.
  const target = section && document.getElementById(`sec-${page}-${section}`);
  if (target) target.scrollIntoView({ block: "start" });
  else if (push && old !== page) window.scrollTo(0, 0);
  // the same address isn't stacked twice (the green Anki status, again)
  if (push && LMNav.hashFor(page, section) !== location.hash) pushEntry(page, section);
}

function setView(view) {
  VIEW = view;
  $("app").dataset.view = view;
  renderTitlebar();
}

// Each history entry stores the page and the open session (with its view and
// where it came from); Back and Forward compare them with now (LMNav.reconcile).
const entryState = (page) =>
  ({ page, session: SESSION?.id ?? null, view: VIEW, from: ORIGIN, lang: SETTINGS?.language });

function pushEntry(page, section = null) {
  if (EMBED) return;
  history.pushState(entryState(page), "", LMNav.hashFor(page, section));
}

function replaceEntry(page, section = null) {
  if (EMBED) return;
  history.replaceState(entryState(page), "", LMNav.hashFor(page, section));
}

// The session is on screen already: its view and, unless repainting it, its
// page, the sidebar (folds itself in narrow windows) and its entry.
function enterSession(view, opts) {
  const home = LMNav.homeOf(view), from = PAGE;
  // from one video to another, you return to the same list as before
  if (!opts.reload && !inSession())
    ORIGIN = opts.from || (["biblioteca", "netflix", "lector"].includes(from) ? from : home);
  setView(view);
  if (opts.reload) return;
  showPage(home);
  if (from !== home) window.scrollTo(0, 0);           // like a navigation with push
  sbStep("openSession");
  if (!opts.fromHistory) pushEntry(home);
}

function sbStep(type) {
  if (EMBED) return;                    // the Netflix overlay has no sidebar
  SB = LMNav.sidebarStep(SB, { type }, LMNav.layoutFor(innerWidth));
  applySidebar();
}

function applySidebar() {
  const layout = LMNav.layoutFor(innerWidth);
  const shown = LMNav.sidebarShown(SB, layout);
  const over = layout === "narrow" && shown;     // on top, with the background dimmed
  $("app").classList.toggle("sb-hidden", !shown);
  $("app").classList.toggle("sb-open", over);
  $("sb-scrim").hidden = !over;
  $("sb-toggle").setAttribute("aria-expanded", String(shown));
  try { localStorage.setItem("lm.sidebar", SB.pref); } catch (e) {}
}

$("crumb").onclick = () => closeSession();
$("sb-toggle").onclick = () => sbStep("toggle");
$("sb-scrim").onclick = () => sbStep("escape");

// Only once, outside the Netflix overlay (at the end of the file: the pages use
// things defined further down, such as NFG_TIMER).
function initNav() {
  try { if (localStorage.getItem("lm.sidebar") === "hidden") SB.pref = "hidden"; } catch (e) {}
  applySidebar();
  const { page, section } = LMNav.parseHash(location.hash);
  showPage(page, { section });
  // reloading with a video open brings up the list: history.state must not keep
  // pointing at that session
  replaceEntry(page, section);
  addEventListener("popstate", (e) => {
    const here = LMNav.parseHash(location.hash);
    // a video of the language studied before doesn't come back with the one of now
    const gone = e.state?.session && e.state.lang !== SETTINGS?.language;
    const r = LMNav.reconcile(gone ? { ...e.state, session: null } : e.state ?? { page: here.page, session: null },
      { page: PAGE, session: SESSION?.id ?? null });
    showPage(r.page, { section: here.section });
    if (r.open) openSession(r.open, { fromHistory: true, from: e.state?.from });
    else if (r.close) closeSession({ fromHistory: true });
  });
  // The address edited by hand. Back and Forward also change the hash, but their
  // entries already have state and popstate handles them: rewriting them here,
  // with openSession() still loading, would give them the previous session.
  addEventListener("hashchange", () => {
    if (history.state) return;
    const { page, section } = LMNav.parseHash(location.hash);
    showPage(page, { section });
    replaceEntry(page, section);
  });
  addEventListener("resize", applySidebar);
  $("sidebar").addEventListener("click", (e) => {
    const a = e.target.closest("a[data-page]");
    if (!a) return;
    e.preventDefault();
    if (a.dataset.page !== PAGE) showPage(a.dataset.page, { push: true });
    sbStep("choose");
  });
}

// ---------- init ----------
// Settings first: they bring the interface language. What was painted before
// they arrived came out in Spanish, with the app in English.
loadSettings().catch(() => {}).then(() => {
  if (!EMBED) loadSessions();           // embedded, there's no library to paint
  if (!EMBED) refreshUpdateNotice({ opening: true });
  refreshAnki();
});

// ---------- Netflix (asbplayer) ----------
// asbplayer, connected by WebSocket, is the recorder: the video stays in Chrome
// and the episode's subtitles are here. Its API doesn't say which second the
// video is at, so the line you've just heard arrives with Ctrl+Shift+Z on
// Netflix: the server captures it (audio and image) and here we jump to it to
// pick the word.
const isNF = () => SESSION?.source_type === "asbplayer";
// Read by the extension, and then its page is known. Of those of asbplayer, only the name
// of the file: it is asbplayer that has to be asked.
const byExt = () => isNF() && /^(netflix|disney|web):/.test(SESSION.media_path || "");
let NF_AFTER = -1, NF_CONNECTED = false;

function nfStamp(seg, i) {
  const cap = seg.audio_file ? " cap" : "";
  const at = `${seg.audio_file ? `<svg class="ic ic-xs"><use href="#i-wave"/></svg> ` : ""}${fmtTime(seg.start)}`;
  // only Netflix has an address for a second of the film
  if (byExt() && !SESSION.media_path.startsWith("netflix:")) return `<span class="rd-ts${cap}">${at}</span>`;
  return `<button class="rd-ts${cap}" data-i="${i}" title="${esc(t("rd.nf_seek"))}">${at}</button>`;
}

function bindNfStamps() {
  for (const b of $("reader-page").querySelectorAll("button.rd-ts"))
    b.onclick = (ev) => { ev.stopPropagation(); nfSeek(Number(b.dataset.i)); };
}

// The film of a session, in its page, in Chrome. line: at that one, where it can be.
const openFilm = (session, line) =>
  api("/api/netflix/open", { method: "POST", body: JSON.stringify({ session, line }) }).catch(() => null);

async function nfSeek(i) {
  const r = await (byExt() ? openFilm(SESSION.id, i) : api("/api/asbplayer/seek", { method: "POST",
    body: JSON.stringify({ session_id: SESSION.id, segment_index: i }) }).catch(() => null));
  if (r?.error) toast(errMsg(r), "err");
}

// r: what the server answered, with the card's session (sid) and line (start)
function nfCardToast(r) {
  if (r.duplicate) return;                // that card isn't anywhere
  if (EMBED && ["offline", "pending"].includes(r.netflix)) {
    setTimeout(() => nfNoVoice(r), 1400);
    return;
  }
  const k = { requested: "ts.nf_recording", offline: "ts.nf_offline",
              pending: "ts.nf_pending", gone: "ts.nf_gone" }[r.netflix];
  if (k) setTimeout(() => toast(t(k), k === "ts.nf_recording" ? "ok" : "err"), 1400);
}

async function openNetflix(name = null) {
  if (!NF_CONNECTED) { toast(t("ts.nf_connect"), "err"); return; }
  toast(t("ts.nf_loading"));
  const r = await api("/api/asbplayer/open", { method: "POST",
    body: JSON.stringify({ name }) }).catch(() => null);
  if (!r || r.error) { toast(errMsg(r, t("err.asb_offline")), "err"); return; }
  openSession(r.session_id);
}
// ---------- the Netflix guide ----------
// So that someone who isn't the user reaches their first card on their own: the
// steps tick themselves with what the server sees (/api/netflix/guide).
// asbplayer's track selector is MacCtrl+Shift+F: on Mac, Control, not Cmd.
const ASB_PICK = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "")
  ? "⌃ Control+Shift+F" : "Ctrl+Shift+F";
let NFG_TIMER = null;
let NFG_SEEN = false;       // the guide already auto-opened/closed once

function downloadAsbSettings() {
  const a = document.createElement("a");
  a.href = "/api/asbplayer/settings-file";
  a.download = "linguaminer-asbplayer.json";
  document.body.appendChild(a); a.click(); a.remove();
}

function copyText(text) {
  navigator.clipboard?.writeText(text).then(() => lineToast(t("ts.copied"), "ok")).catch(() => {});
}

function nfMark(li, state) {      // "done" tick · "warn" warning · "" pending · null no mark
  li.classList.toggle("done", state === "done");
  li.classList.toggle("warn", state === "warn");
  li.querySelector(".nfg-mark").innerHTML =
    state === "done" ? `<svg class="ic ic-xs"><use href="#i-check"/></svg>`
      : state === "warn" ? `<svg class="ic ic-xs"><use href="#i-alert"/></svg>`
      : state === null ? "·" : "";
}

// where LinguaMiner's line has come out
const nfWorks = (st, site) => !!st.sites?.includes(site);
const nfAny = (st) => ["web", "netflix", "disney"].some((s) => nfWorks(st, s));

// The top of the page. The extension is only seen when it opens a video, and the app
// remembers it. The sites have no tick: there is nothing to do on them beforehand.
function renderNfReady(st) {
  // the store's asks for Netflix only (STORE_SITES); where the folder's has worked, it is that one
  const folder = !!st.ext_store_url && !nfWorks(st, "disney") && !nfWorks(st, "web");
  $("nfp-title").textContent = t(!st.ext ? "nfp.h" : folder ? "nfp.ready_h" : "nfp.ready_both");
  $("nfp-lead").textContent = t(st.ext ? "nfp.ready_p" : "nfp.p");
  $("nfp-any").textContent = t(folder ? "nfp.disney_folder" : "nfp.any_wait");
  $("nfp-any-how").hidden = !folder;
  $("nfp-netflix").textContent = t("nfp.site_auto");
  $("nfp-disney").textContent = t(folder ? "nfp.disney_folder" : "nfp.site_auto");
  $("nfp-disney-how").hidden = !folder;
  nfMark($("nfp-row-ext"), st.ext ? "done" : "");
  nfMark($("nfp-row-lang"), "done");
  $("nfp-ext").textContent = t(st.ext ? "nfp.ext_on" : st.episodes ? "nfp.ext_wait" : "nfp.ext_off");
  $("nfp-lang").textContent = st.language.name;
  if (!NFG_SEEN) $("nf-guide").open = !st.episodes && !st.ext;    // later, as you leave it
  NFG_SEEN = true;
}

// What asbplayer has ready and nobody is showing: a site the extension doesn't
// cover, or Netflix without it. Only written when it changes: it is an announced
// region, and rewriting the same every 2 s would make it repeat.
let NF_OFFER = null, NF_OFFER_KEY = "", NF_OPENING = false;

function renderNfOffer(offer) {
  const key = offer ? [UILANG, offer.name, offer.title].join("\n") : "";
  if (key === NF_OFFER_KEY) return;
  NF_OFFER_KEY = key;
  NF_OFFER = offer;
  $("nf-offer").classList.toggle("on", !!offer);
  $("nf-offer-title").textContent = $("nf-offer-title").title = offer ? offer.title : "";
  $("nf-offer-sub").textContent = offer ? t("nfp.offer") : "";
  $("nf-offer-open").hidden = !offer;
}

$("nf-offer-open").onclick = async () => {
  if (!NF_OFFER || NF_OPENING) return;
  NF_OPENING = true;
  await openNetflix(NF_OFFER.name).finally(() => { NF_OPENING = false; });
  await refreshNfGuide();                // if that tab is gone, the notice goes now
};

async function openStreaming(site) {
  const r = await api("/api/netflix/open", { method: "POST", body: JSON.stringify({ site }) }).catch(() => null);
  $("nfp-nochrome").hidden = r?.error_key !== "err.no_chrome";
  if (r?.error_key === "err.no_chrome") $("nfp-url").textContent = r.error_args[0];
  else if (!r || r.error) toast(errMsg(r), "err");
}
$("nfp-open").onclick = () => openStreaming("netflix");
$("nfp-open-disney").onclick = () => openStreaming("disney");
$("nfp-url-copy").onclick = () => copyText($("nfp-url").textContent);
$("nfp-guide").onclick = () => {
  $("nf-guide").open = true;
  $("nf-guide").scrollIntoView({ block: "start" });
};
$("nfp-find").onclick = () => {
  showPage("biblioteca", { push: true });
  $("sources-sec").scrollIntoView({ block: "start" });
};
$("nfp-any-how").onclick = $("nfp-disney-how").onclick = (e) => {
  e.preventDefault();
  $("nf-guide").open = true;
  $("nfg-ext-disney").scrollIntoView({ block: "center" });
};

// The structure is in index.html (data-i18n); every 2 s only the ticks and data
// change, so "Set it up by hand" doesn't close while you're reading.
function renderNfGuide(st) {
  renderNfReady(st);
  NF_CONNECTED = !!st.asb;                             // the button doesn't wait for the other poll
  renderNfOffer(st.offer || null);
  nfMark($("nfg-st-ext"), st.ext ? "done" : "");
  nfMark($("nfg-st-subs"), nfAny(st) ? "done" : "");
  nfMark($("nfg-st-mine"), null);
  nfMark($("nfg-st-asb"), st.asb ? "done" : "");
  nfMark($("nfg-st-settings"), st.big_image ? "warn" : st.asb && st.notes ? "done" : "");
  nfMark($("nfg-st-track"), st.asb && st.subs ? "done" : "");
  $("nfg-ext-store").hidden = !st.ext_store_url;       // from the store, without developer mode
  $("nfg-ext-folder").hidden = $("nfg-ext-update").hidden = !!st.ext_store_url;
  $("nfg-ext-link").href = st.ext_store_url || "";
  $("nfg-ext-where").hidden = !st.ext_dir;              // from the phone there is nothing to choose
  $("nfg-ext-path").textContent = st.ext_dir || "";
  if (st.ext_dir) $("nfg-ext-how").textContent = pathHow(st.ext_dir);
  $("nfg-ext-disney").hidden = !st.ext_store_url;
  $("nfg-big").hidden = !st.big_image;
  if (st.big_image) $("nfg-big").textContent = t("nfg.big_image", st.image.width);
  $("nfg-ws").textContent = st.ws_url;
  $("nfg-anki").textContent = st.anki_url;
  $("nfg-model").textContent = st.note_type;
  $("nfg-subs").textContent = t("nfg.s5", st.language.name);
  $("nfg-track").textContent = t("nfg.track", st.language.name, ASB_PICK);
  const lines = t("nfg.manual_list").split("\n");
  if ($("nfg-manual-list").dataset.lang !== UILANG) {
    $("nfg-manual-list").innerHTML = lines.map((l) => `<li>${esc(l)}</li>`).join("");
    $("nfg-manual-list").dataset.lang = UILANG;
  }
}

// The store listings and the sites to watch, in Chrome: a normal link opens the default
// browser, and the extension isn't in Safari. If that isn't possible (no Chrome, or from
// another machine), the usual link.
async function openInChrome(what, url, name) {
  const r = await api("/api/chrome/open", { method: "POST", body: JSON.stringify({ what, name }) }).catch(() => null);
  if (!r?.ok) window.open(url, "_blank", "noopener");
}
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a[data-chrome]");
  if (!a) return;
  e.preventDefault();
  openInChrome(a.dataset.chrome, a.href, a.dataset.name);
});

$("nfg-settings").onclick = downloadAsbSettings;
$("nfg-copy-ext").onclick = () => copyText("chrome://extensions");
$("nfg-ws-copy").onclick = () => copyText($("nfg-ws").textContent);
$("nfg-anki-copy").onclick = () => copyText($("nfg-anki").textContent);
$("nfg-model-copy").onclick = () => copyText($("nfg-model").textContent);
$("nfg-reveal").onclick = $("nfg-reveal-disney").onclick = async () => {
  const r = await api("/api/netflix/reveal-extension", { method: "POST" }).catch(() => null);
  if (!r || r.error) toast(errMsg(r, t("err.net")), "err");
};
$("nfg-path-copy").onclick = () => copyText($("nfg-ext-path").textContent);

// How to choose the folder by its path: in the window of the Mac there is nowhere to paste
// it until ⇧⌘G, and ~/Library isn't even shown.
const pathHow = (path) => t(path.startsWith("/Users/") ? "nfg.path_mac" : "nfg.path");

// The guide is the "Streaming" page (#netflix: its old name): opening and closing
// only start and stop polling.
async function refreshNfGuide() {
  if (PAGE !== "netflix") { closeNfGuide(); return; }
  const st = await api("/api/netflix/guide").catch(() => null);
  if (st && !st.error) renderNfGuide(st);
}

function openNfGuide() {
  refreshNfGuide();
  clearInterval(NFG_TIMER);
  NFG_TIMER = setInterval(refreshNfGuide, 2000);
}

function closeNfGuide() {
  clearInterval(NFG_TIMER);
  NFG_TIMER = null;
}

$("reader-watch").onclick = async () => {
  const r = await openFilm(SESSION.id);
  if (!r || r.error) toast(errMsg(r, t("err.net")), "err");
};
$("reader-nf").onclick = () => {
  const mp = SESSION?.media_path || "";
  openNetflix(mp.includes(":") ? mp.slice(mp.indexOf(":") + 1) : null);
};

function flashLine(i) {
  const p = $("reader-page").querySelector(`.rd-s[data-i="${i}"]`)?.closest(".rd-p");
  if (!p) return;
  p.classList.add("rd-flash");
  p.scrollIntoView({ block: "center", behavior: "smooth" });
  setTimeout(() => p.classList.remove("rd-flash"), 2600);
}

async function nfJump(e) {
  if (e.track_lang) toast(t("ts.nf_lang", e.track_lang), "err");
  // a LinguaMiner video or a half-edited card isn't interrupted
  const playing = SESSION && !isNF() && !$("player").hidden && !V.paused;
  if (playing || !$("card-panel").hidden) { toast(t("ts.nf_line", e.title), "ok"); return; }
  if (SESSION?.id === e.session_id) {
    const s = await api("/api/sessions/" + e.session_id);
    SESSION = s; SEGS = s.transcript; STATUS = s.word_statuses || STATUS;
  } else {
    await openSession(e.session_id, { seg: e.segment_index });
  }
  if (readerOne()) READ_ONE = e.segment_index;
  else READ_PAGE = Math.floor(e.segment_index / READ_PER_PAGE);
  renderReader();
  flashLine(e.segment_index);
  toast(t("ts.nf_pick"), "ok");
}

async function pollNetflix() {
  const r = await api("/api/asbplayer/events?after=" + NF_AFTER).catch(() => null);
  if (!r) return;
  NF_CONNECTED = !!r.connected;
  // a huge image from asbplayer (dialog, Ctrl+Shift+Z): the card will run at low
  // fps. The server reports it once per run. After the captured line's notice
  // ("pick the word"), which would otherwise cover it at once.
  if (r.image_warning) {
    const w = r.image_warning;
    setTimeout(() => toast(t("ts.big_image", w), "err", null, 10000), 3000);
  }
  if (r.link && !document.hidden) openLink(r.link);
  const first = NF_AFTER < 0;
  NF_AFTER = r.last;
  // lines recorded by the overlay over Netflix don't make this window jump
  const loud = r.events.filter((e) => !e.quiet);
  if (!first && loud.length) nfJump(loud[loud.length - 1]);
}
if (!EMBED) {                           // embedded, overlay already follows the video
  setInterval(pollNetflix, 1500);
  pollNetflix();
}

initSync();
initOpensubs();
initOtherLanguage();
initExplain();
initKeys();
initLangMenu();
initCards();
initBest();
initOldCards();
initDictation();
initLibSort();
initPaste();

// navigation, last of all: a page opened on load (#netflix, #ajustes…) already
// finds everything it uses defined
const LINK = /^#link=(\w+)$/.exec(location.hash || "")?.[1];   // before the menu changes it
if (!EMBED) initNav();
if (!EMBED && LINK) openLink(LINK);
