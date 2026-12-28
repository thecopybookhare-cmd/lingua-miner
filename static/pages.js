// The pages of lists and numbers: Library (its order and "Keep watching"), Reader (the
// books), Words and Statistics.
// app.js handles the rest (the video, the open book, the word window); this file
// loads first and uses its helpers when painting ($, api, esc, t…).

// ---------- numbers and dates in the interface language ----------
const fmtInt = (n) => new Intl.NumberFormat(UILANG, { useGrouping: "always" }).format(n);
const fmtPct = (n) => `${new Intl.NumberFormat(UILANG, { maximumFractionDigits: 1 }).format(n)} %`;
// dates arrive as "2026-03-01" and are in UTC, as in charts.js
function fmtDate(iso, opts = { day: "numeric", month: "short" }) {
  return new Intl.DateTimeFormat(UILANG, { ...opts, timeZone: "UTC" }).format(LMCharts.parse(iso));
}
const icon = (id) => `<svg class="ic"><use href="#i-${id}"/></svg>`;

// ---------- Library: the order of the videos ----------
// What each order looks at, and which way. "recent" looks at nothing: as they were added.
const LIB_SORTS = { recent: [], easy: ["comp_pct", -1], hard: ["comp_pct", 1], fresh: ["new_words", 1] };
let LIB = [], LIB_SORT = "recent";
let LIB_SEEN = "";                // what the server said last: the same isn't painted again

// Without subtitles there is no number: at the end, whichever way it goes.
function sortVideos(list, by) {
  const [field, way] = LIB_SORTS[by];
  const newest = (a, b) => (b.created_at || "").localeCompare(a.created_at || "");
  if (!field) return [...list].sort(newest);
  const none = (s) => (s[field] == null ? 1 : 0);
  return [...list].sort((a, b) => none(a) - none(b) || (a[field] - b[field]) * way || newest(a, b));
}

function renderVideos() {
  const several = LIB.length > 1, by = several ? LIB_SORT : "recent";
  $("session-list").dataset.sort = by;
  renderSessionCards($("session-list"), sortVideos(LIB, by));
  $("lib-sort-box").hidden = !several;
  // lines read or heard as the film plays: the number is of those there are so far
  $("lib-sort-note").hidden = by === "recent" || !LIB.some((s) => ["web", "whisper"].includes(s.srt_source));
}

function initLibSort() {
  let kept = null;
  try { kept = localStorage.getItem("lm.lib-sort"); } catch (e) {}
  LIB_SORT = Object.hasOwn(LIB_SORTS, kept || "") ? kept : "recent";
  $("lib-sort").value = LIB_SORT;
  $("lib-sort").onchange = () => {
    LIB_SORT = $("lib-sort").value;
    try { localStorage.setItem("lm.lib-sort", LIB_SORT); } catch (e) {}
    renderVideos();
  };
}

// ---------- Library: "Keep watching" ----------
// Where a video was left, in seconds, and when. In a film of a page, resume_pos is the
// line its lines were read up to (saveReadPos); the place in the film goes apart.
const onSite = (s) => s.source_type === "asbplayer";
const videoPos = (s) => (onSite(s) ? s.film_pos : s.resume_pos) || 0;
const videoAt = (s) => (onSite(s) ? s.film_at : s.resumed_at) || "";

// Neither just opened nor finished: the last 5 %, or the last minute if that is more (of a
// short one, its last tenth). With 15 s left or less, openSession() starts it again.
function halfWay(s) {
  const dur = s.duration_secs || 0, pos = videoPos(s);
  return !!videoAt(s) && pos >= 15 && dur - pos > Math.max(15, dur * 0.05, Math.min(60, dur * 0.1));
}

function keepAt(s) {
  const pos = videoPos(s), dur = s.duration_secs, min = (x) => Math.max(1, Math.floor(x / 60));
  return dur < 600 ? t("lib.keep_at", fmtTime(pos), fmtTime(dur)) : t("lib.keep_min", min(pos), min(dur));
}

function renderKeep() {
  const list = LIB.filter(halfWay).sort((a, b) => videoAt(b).localeCompare(videoAt(a))).slice(0, 3);
  $("keep").hidden = !list.length;
  $("keep-list").innerHTML = list.map((s) => `
    <button type="button" class="keep-one" data-keep="${s.id}" title="${esc(s.title)}">
      <span class="keep-pic" style="${s.thumb ? `background-image:url('${s.thumb}')` : ""}">${s.thumb ? "" : icon(onSite(s) ? "tv" : "folder")}</span>
      <span class="keep-txt"><span class="keep-t">${esc(s.title)}</span>
        <span class="keep-at">${esc([keepAt(s), onSite(s) ? sourceBadge(s).t : ""].filter(Boolean).join(", "))}</span>
        <span class="bar"><i style="width:${(videoPos(s) / s.duration_secs * 100).toFixed(1)}%"></i></span></span>
    </button>`).join("");
  for (const b of $("keep-list").querySelectorAll("[data-keep]")) b.onclick = () => keepGo(b.dataset.keep);
}

