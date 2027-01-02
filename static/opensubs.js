// Subtitles other people uploaded to OpenSubtitles.com, for a film that brings none
// (app/opensubs.py). The same box over a page, in the note that says what can be done, and
// in the app's own player, in the column where the lines would be.
//
// Nothing is sent until "Search" is pressed: what they watch is nobody's business. The one
// that is chosen goes on like a file of the person's, and then Whisper hears a bit of the
// film and puts it on time (sync.js).
//
// Loaded before app.js; it uses its functions only when run.

let OS_FILM = null;              // {title, name, imdb}: what the box is open for. null: shut
let OS_BUSY = false;

const osOn = () => !!SETTINGS?.opensubs;

// ---------- the name of the film ----------
// Pages and files write a lot around it. What is left goes in a box where it can be put
// right, so this only has to do well with the usual.
const OS_EPISODES = [
  /\bS(\d{1,2})[\s.:-]*E(\d{1,3})\b/i,
  /\b(\d{1,2})x(\d{1,3})\b/,
  /\b(?:season|temporada|saison|staffel|stagione|seizoen)\s*(\d{1,2})\W+(?:episode|épisode|episodio|episódio|cap[ií]tulo|capítol|folge|aflevering|ep)\W*(\d{1,3})\b/i,
  /\b()E(?:p(?:isode)?)?\W?(\d{1,3})\b/,
];
const OS_COPY = /\b(?:\d{3,4}p|4k|uhd|hdtv|blu-?ray|b[dr]rip|web-?(?:dl|rip)|hd-?(?:rip|cam)|dvd-?(?:rip|scr)|[xh][ .]?26[45]|hevc|xvid|remux|vostfr|truefrench)\b.*$/i;
const OS_BEFORE = /^(?:watch|ver|mira|regarder|voir|assistir|guarda(?:re)?|veure)\s+(?=\S)/i;
const OS_AFTER = /\s+(?:(?:en\s+)?streaming|watch\s+free|free\s+online|online|gratis|full\s+movie|pel[ií]cula\s+completa|en\s+l[ií]nea|v[fo]|vose|hd)$/i;