// A film of a page goes on in its page, in Chrome. The lines of asbplayer don't say which
// one it is, and from another computer this Chrome can't be opened: then, its lines here.
async function keepGo(id) {
  if (!onSite(LIB.find((s) => s.id === id))) { await openSession(id); return; }
  const r = await api("/api/netflix/open", { method: "POST", body: JSON.stringify({ session: id }) }).catch(() => null);
  if (["err.no_page", "err.host_only"].includes(r?.error_key)) await openSession(id);
  else if (!r || r.error) toast(errMsg(r, t("err.net")), "err");
}

// ---------- Reader: the books ----------
const bookPct = (s) => s.duration_secs
  ? Math.min(100, Math.round((s.resume_pos || 0) / s.duration_secs * 100)) : 0;

const bookFacts = (s) => [
  s.comp_pct != null ? t("books.know", s.comp_pct) : "",
  s.new_words ? tn("books.new", s.new_words) : "",
  s.duration_secs ? t(s.duration_secs === 1 ? "lib.sentences.one" : "lib.sentences", fmtInt(Math.round(s.duration_secs))) : "",
].filter(Boolean).join(", ");

// `list`, the text sessions. On top, the last one read and not finished.
function renderBooks(list) {
  const byRead = [...list].sort((a, b) => (b.resumed_at || "").localeCompare(a.resumed_at || ""));
  const now = byRead.find((s) => s.resumed_at && bookPct(s) > 0 && bookPct(s) < 100);
  $("books-empty").hidden = list.length > 0;
  $("book-open").classList.toggle("primary", !now);      // a single filled button
  $("book-now").hidden = !now;
  $("book-now").innerHTML = !now ? "" : `
    <div class="bn-txt"><h3>${esc(now.title)}</h3>
      <p class="dim">${esc(t("books.at", bookPct(now)))}. ${esc(bookFacts(now))}.</p>
      <div class="bar"><i style="width:${bookPct(now)}%"></i></div></div>
    <button type="button" class="primary" data-open="${now.id}">${esc(t("books.resume"))}</button>`;
  $("book-list").innerHTML = list.map((s) => `
    <div class="row">
      <button type="button" class="row-main" data-open="${s.id}">
        <span class="row-t">${esc(s.title)}</span><span class="row-s">${esc(bookFacts(s))}</span></button>
      <span class="row-n">${bookPct(s) % 100 ? bookPct(s) + " %" : esc(t(bookPct(s) ? "books.read" : "books.unread"))}</span>
      <button type="button" class="row-x" data-del="${s.id}" title="${esc(t("lib.delete"))}" aria-label="${esc(t("books.delete", s.title))}">${icon("trash")}</button>
    </div>`).join("");
  for (const b of $("books").querySelectorAll("[data-open]")) b.onclick = () => openSession(b.dataset.open);
  for (const b of $("books").querySelectorAll("[data-del]"))
    b.onclick = () => deleteSession(b.dataset.del, list.find((s) => s.id === b.dataset.del).title);
}

// ---------- Reader: a text that is pasted ----------
const PASTE_MAX = 2000000;       // the server cuts there (textimport.MAX_CHARS)

function checkPaste() {
  const text = $("paste-text").value;
  $("paste-read").disabled = !/\S/.test(text);
  $("paste-note").textContent = text.length > PASTE_MAX ? t("paste.long", fmtInt(PASTE_MAX)) : "";
}

// Without `text`, as it was left: closing it by accident loses nothing.
function openPaste(text = null) {
  if (text !== null) { $("paste-name").value = ""; $("paste-text").value = text; }
  checkPaste();
  $("paste-dlg").showModal();
  $("paste-text").setSelectionRange(0, 0);
  $("paste-text").scrollTop = 0;
}

async function readPaste() {
  const text = $("paste-text").value;
  $("paste-read").disabled = true;            // two clicks don't make two
  const r = await api("/api/sessions/paste", { method: "POST",
    body: JSON.stringify({ title: $("paste-name").value, text }) }).catch(() => null);
  if (!r?.job_id) {
    checkPaste();
    $("paste-note").textContent = errMsg(r, t("err.net"));
    return;
  }
  $("paste-dlg").close();
  if (await openRead(r.job_id, t("paste.btn")) && $("paste-text").value === text)
    $("paste-name").value = $("paste-text").value = "";
}