function osGuess(title, host = "") {
  let s = String(title || "").trim(), season = "", episode = "";
  const number = /^\W*(tt\d{7,9})\b/.exec(s);
  if (number) return { name: number[1], season, episode };
  const bare = s.replace(/\.(?:mkv|mp4|avi|webm|mov|m4v|wmv|mpe?g|ts)$/i, "");
  const file = bare !== s || !/\s/.test(s);
  s = file ? bare.replace(/[._]+/g, " ") : bare;
  for (const re of OS_EPISODES) {
    const m = re.exec(s);
    if (!m) continue;
    [season, episode] = [m[1], m[2]].map((n) => n && String(+n));
    s = s.slice(0, m.index).trim() || s.slice(m.index + m[0].length);
    break;
  }
  // the site signs its titles, before or after
  const plain = (x) => x.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""), site = plain(host);
  const parts = s.split(/\s+[|–—·•-]\s+|\s*\|\s*/).map((p) => {
    p = p.replace(OS_COPY, "").replace(OS_BEFORE, "");
    for (let was = ""; was !== p;) { was = p; p = p.replace(OS_AFTER, ""); }
    return p.replace(/^[\s:,|–—-]+|[\s:,|–—([-]+$/g, "");
  }).filter((p) => plain(p) && !(site && site.includes(plain(p))));
  let name = parts[0] || "";
  // the year it was made tells it from others; one in its own title doesn't
  const last = new Date().getFullYear() + 1;
  const years = [...name.matchAll(file ? /\b((?:19|20)\d\d)\b/g : /[([]((?:19|20)\d\d)[)\]]/g)].filter((m) => m.index > 0 && +m[1] <= last);
  const year = years[years.length - 1];
  if (year) name = `${name.slice(0, year.index).replace(/[\s([]+$/, "")} (${year[1]})`;
  return { name, season, episode };
}

// ---------- the box ----------
function osOpen() {
  const title = EMBED ? EMBED_TITLE : SESSION?.title, at = EMBED ? `${WEB.page} ${WEB.tab}` : SESSION?.page_url || "";
  const { name, season, episode } = osGuess(title, EMBED ? webHost() : "");
  // its number in IMDb, which many players have in their address, is never mistaken
  OS_FILM = { name, imdb: (/\btt\d{7,9}\b/.exec(`${title} ${at}`) || [""])[0] };
  $("os-q").value = name;
  $("os-s").value = season;
  $("os-e").value = episode;
  $("os-box").hidden = false;
  $("os-q").focus();
}

function osClose() {
  if (!OS_FILM) return;
  OS_FILM = null;
  osSay("");
  osRows([]);
  osBusy(false);
  $("os-box").hidden = true;
}

const osSay = (text) => { $("os-says").textContent = text; };

function osRows(rows) {
  $("os-list").hidden = !rows.length;
  $("os-list").replaceChildren(...rows.map((r) => {
    const b = document.createElement("button"), more = document.createElement("small");
    b.type = "button";
    b.textContent = r.title || r.release;
    more.textContent = [r.match && t("os.match"), r.deaf && t("os.deaf"), t("os.downloads", r.downloads.toLocaleString(UILANG)),
      r.title && r.release].filter(Boolean).join(" · ");
    b.append(more);
    b.onclick = () => osUse(r);
    return b;
  }));
}

function osBusy(on) {
  OS_BUSY = on;
  for (const b of [$("os-go"), ...$("os-list").children]) b.disabled = on;
}

// One question at a time, and only while the box is still that film's.
async function osAsk(path, body, says) {
  const film = OS_FILM;
  osBusy(true);
  osSay(says);
  const r = await api(`/api/opensubtitles/${path}`, { method: "POST", body: JSON.stringify(body) }).catch(() => null);
  if (OS_FILM !== film) return null;
  osBusy(false);
  osSay(!r || r.error ? errMsg(r, t("err.net")) : "");
  return r && !r.error ? r : null;
}

async function osSearch() {
  const q = $("os-q").value.trim();
  if (!q || OS_BUSY) return;
  const r = await osAsk("search", { query: q, season: +$("os-s").value || null, episode: +$("os-e").value || null,
    imdb: q === OS_FILM.name ? OS_FILM.imdb : "", session: EMBED ? "" : SESSION.id }, t("os.searching"));
  if (!r) return;
  osRows(r.results);
  if (!r.results.length) osSay(t("os.none", activeLangName(), q));
}

async function osUse(row) {
  if (OS_BUSY) return;
  const film = OS_FILM, sid = SESSION?.id;
  const r = await osAsk("get", { file_id: row.file_id }, t("os.getting"));
  if (!r) return;
  osBusy(true);
  const on = EMBED ? await webLines({ lang: SETTINGS.language, format: "file", text: r.file }, true) : await osAttach(sid, r.file);
  if (OS_FILM === film) { osBusy(false); osSay(t("err.os_failed")); }      // it is still open: they aren't on
  if (!on) return;
  toast(r.left === null ? t("os.on") : t("os.on_left", r.left), "ok");
  // those of this very file are already on time; the others were made for another copy
  if (row.match) return;
  openSync();
  if (!syncDeaf()) syncAuto();
}

async function osAttach(sid, file) {
  const form = new FormData();
  form.append("file", embedFile(file, "text/plain"), "opensubtitles.srt");
  const r = await api(`/api/sessions/${sid}/subtitles`, { method: "POST", body: form }).catch(() => null);
  if (!r || r.error || SESSION?.id !== sid) return false;
  osClose();
  await linesReplaced(sid, r.segments);
  return SESSION?.id === sid && SEGS.length > 0;
}

function initOpensubs() {
  if (EMBED) $("embed-ask").append($("os-box"));
  $("os-form").onsubmit = (e) => { e.preventDefault(); return osSearch(); };
  $("os-btn").onclick = osOpen;
  $("os-back").onclick = osClose;
  $("os-box").addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.stopPropagation();
    osClose();
  });
}