// The job that makes the session, of a file or of what was pasted; then, to read.
async function openRead(jid, label) {
  const res = await pollJob(jid, label);
  if (!res?.session_id) return false;
  toast(tn("rd.imported", res.sentences), "ok");
  openSession(res.session_id);
  return true;
}

// Ctrl/⌘+V with the list of books in view and nowhere to write: only with a text to
// read, more than a couple of lines. An address or a loose word opens nothing.
function pasteOnPage(e) {
  if (PAGE !== "lector" || $("books").hidden || !$("help-view").hidden || !$("conj-view").hidden
    || document.querySelector("dialog[open]")
    || e.target.closest?.('input:not([type="file"]), textarea, select, [contenteditable]')) return;
  const text = e.clipboardData?.getData("text/plain") || "", trimmed = text.trim();
  if (/^\w+:\/\/\S+$/.test(trimmed) || (trimmed.length < 200 && trimmed.split(/\s*\n\s*/).length < 3)) return;
  e.preventDefault();
  openPaste(text);
}

function initPaste() {
  $("paste-open").onclick = () => openPaste();
  $("paste-text").oninput = checkPaste;
  $("paste-cancel").onclick = () => $("paste-dlg").close();
  $("paste-dlg").onsubmit = (e) => { e.preventDefault(); return readPaste(); };
  document.addEventListener("paste", pasteOnPage);
}

// ---------- Words ----------
const WL = { status: "", q: "", sort: "recent", words: [], total: 0, counts: {}, seq: 0 };
const WL_PAGE = 100;
const WL_STATES = ["learning", "known", "tracking", "ignored"];

// `status` comes from Statistics ("Learning, 31"): it arrives already filtered
function openWords() { return loadWords(); }

async function loadWords({ more = false } = {}) {
  const seq = ++WL.seq;
  const p = new URLSearchParams({ status: WL.status, q: WL.q, sort: WL.sort,
    offset: more ? WL.words.length : 0, limit: WL_PAGE });
  const r = await api("/api/words?" + p).catch(() => null);
  if (seq !== WL.seq) return;                       // something else was requested
  if (!r?.words) { $("wl-count").textContent = t("wl.error"); return; }
  WL.words = more ? WL.words.concat(r.words) : r.words;
  WL.total = r.total; WL.counts = r.counts;
  renderWordList();
}

function renderWordList() {
  const all = WL_STATES.reduce((n, s) => n + (WL.counts[s] || 0), 0);
  const tabs = [["", t("wl.all"), all],
    ...WL_STATES.filter((s) => s !== "tracking" || WL.counts.tracking || WL.status === s)
      .map((s) => [s, t("wl." + s), WL.counts[s] || 0])];
  $("wl-filter").innerHTML = tabs.map(([s, label, n]) =>
    `<button type="button" data-st="${s}" aria-pressed="${s === WL.status}">${esc(label)} <span class="n">${fmtInt(n)}</span></button>`).join("");
  for (const b of $("wl-filter").children)
    b.onclick = () => { WL.status = b.dataset.st; loadWords(); };
  $("wl-count").textContent = WL.total ? (WL.q ? tn("wl.found", WL.total) : "")
    : t(WL.q ? "wl.none_q" : all ? "wl.none_st" : "wl.empty");
  $("wl-more").hidden = WL.words.length >= WL.total;
  $("wl-list").innerHTML = WL.words.map((w, i) => `
    <div class="row" data-i="${i}">
      <button type="button" class="row-main" aria-expanded="false">
        <span class="row-t w-${w.status}">${esc(w.lemma)}</span><span class="row-s">${esc(w.meaning)}</span></button>
      <span class="row-n wl-lv">${esc(t("freq." + w.level))}</span>
      <span class="row-n wl-d">${esc(fmtDate(w.date))}</span>
      <select class="wl-st" aria-label="${esc(t("wl.state_of", w.lemma))}">${["unknown", ...WL_STATES].map((s) =>
        `<option value="${s}"${s === w.status ? " selected" : ""}>${esc(t(s === "tracking" ? "wl.tracking" : "st." + s))}</option>`).join("")}</select>
    </div>`).join("");
  for (const row of $("wl-list").children) {
    const w = WL.words[+row.dataset.i];
    row.querySelector(".row-main").onclick = () => toggleWord(row, w);
    row.querySelector(".wl-st").onchange = async (e) => {
      await setStatus(w.lemma, e.target.value);
      loadWords();
    };
  }
}

// Below the row: what it means and where it has come up in your videos and books.
async function toggleWord(row, w) {
  const btn = row.querySelector(".row-main");
  const open = btn.getAttribute("aria-expanded") === "true";
  btn.setAttribute("aria-expanded", String(!open));
  if (open) { row.nextElementSibling.remove(); return; }
  const box = document.createElement("div");
  box.className = "row-more";
  box.innerHTML = `<p class="dim">${esc(t("stats.loading"))}</p>`;
  row.after(box);
  const [info, ex] = await Promise.all([
    api("/api/lookup", { method: "POST", body: JSON.stringify({ selection: w.lemma, sentence: w.lemma }) }).catch(() => null),
    api("/api/examples?lemma=" + encodeURIComponent(w.lemma)).catch(() => null)]);
  if (!box.isConnected) return;
  // the card's one is already in the row
  const senses = [...new Set([...(info?.senses || []).map((s) => s.es), info?.word_es]
    .filter((x) => x && x !== w.meaning))].slice(0, 5);
  const list = ex?.examples || [];
  box.innerHTML = `
    ${senses.length ? `<p class="wm-senses">${esc(senses.join(", "))}</p>` : ""}
    ${list.map((e) => `<button type="button" class="wm-ex" data-sid="${e.session_id}" data-seg="${e.index}" data-start="${e.start}">
      <span>${esc(e.text)}</span><small>${esc(e.session_title)}</small></button>`).join("")}
    ${senses.length || list.length ? "" : `<p class="dim">${esc(t("wl.no_info"))}</p>`}`;
  for (const b of box.querySelectorAll(".wm-ex"))
    b.onclick = () => openSession(b.dataset.sid, { seg: +b.dataset.seg, start: +b.dataset.start });
}

// ---------- Statistics ----------
const RANGES = [14, 30, 90];
const ST = { data: null, range: 14, day: null, seq: 0 };

const fig = (v, label, sub = "") => `<div class="fig"><div class="fig-v">${v}</div><div class="fig-l">${esc(label)}</div>${sub ? `<div class="fig-s">${esc(sub)}</div>` : ""}</div>`;

async function openStats() {
  if (!ST.data) $("stats-body").innerHTML = `<p class="dim">${esc(t("stats.loading"))}</p>`;
  let s;
  try { s = await api("/api/stats"); } catch (e) { s = null; }
  if (!s || s.error || s.total_cards == null) {
    ST.data = null;
    $("stats-body").innerHTML = `<p class="dim">${esc(t("stats.error"))}</p>`;
    return;
  }
  ST.data = s;
  ST.day = null;
  renderStats();
}

function renderStats() {
  const s = ST.data, week = (by) => LMCharts.perDay(by, s.today, 7).reduce((n, d) => n + d.n, 0);
  const cards7 = week(s.cards_by_day), known7 = week(s.known_by_day);
  const known = s.status_counts.known || 0;
  // null retention: Anki connected but the deck has no reviews yet; like no Anki, "—"
  const ret = s.anki?.retention != null ? fmtPct(s.anki.retention) : "—";
  $("stats-body").innerHTML = `
    <div class="figs">
      ${fig(fmtInt(s.total_cards), tn("stats.cards", s.total_cards), t("stats.week", fmtInt(cards7)))}
      ${fig(s.streak_days || 0, tn("stats.days", s.streak_days || 0), t("stats.best", s.best_streak || 0))}
      ${fig(fmtInt(known), tn("stats.known", known), t("stats.week", fmtInt(known7)))}
      ${fig(ret, t("stats.retention_anki"), t(s.anki ? "stats.retention_is" : "stats.anki_closed"))}
    </div>
    <div class="segmented" id="stats-range" role="group" aria-label="${esc(t("stats.range"))}">${RANGES.map((n) =>
      `<button type="button" data-n="${n}" aria-pressed="${n === ST.range}">${esc(t("stats.r" + n))}</button>`).join("")}</div>
    <section><h3>${esc(t("stats.h_known"))}</h3>
      <p class="sum" id="known-sum"></p><div class="chart" id="known-chart"></div></section>
    <section><h3>${esc(t("stats.h_daily"))}</h3>
      <p class="sum" id="daily-sum"></p><div class="chart" id="daily-chart"></div>
      <div id="day-cards" aria-live="polite"></div></section>
    <div class="stat-cols">
      <section><h3>${esc(t("stats.h_reviews"))}</h3>${reviewsHtml(s)}</section>
      <section><h3>${esc(t("stats.h_words"))}</h3>${wordsHtml(s.status_counts)}</section>
    </div>
    ${s.sources.length ? `<section><h3>${esc(t("stats.h_sources"))}</h3><div class="rows">${s.sources.map((x) => `
      <div class="row"><button type="button" class="row-main" data-open="${x.session_id}">
        <span class="row-t">${esc(x.title)}</span><span class="row-s">${esc(sourceBadge(x).t)}</span></button>
        <span class="row-bar"><i style="width:${(x.cards / s.sources[0].cards * 100).toFixed(1)}%"></i></span>
        <span class="row-n">${fmtInt(x.cards)}</span></div>`).join("")}</div></section>` : ""}`;
  for (const b of $("stats-range").children)
    b.onclick = () => { ST.range = +b.dataset.n; ST.day = null; renderStats(); $("stats-range").querySelector(`[data-n="${ST.range}"]`).focus(); };
  for (const b of $("stats-body").querySelectorAll("[data-open]")) b.onclick = () => openSession(b.dataset.open);
  for (const b of $("stats-body").querySelectorAll("[data-words]"))
    b.onclick = () => { WL.status = b.dataset.words; WL.q = $("wl-search").value = ""; showPage("palabras", { push: true }); };
  if (s.anki) bindForecast($("stats-body").querySelector(".forecast"), s);
  CH_W = $("stats-body").clientWidth;
  drawCharts();
}

// The rest of the week in Anki: seven columns with their number on top.
function reviewsHtml(s) {
  const a = s.anki;
  if (!a) return `<p class="dim">${esc(t("stats.no_anki"))}</p>`;
  const kv = (label, n) => `<div class="kv"><span>${esc(label)}</span><b>${fmtInt(n)}</b></div>`;
  return `<div class="forecast" role="img" aria-label="${esc(t("stats.aria_forecast"))}"></div>
    ${kv(t("stats.today"), a.due_today)}${kv(t("stats.next7"), a.due_7d)}${kv(t("stats.next30"), a.due_30d)}
    ${kv(t("stats.mature"), a.mature)}`;
}

function bindForecast(box, s) {
  const max = Math.max(1, ...s.anki.forecast), today = LMCharts.parse(s.today);
  box.innerHTML = s.anki.forecast.map((n, i) => {
    const day = new Date(today + i * 86400000).toISOString().slice(0, 10);
    return `<div><b>${n}</b><i style="height:${(n / max * 56).toFixed(1)}px"></i><span>${esc(i ? fmtDate(day, { weekday: "short" }) : t("stats.today"))}</span></div>`;
  }).join("");
}

// "Your words": how many in each state; clicking opens Words with that filter.
function wordsHtml(c) {
  const k = c.known || 0, l = (c.learning || 0) + (c.tracking || 0), sum = k + l || 1;
  return `<div class="wbar" role="img" aria-label="${esc(t("stats.aria_words", fmtInt(k), fmtInt(l)))}">
      <span class="k" style="flex:${k / sum}"></span><span class="l" style="flex:${l / sum}"></span></div>
    ${[["known", k, "k"], ["learning", c.learning || 0, "l"], ...(c.tracking ? [["tracking", c.tracking, "l"]] : []),
      ["ignored", c.ignored || 0, ""]].map(([st, n, cls]) =>
      `<button type="button" class="kv" data-words="${st}"><span><i class="dot ${cls}"></i>${esc(t("wl." + st))}</span><b>${fmtInt(n)}</b></button>`).join("")}`;
}

function drawCharts() {
  const s = ST.data;
  if (!s || !$("known-chart")) return;
  const name = t("stats.in" + ST.range);
  // known words
  const run = LMCharts.running(s.known_by_day, s.today, ST.range);
  const gained = run.reduce((n, d) => n + d.n, 0), total = run[run.length - 1].total;
  $("known-sum").textContent = total ? t("stats.known_sum", fmtInt(total), fmtInt(gained), name) : "";
  if (total) lineChart($("known-chart"), run);
  else $("known-chart").innerHTML = `<p class="dim">${esc(t("stats.empty_known"))}</p>`;
  // cards per day
  const days = LMCharts.perDay(s.cards_by_day, s.today, ST.range);
  const sum = days.reduce((n, d) => n + d.n, 0), active = days.filter((d) => d.n).length;
  if (!sum) {
    $("daily-sum").textContent = "";
    $("daily-chart").innerHTML = `<p class="dim">${esc(t("stats.empty_daily", name))}</p>`;
    return;
  }
  const best = days.reduce((a, b) => (b.n > a.n ? b : a));
  $("daily-sum").textContent = [tn("stats.daily_sum", sum).replace("{1}", name), tn("stats.daily_active", active),
    t("stats.daily_best", fmtDate(best.date, { day: "numeric", month: "long" }), best.n)].join(" ");
  barChart($("daily-chart"), days, sum / ST.range);
  if (ST.day) markDay();
  else showDay([...days].reverse().find((d) => d.n).date);
}

// When the width changes they are drawn again; the height also changes on
// opening the table, and redrawing then would close it.
let CH_W = 0;
function redrawCharts() {
  const w = $("stats-body").clientWidth;
  if (!w || w === CH_W) return;
  CH_W = w;
  drawCharts();
}

// Shared measures: the SVG is at real size, so the text isn't stretched.
const CH = { h: 190, left: 38, right: 12, top: 14, bottom: 26 };
function chartFrame(box, dates, ticks) {
  const w = Math.max(280, box.clientWidth || 860);
  const x0 = CH.left, x1 = w - CH.right, y0 = CH.h - CH.bottom, y1 = CH.top;
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const y = (v) => y0 - (v - lo) / (hi - lo) * (y0 - y1);
  const step = (x1 - x0) / dates.length;
  const x = (i) => x0 + step * (i + 0.5);
  const marks = LMCharts.labelled(dates.length, w < 520 ? 4 : 7);
  const grid = ticks.map((v) => `<line class="${v === lo ? "base" : "grid"}" x1="${x0}" x2="${x1}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/>
    <text class="ax" x="${x0 - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${fmtInt(v)}</text>`).join("")
    + marks.map((i) => `<text class="ax" x="${x(i).toFixed(1)}" y="${CH.h - 6}" text-anchor="${i === dates.length - 1 && step < 30 ? "end" : "middle"}">${esc(i === dates.length - 1 ? t("stats.today") : fmtDate(dates[i]))}</text>`).join("");
  return { w, x, y, x0, x1, y0, y1, step, grid };
}

// What the two charts share: a box with the day's figure under the mouse or
// chosen with the arrows, and the table with all the numbers.
function chartHover(box, days, f, { mark, text, pick }) {
  box.insertAdjacentHTML("beforeend", `<div class="tip" role="status" hidden><b></b><span></span></div>`);
  const tip = box.querySelector(".tip"), svg = box.querySelector("svg");
  let at = -1;
  const show = (i) => {
    at = Math.max(0, Math.min(days.length - 1, i));
    const [head, sub] = text(days[at]);
    tip.firstChild.textContent = head; tip.lastChild.textContent = sub;
    tip.hidden = false;
    const half = tip.offsetWidth / 2;
    tip.style.left = Math.max(half, Math.min(f.w - half, f.x(at))) + "px";
    mark(at);
  };
  const hide = () => { tip.hidden = true; at = -1; mark(-1); };
  const idx = (e) => Math.floor((e.clientX - svg.getBoundingClientRect().left - f.x0) / f.step);
  svg.onpointermove = (e) => show(idx(e));
  svg.onpointerleave = hide;
  svg.onblur = hide;
  svg.onfocus = () => { if (svg.matches(":focus-visible")) show(days.length - 1); };
  if (pick) svg.onclick = (e) => pick(days[Math.max(0, Math.min(days.length - 1, idx(e)))].date);
  svg.onkeydown = (e) => {
    const to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: days.length - 1 }[e.key];
    if (to !== undefined) show(to);
    else if (pick && at >= 0 && (e.key === "Enter" || e.key === " ")) pick(days[at].date);
    else return;
    e.preventDefault(); e.stopPropagation();
  };
}

function chartTable(days, cols) {
  return `<details class="chart-table"><summary>${esc(t("stats.table"))}</summary><div><table>
    <thead><tr>${cols.map(([h]) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${[...days].reverse().map((d) => `<tr>${cols.map(([, v]) => `<td>${esc(v(d))}</td>`).join("")}</tr>`).join("")}</tbody>
  </table></div></details>`;
}

function lineChart(box, days) {
  const dom = LMCharts.domain(days.map((d) => d.total));
  const f = chartFrame(box, days.map((d) => d.date), dom.ticks);
  const pts = days.map((d, i) => `${f.x(i).toFixed(1)},${f.y(d.total).toFixed(1)}`);
  const last = days.length - 1;
  // without zero at the bottom, the fill would mislead about size: just the line
  const area = dom.zero ? `<polygon class="area" points="${f.x(0).toFixed(1)},${f.y0} ${pts.join(" ")} ${f.x(last).toFixed(1)},${f.y0}"/>` : "";
  box.innerHTML = `<svg role="img" tabindex="0" aria-label="${esc(t("stats.aria_known"))}. ${esc($("known-sum").textContent)}" width="${f.w}" height="${CH.h}" viewBox="0 0 ${f.w} ${CH.h}">
    ${f.grid}${area}<polyline class="line" points="${pts.join(" ")}"/>
    <line class="cross" x1="0" x2="0" y1="${f.y1}" y2="${f.y0}" visibility="hidden"/>
    <circle class="end" cx="${f.x(last).toFixed(1)}" cy="${f.y(days[last].total).toFixed(1)}" r="4.5"/></svg>`;
  const cross = box.querySelector(".cross"), dot = box.querySelector(".end");
  chartHover(box, days, f, {
    mark: (i) => {
      cross.setAttribute("visibility", i < 0 ? "hidden" : "visible");
      const k = i < 0 ? last : i;
      cross.setAttribute("x1", f.x(k)); cross.setAttribute("x2", f.x(k));
      dot.setAttribute("cx", f.x(k)); dot.setAttribute("cy", f.y(days[k].total));
    },
    text: (d) => [tn("stats.n_known", d.total).replace("{0}", fmtInt(d.total)),
      `${fmtDate(d.date, { weekday: "short", day: "numeric", month: "long" })}${d.n ? ", +" + fmtInt(d.n) : ""}`],
  });
  box.insertAdjacentHTML("beforeend", chartTable(days, [[t("stats.day"), (d) => fmtDate(d.date)],
    [t("stats.added"), (d) => fmtInt(d.n)], [t("stats.total"), (d) => fmtInt(d.total)]]));
}

function barChart(box, days, mean) {
  const ticks = LMCharts.ticks(0, Math.max(...days.map((d) => d.n)));
  const f = chartFrame(box, days.map((d) => d.date), ticks);
  const bw = Math.min(24, Math.max(2, f.step - Math.max(2, f.step * 0.28)));
  const bars = days.map((d, i) => {
    if (!d.n) return "";
    const x = f.x(i) - bw / 2, top = f.y(d.n), r = Math.min(4, bw / 2, f.y0 - top);
    return `<path class="bar" data-d="${d.date}" d="M${x.toFixed(1)},${f.y0}V${(top + r).toFixed(1)}q0,${-r} ${r},${-r}h${(bw - 2 * r).toFixed(1)}q${r},0 ${r},${r}V${f.y0}z"/>`;
  }).join("");
  const my = f.y(mean).toFixed(1);
  box.innerHTML = `<svg role="img" tabindex="0" aria-label="${esc(t("stats.aria_daily"))}. ${esc($("daily-sum").textContent)}" width="${f.w}" height="${CH.h}" viewBox="0 0 ${f.w} ${CH.h}">
    <rect class="col" y="${f.y1}" height="${f.y0 - f.y1}" width="${f.step.toFixed(1)}" visibility="hidden"/>
    ${f.grid}${bars}<line class="mean" x1="${f.x0}" x2="${f.x1}" y1="${my}" y2="${my}"/></svg>
    <p class="mean-key"><i></i>${esc(t("stats.mean", new Intl.NumberFormat(UILANG, { maximumFractionDigits: 1 }).format(mean)))}</p>`;
  const col = box.querySelector(".col");
  chartHover(box, days, f, {
    mark: (i) => {
      col.setAttribute("visibility", i < 0 ? "hidden" : "visible");
      if (i >= 0) col.setAttribute("x", f.x(i) - f.step / 2);
    },
    text: (d) => [tn("stats.n_cards", d.n), fmtDate(d.date, { weekday: "short", day: "numeric", month: "long" })],
    pick: showDay,
  });
  box.insertAdjacentHTML("beforeend", chartTable(days, [[t("stats.day"), (d) => fmtDate(d.date)],
    [t("stats.h_cards"), (d) => fmtInt(d.n)]]));
}

function markDay() {
  for (const b of $("daily-chart").querySelectorAll(".bar")) b.classList.toggle("on", b.dataset.d === ST.day);
}

// The cards of the chosen day, below the bars.
async function showDay(day) {
  ST.day = day;
  markDay();
  const seq = ++ST.seq;
  const r = await api("/api/cards/day?date=" + day).catch(() => null);
  if (seq !== ST.seq || !$("day-cards")) return;
  const list = r?.cards || [];
  const when = day === ST.data.today ? t("stats.today") : fmtDate(day, { weekday: "long", day: "numeric", month: "long" });
  $("day-cards").innerHTML = `<h4>${esc(when)}: ${esc(tn("stats.n_cards", list.length))}</h4>
    <div class="rows">${list.map((c, i) => `<div class="row"><button type="button" class="row-main" data-i="${i}">
      <span class="row-t">${esc(c.word)}</span><span class="row-s">${esc(c.meaning)}</span></button>
      ${noVoiceHtml(c, i)}<span class="row-n row-src">${esc(c.title)}</span></div>`).join("")}</div>
    ${list.some((c) => c.at != null) ? `<p class="dim">${esc(t("stats.to_line_how"))}</p>` : ""}`;
  for (const b of $("day-cards").querySelectorAll("[data-i]")) {
    const c = list[+b.dataset.i];
    b.title = c.sentence;
    b.onclick = () => openSession(c.session_id, { seg: c.segment_index });
  }
  for (const b of $("day-cards").querySelectorAll("[data-voice]"))
    b.onclick = () => cardVoice(list[+b.dataset.voice], b);
}

// A card that came out without voice: says so and, if it can be put right, how. On
// a site, its line in the episode (at: its second); a video of yours is cut again.
function noVoiceHtml(c, i) {
  if (!c.no_voice) return "";
  const label = c.at != null ? t("stats.to_line", fmtTime(c.at))
    : c.source_type !== "asbplayer" ? t("ts.rec_again") : "";
  return `<span class="row-n">${esc(t("stats.no_voice"))}</span>${label
    ? `<button type="button" class="small" data-voice="${i}">${esc(label)}</button>` : ""}`;
}

async function cardVoice(c, btn) {
  const site = c.at != null;
  btn.disabled = true;
  // in Chrome, not with a link: the default browser may be one without the extension
  const r = await api(site ? "/api/netflix/open" : `/api/cards/${c.id}/record-again`,
    { method: "POST", body: JSON.stringify(site ? { card: c.id } : {}) }).catch(() => null);
  btn.disabled = false;
  if (!r || r.error) { toast(errMsg(r, t("err.net")), "err"); return; }
  if (site) return;
  toast(t("ts.card_voiced", c.word), "ok");
  if (PAGE === "estadisticas") showDay(ST.day);
}

// ---------- Tutorials ----------
// Each chapter: its icon and the page it leads to, if it leads to one.
const CHAPTERS = [
  ["anki", "i-link", "ajustes/anki", "set.sec_anki", "https://apps.ankiweb.net", "need.anki_do"], ["netflix", "i-tv", "netflix", "nav.netflix"],
  ["video", "i-folder", "biblioteca", "nav.library"],
  ["subs", "i-captions"], ["colors", "i-words"], ["card", "i-star"],
  ["books", "i-book", "lector", "nav.reader"], ["known", "i-gauge", "nivel", "nav.level"],
  ["trouble", "i-alert", "ajustes/reporte", "nav.settings"],
];

// What makes the app better and needs a key: where to get it, and where it goes.
const NEXT_LEVEL = [
  ["deepl", "i-globe", "ajustes/deepl", "nav.settings", "https://www.deepl.com/en/developers", "set.deepl_get"],
  ["gemini", "i-speech", "ajustes/explain", "nav.settings", "https://aistudio.google.com/apikey", "set.explain_get_google"],
  ["other", "i-puzzle", "ajustes/explain", "nav.settings"],
];

// Only rebuilt if the language or the keys change: repainting would close the
// chapter being read.
function renderChapters() {
  const box = $("tut-chapters"), K = SETTINGS?.keymap || {};
  const keys = [K.mine || "q", K.recommended || "r"].map((k) => k.toUpperCase());
  const sig = [UILANG, ...keys].join();
  if (box.dataset.sig === sig) return;
  box.dataset.sig = sig;
  const chapter = ([id, icon, page, name, url, site], n) => `
    <details class="tut-ch"><summary><svg class="ic"><use href="#${icon}"/></svg>
      <span><b>${n}${esc(t(`tut.${id}_t`))}</b><span class="dim">${esc(t(`tut.${id}_d`))}</span></span></summary>
      <div class="tut-text">${t(`tut.${id}_p`, ...keys).split("\n").map((p) => `<p>${esc(p)}</p>`).join("")}
      ${url ? `<a href="${url}" target="_blank" rel="noopener">${esc(t(site))}</a> · ` : ""}${
        page ? `<a href="#${page}">${esc(t("tut.go", t(name)))}</a>` : ""}</div></details>`;
  box.innerHTML = CHAPTERS.map((c, i) => chapter(c, `${i + 1}. `)).join("");
  $("tut-next").innerHTML = NEXT_LEVEL.map((c) => chapter(c, "")).join("");
}
