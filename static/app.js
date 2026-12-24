const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (path, opts = {}) => {
  // Con FormData el Content-Type lo pone el navegador, porque lleva el
  // boundary del multipart. Fijarlo a json rompía la subida en silencio.
  const json = !(opts.body instanceof FormData);
  const r = await fetch(path, {
    ...(json ? { headers: { "Content-Type": "application/json" } } : {}),
    ...opts,
  });
  return r.json();
};
let TOAST_T = null;
// el tercer argumento pinta un botón dentro del aviso. Lo pide el "deshacer"
// del lector: dar un recuento sin marcha atrás es lo que hace que la gente
// desconfíe de su propio contador.
// `ms`: cuánto se ve (por defecto 2,6 s, o 7 s con botón); los avisos largos
// necesitan más para leerse.
const toast = (msg, cls = "ok", accion = null, ms = null) => {
  const t = $("toast");
  clearTimeout(TOAST_T);
  // en pantalla completa real solo se pinta lo que va dentro de ella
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

// El aviso de lo que contestas con una tecla o con un botón de la ventana de
// palabra sale junto a la línea, donde ya estás mirando. #line-toast es lo
// primero de #overlay-sub: queda justo encima de la línea y no la mueve. Solo
// cuando el vídeo es lo que se ve; en el lector, en otra página o sobre
// Netflix hace lo mismo que toast().
let LINE_TOAST_T = null;
function lineToast(msg, cls = "ok") {
  if (EMBED || VIEW !== "player" || PAGE !== "biblioteca") { toast(msg, cls); return; }
  const t = $("line-toast");
  clearTimeout(LINE_TOAST_T);
  // esconder y volver a enseñar reinicia la entrada si ya había uno pintado
  t.hidden = true;
  t.textContent = msg; t.className = cls; t.hidden = false;
  LINE_TOAST_T = setTimeout(() => (t.hidden = true), 1600);
}
function hideLineToast() {
  clearTimeout(LINE_TOAST_T);
  $("line-toast").hidden = true;
}

let SESSION = null, SEGS = [], CARD = null, PAD = { b: 0, a: 0 };
let STATUS = {};              // lemma -> learning|known|ignored|tracking (ausente = desconocida)
let CUR = -1;
let DUAL = false, AUTOPAUSE = false, HIDE_CA = false, HIDE_ES = false;
let OFFSET = 0;               // desfase subtítulo↔media (s); + = subs más tarde
let CONDENSED = false;        // saltar huecos sin diálogo al reproducir
let POP = null, HOVER = null;
// Transcripción en marcha de la sesión abierta ({sid, jid, rev}) o null.
// SEG_GEN sube cada vez que cambia la lista de líneas: lo que se pidió con
// la lista anterior (traducciones) se descarta al llegar.
let LIVE = null, SEG_GEN = 0;
let PINNED = false, RESUME = false, HOVER_TIMER = null, CLOSE_TIMER = null;
const ES_CACHE = {};
const LOOKUP_CACHE = {};
let SETTINGS = null, KEY2ACTION = {}, CAPTURING = null, RECS = [];
const DEFAULT_KEYMAP = { prev: "a", next: "d", replay: "s", mine: "q",
  subs: "w", browser: "g", copy: "c", dual: "e", autopause: "p",
  fullscreen: "f", recommended: "r" };
const SPEEDS = [1, 1.25, 1.5, 0.75];
let SPEED_IX = 0;
// PAGE: la página a la vista. VIEW: la sesión abierta (list si no hay, player en
// Biblioteca, reader en Lector). ORIGIN: la página desde la que se abrió, a la
// que vuelve la flecha. SB: la barra lateral, con las reglas de nav.js (LMNav.sidebarStep).
let PAGE = "biblioteca", VIEW = "list", ORIGIN = "biblioteca";
let SB = { pref: "shown", auto: false, overlay: false };
// en el Mac cambian el atajo de la barra (⌃⌘S) y el de asbplayer (⌃⇧F)
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");

// ---------- estado de Anki (al pie de la barra lateral) ----------
// El punto sigue a data-state (up, down o squatted); la cola pendiente va
// debajo, solo mientras Anki no está.
async function refreshAnki() {
  const s = await api("/api/anki/status");
  const b = $("anki-badge");
  // hasta que le llega la primera tarjeta no «no responde»: aún no se ha conectado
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
  if (s.model) $("asb-model").textContent = s.model;   // en asbplayer se elige este
  refreshDegraded();
}

// Avisar de lo que va roto. Sin esto, alguien con el traductor caído ve las
// tarjetas sin traducción y asume que la app es así — y nadie reporta lo que
// cree normal.
let DEG_HIDDEN = false;
async function refreshDegraded() {
  if (DEG_HIDDEN) return;
  const h = await api("/api/health").catch(() => null);
  const list = h?.degraded || [];
  const box = $("degraded");
  box.hidden = !list.length;
  if (!list.length) return;
  $("degraded-msg").textContent = list.length === 1
    ? list[0] : t("deg.several", list.length);
  box.title = list.join("\n");
}
// Importar el vocabulario que ya sabes desde otra herramienta. Sin esto, quien
// viene de Migaku con 8000 palabras ve su primer vídeo rojo entero.
// Probar el bucle sin buscar contenido ni esperar a Whisper.
async function startSample(b) {
  if (GUIDE.st && !langReady() && !GUIDE.busy) { openGuide("lang"); return; }
  b.disabled = true;
  toast(t("sample.building"), "ok");
  const r = await api("/api/sessions/sample", { method: "POST",
    body: JSON.stringify({ title: t("sample.title", activeLangName()) }) }).catch(() => null);
  b.disabled = false;
  if (!r || r.error) { toast(errMsg(r, t("sample.err")), "err"); return; }
  await loadSessions();
  openSession(r.session_id, { start: 0.1 });      // en la primera línea, para que ya haya palabras
}

// En el ejemplo, una sola indicación cada vez: qué hacer y, con la primera
// tarjeta, dónde está. `r` es lo que contestó el servidor al hacerla.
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

// .apkg: tarjetas sin AnkiConnect (también para AnkiDroid y AnkiMobile).
// Se pregunta antes cuántas hay: una descarga vacía o un 404 no se ven.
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

$("degraded-hide").onclick = () => { DEG_HIDDEN = true; $("degraded").hidden = true; };
$("degraded-report").onclick = async () => {
  const h = await api("/api/health").catch(() => null);
  const what = (h?.degraded || []).join("; ");
  const r = await api("/api/diagnostics?extra=" + encodeURIComponent(what));
  if (r?.issue_url) window.open(r.issue_url, "_blank", "noopener");
};
// en verde lleva a Ajustes → Anki; sin conectar todavía, a su paso de la guía;
// si no, al diálogo del puerto
$("anki-badge").onclick = () => {
  if ($("anki-badge").dataset.state === "up") {
    showPage("ajustes", { push: true, section: "anki" });
    sbStep("choose");                   // está en la barra: elegirlo la cierra si va encima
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
// incrustada no: la ventana de LinguaMiner ya vacía la cola
if (!EMBED) setInterval(async () => {
  await api("/api/anki/flush", { method: "POST" }).catch(() => {});
  refreshAnki();
}, 15000);

// estilo Migaku: los estados siguen tu progreso real en Anki (intervalo >= 21d -> conocida)
async function syncStatuses() {
  const r = await api("/api/anki/sync-statuses", { method: "POST" }).catch(() => null);
  if (r && r.synced > 0 && SESSION) {
    const s = await api("/api/sessions/" + SESSION.id);
    STATUS = s.word_statuses || {};
    renderSegs(); renderOverlay(); updateComp();
    toast(t("ts.synced", r.synced));
  }
}
// cada 10 min y al volver a la ventana: pedir cardsInfo de TODAS las tarjetas
// cada minuto era un martilleo innecesario a Anki (y peor con invitados).
setInterval(syncStatuses, 600000);
window.addEventListener("focus", () => syncStatuses());

// ---------- biblioteca ----------
const SRC_LABEL = () => ({ whisper: "Whisper", srt: "SRT", youtube_subs: t("src.yt"), youtube_auto: t("src.yt_auto"), none: t("src.none"), sample: t("src.sample"), "asbplayer-disney": "asbplayer", "-": "—" });

// badge de origen (arriba a la izquierda de la miniatura)
function sourceBadge(s) {
  const p = (s.page_url || "").toLowerCase();
  if (s.source_type === "stream" && p.includes("youtube")) return { t: "YouTube", c: "yt" };
  if (s.source_type === "stream" && (p.includes("3cat") || p.includes("ccma"))) return { t: "3cat", c: "tv" };
  if (s.source_type === "stream") return { t: t("lib.stream"), c: "st" };
  if (s.source_type === "youtube") return { t: "YouTube", c: "yt" };
  if (s.source_type === "url") return { t: t("lib.link"), c: "st" };
  if (s.source_type === "text") return { t: t("lib.book"), c: "txt" };
  if (s.source_type === "asbplayer")
    return { t: s.srt_source === "asbplayer-disney" ? "Disney+" : "Netflix", c: "tv" };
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
        <span class="src-badge src-${sourceBadge(s).c}">${sourceBadge(s).t}</span>
        <button class="scard-del" title="${esc(t("lib.delete"))}" aria-label="${esc(t("lib.delete"))}"><svg class="ic"><use href="#i-trash"/></svg></button>
        ${s.duration_secs ? `<span class="dur">${s.source_type === "text"
            ? t("lib.sentences", Math.round(s.duration_secs))
            : fmtTime(s.duration_secs)}</span>` : ""}
        ${s.resume_pos && s.duration_secs ? `<span class="resume-bar" style="width:${Math.min(100, s.resume_pos / s.duration_secs * 100).toFixed(1)}%"></span>` : ""}
      </div>
      <div class="scard-body">
        <div class="scard-title" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="scard-sub">${[
          s.comp_pct !== null && s.comp_pct !== undefined ? t("pill.known", s.comp_pct) : "",
          s.new_words ? t("pill.new", s.new_words) : "",
          SRC_LABEL()[s.srt_source] ?? s.srt_source,
        ].filter(Boolean).join(", ")}</div>
      </div>
    </article>`).join("");
  for (const card of box.children) {
    card.onclick = () => openSession(card.dataset.id);
    const del = card.querySelector(".scard-del");
    del.onclick = (e) => {
      e.stopPropagation();                 // no abrir la sesión al borrar
      deleteSession(card.dataset.id, card.querySelector(".scard-title").textContent);
    };
  }
}

async function loadSessions() {
  const all = await api("/api/sessions");
  renderBooks(all.filter((s) => s.source_type === "text"));      // en Lector
  const list = all.filter((s) => s.source_type !== "text");
  renderSessionCards($("session-list"), list);
  const episodes = list.filter((s) => s.source_type === "asbplayer");   // también en Netflix
  renderSessionCards($("nf-episodes"), episodes);
  $("nf-episodes-sec").hidden = episodes.length === 0;
  $("library-empty").hidden = list.length > 0;
  syncSampleCta();
  $("lib-search-sec").hidden = all.length === 0;        // busca también en los libros
  refreshOnboarding();
}

// el ejemplo solo tiene sentido con la biblioteca vacía, y solo donde hay
// frases validadas para ese idioma. Al arrancar, las sesiones y los ajustes
// llegan en cualquier orden: se decide cada vez que llega uno de los dos
// (si solo se miraba con las sesiones, el botón no salía en el primer arranque)
function syncSampleCta() {
  // sin su idioma descargado, las palabras del ejemplo saldrían sin significado
  $("sample-cta").hidden = !($("library-empty").hidden === false && SETTINGS?.has_sample
    && (!GUIDE.st || langReady()));
  syncLibraryPrimary();
}

// Un solo botón relleno en la biblioteca, por prioridad: el ejemplo, la
// descarga del primer arranque y, si no hay ninguno de los dos, «Abrir archivo».
function syncLibraryPrimary() {
  const sampleShown = !$("sample-cta").hidden;
  const dlShown = !$("onboarding").hidden && !$("onb-download").hidden;
  // «Probar con un ejemplo» queda siempre relleno: solo se ve cuando es la acción principal
  $("onb-download").classList.toggle("primary", !sampleShown);
  const resumeShown = !$("onb-resume").hidden && !langReady();
  $("onb-resume-do").classList.toggle("primary", resumeShown);
  $("open-file").classList.toggle("primary", !sampleShown && !dlShown && !resumeShown);
}

async function deleteSession(sid, title) {
  if (!confirm(t("lib.delete_confirm", title))) return;
  const r = await api("/api/sessions/" + sid, { method: "DELETE" }).catch(() => null);
  if (r && r.ok) { toast(t("lib.deleted")); loadSessions(); }
  else toast(t("lib.delete_err"), "err");
}

// ---------- búsqueda en subtítulos ----------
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
    $("session-list").hidden = false;
    return;
  }
  const r = await api("/api/search?q=" + encodeURIComponent(q)).catch(() => null);
  const results = (r && r.results) || [];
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
        <div class="search-gt">${sourceBadge(g).t} · ${esc(g.title)}</div>
        ${g.hits.map((h) => `
          <button class="search-hit" data-sid="${g.session_id}" data-seg="${h.index}" data-start="${h.start}">
            <span class="search-ts">${fmtTime(h.start)}</span>
            <span class="search-tx">${esc(h.text).replace(re, "<mark>$1</mark>")}</span>
          </button>`).join("")}
      </div>`).join("");
  for (const b of box.querySelectorAll(".search-hit"))
    b.onclick = () => openSession(b.dataset.sid, { seg: +b.dataset.seg, start: +b.dataset.start });
}

// ---------- asistente de primer arranque ----------
// se resuelve al pintar, no al cargar: si fuera un objeto fijo se quedaría en
// el idioma que hubiera activo al arrancar
const onbLabel = (k) => [t("onb." + k), t("onb." + k + "_hint")];
const ONB_ORDER = ["ffmpeg", "translator", "dictionary", "forms", "spacy", "anki", "tts", "espeak"];
const ONB_OPTIONAL = new Set(["espeak", "tts"]);
let ONB_DISMISSED = false;
async function refreshOnboarding() {
  const s = await api("/api/setup-status").catch(() => null);
  if (!s) { syncLibraryPrimary(); return; }
  if (s.job && s.job !== GUIDE.job) followSetup(s.job);   // la página se recargó a media descarga
  const guided = await syncGuide(s);      // la primera vez, un paso por pantalla
  // A quien ya usa la app solo se le dice lo que falta para que funcione: el
  // idioma o ffmpeg. Que Anki esté cerrado ya lo dice la barra.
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

// Cerró la guía a medias, o se fue a poner su vídeo: por dónde volver.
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
  if (res) toast(t("ts.dl_done"), "ok");
  refreshAnki();                          // la franja de fallos, sin lo que ya está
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
  if (res) openSession(res.session_id);
};

$("yt-btn").onclick = async () => {
  const url = $("yt-url").value.trim();
  if (!url) return;
  const { job_id } = await api("/api/sessions/youtube", { method: "POST", body: JSON.stringify({ url }) });
  const res = await pollJob(job_id, t("job.yt"));
  if (res) openSession(res.session_id);
};

$("url-btn").onclick = async () => {
  const url = $("yt-url").value.trim();
  if (!url) return;
  const r = await api("/api/sessions/stream", { method: "POST", body: JSON.stringify({ url }) });
  if (r.error) { showProgress(1, errMsg(r), true); return; }
  const res = await pollJob(r.job_id, t("job.resolving"));
  if (res) openSession(res.session_id);
};

// ---------- jobs (progreso global, visible también en la home) ----------
function showProgress(v, msg, isError = false) {
  const pill = $("progress-pill");
  pill.hidden = false;
  pill.classList.toggle("err", isError);
  $("gp-bar").hidden = isError;
  $("gp-bar").value = v || 0;
  $("gp-msg").textContent = msg || "";
  $("gp-close").hidden = !isError;   // solo se puede cerrar en estado de error
}
function hideProgress() {
  $("progress-pill").hidden = true;
  $("progress-pill").classList.remove("err");
}
$("gp-close").onclick = hideProgress;

// El servidor manda clave + argumentos además del texto. Traducir aquí es lo
// único que hace que la barra hable tu idioma: `j.message` viene siempre en
// castellano, y es lo que se miraba durante los minutos de una transcripción.
// Sin clave (un error con el texto de la excepción) se enseña el texto tal cual.
// Igual que jobMsg, para las respuestas de error: el servidor manda
// error_key + error_args además del texto castellano. Sin clave (un fallo
// interno) se enseña el texto, que es mejor que nada.
function errMsg(r, porDefecto = "") {
  if (!r) return porDefecto;
  if (r.error_key) return t(r.error_key, ...(r.error_args || []));
  return r.error || porDefecto;
}

function jobMsg(j, label) {
  if (j.key) return t(j.key, ...(j.args || []));
  return j.message || label;
}

// Tiempo restante a partir del ritmo real de esta máquina, no de una cifra
// fija: un portátil viejo y un Mac nuevo difieren varias veces. Solo para
// tareas de avance regular (transcribir); las descargas por fases saltan.
function etaText(start, p) {
  if (!start || p - start.p < 0.01) return "";
  const rate = (p - start.p) / (Date.now() - start.t);      // fracción por ms
  const min = Math.round((1 - p) / rate / 60000);
  return " · " + (min < 1 ? t("job.eta_short") : t("job.eta", min));
}

async function pollJob(jid, label, { eta = false, onTick = null } = {}) {
  showProgress(0, label);
  let start = null;
  while (true) {
    const j = await api("/api/jobs/" + jid).catch(() => null);
    if (!j || j.error) {                 // server reiniciado: el job ya no existe
      showProgress(1, t("job.lost"), true);
      return null;
    }
    const p = j.progress || 0;
    // el ritmo se mide desde que hay avance real (tras cargar el modelo)
    if (eta && !start && p >= 0.03) start = { p, t: Date.now() };
    showProgress(p, jobMsg(j, label) + (eta ? etaText(start, p) : ""));
    // onTick puede devolver false para dejar de seguir (otra sesión abierta)
    if (onTick && onTick(j) === false) return null;
    if (j.status === "done") { hideProgress(); return j.result; }
    if (j.status === "error") {
      // error persistente en la píldora (no un toast que se esfuma)
      showProgress(1, jobMsg(j, t("job.failed")), true);
      return null;
    }
    await new Promise((r) => setTimeout(r, 800));
  }
}

// subida con porcentaje real (fetch no expone progreso de subida)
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

// ---------- sesión ----------
let PENDING_SEEK = 0;                    // reanudar / saltar desde búsqueda
// La ventana de la palabra vive dentro del reproductor para verse con el vídeo en
// pantalla completa (fuera del elemento a pantalla completa no se pinta nada). Pero en
// el lector el reproductor está oculto, y ella con él: se «abría» con 0×0 píxeles. Se
// muda al lector y vuelve.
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

// ---------- el editor de tarjeta ----------
// Vive en la columna (#side-panel). Flota solo donde la columna no se pinta: en el
// lector (no tiene) y en pantalla completa (real o falsa: solo se pinta #video-col).
let CARD_SAVE = null;       // { mode, shown }: lo que había antes de abrirlo en la columna
function cardHost() {
  if (FLOAT_READER) return $("reader");
  if (document.fullscreenElement || $("video-col").classList.contains("fake-fs")) return $("video-col");
  return $("side-panel");
}
const cardHome = () => $("card-panel").parentNode === $("side-panel");   // cerrado o abierto
const cardInColumn = () => !$("card-panel").hidden && cardHome();
// Pone el editor abierto en su sitio. Se llama al abrirlo y en cada cambio de
// anfitrión (sesión de texto, pantalla completa dentro o fuera): idempotente.
function placeCard() {
  const card = $("card-panel");
  if (card.hidden) return;
  const host = cardHost();
  if (card.parentNode !== host) host.append(card);
  if (host === $("side-panel")) {
    const entering = !CARD_SAVE;        // entra en la columna ahora (abrir, o volver de pantalla completa)
    if (entering) CARD_SAVE = { mode: PANEL_MODE === "card" ? PANEL_TAB : PANEL_MODE, shown: columnShown() };
    showColumn();
    setPanelMode("card");
    if (entering) cardToTop();          // solo al entrar: repetido, no mueve a quien escribe más abajo
  } else if (CARD_SAVE) {
    restoreColumn();                    // flota: la columna vuelve a como estaba
  }
}
// #side-panel tiene scroll-behavior: smooth; el editor debe salir ya arriba, no deslizándose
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
  const was = !card.hidden;             // «‹+» / «+›» lo reabren con él ya abierto
  card.hidden = false;
  HOVER_MUTE = { x: PTR.x, y: PTR.y };     // la línea se corre: la palabra que quede debajo no se abre sola
  placeCard();
  if (was) return;
  // bajo 760 px la columna va debajo del vídeo: traer la columna a la vista (no la
  // tarjeta, más alta que ella: desplazaría la columna hasta el final del editor)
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
// la columna del editor nunca se queda sin pintar con él abierto
function keepCardPainted() {
  if (cardInColumn() && !columnShown()) showColumn();
}

// ---------- transcripción mientras se mira ----------
// MINING cuenta cuántas vistas previas / minados hay en vuelo: mientras tanto
// la lista de líneas no puede cambiar (el índice ya se mandó, el panel aún no existe).
let MINING = 0;
const popupsOpen = () => MINING > 0 || !$("word-pop").hidden || !$("card-panel").hidden;

// Sigue el trabajo de transcripción de la sesión abierta y, cada vez que se
// guarda un trozo (rev), recoloca las líneas sin tocar el vídeo.
async function followLive(sid, jid, label) {
  if (LIVE && LIVE.jid === jid && LIVE.sid === sid) return;   // ya se sigue
  const me = LIVE = { sid, jid, rev: 0, dirty: false, busy: false };
  if (!SEGS.length) renderSegs();                // «las primeras líneas llegan…»
  const res = await pollJob(jid, label, { eta: true, onTick: (j) => {
    if (LIVE !== me || SESSION?.id !== sid) return false;
    if (j.rev !== undefined && j.rev !== me.rev) { me.rev = j.rev; me.dirty = true; }
    // con el popup o el editor abiertos se espera a la siguiente vuelta
    if (me.dirty && !me.busy && !popupsOpen()) {
      me.dirty = false; me.busy = true;          // un rev nuevo durante la recarga la repite
      refreshTranscript().then((ok) => { if (!ok) me.dirty = true; })
        .catch(() => { me.dirty = true; })
        .finally(() => { me.busy = false; });
    }
  } });
  if (LIVE !== me) { if (!LIVE) hideProgress(); return res; }
  // fin (o error: lo guardado hasta ahí también se ve): última recarga
  for (let n = 0; n < 5 && LIVE === me && SESSION?.id === sid; n++) {
    while (popupsOpen() || me.busy) await new Promise((r) => setTimeout(r, 300));
    if (LIVE !== me || SESSION?.id !== sid) break;
    if (await refreshTranscript()) break;       // false: se abrió un popup en medio
  }
  if (LIVE === me) { LIVE = null; if (!SEGS.length) renderSegs(); }
  return res;
}

// Relee la sesión y cambia las líneas por las nuevas. Recoloca la activa por
// su inicio (llegan líneas de antes y los números se corren). No toca el vídeo.
async function refreshTranscript() {
  const sid = SESSION?.id;
  if (!sid) return false;
  const gen = SEG_GEN;
  const s = await api("/api/sessions/" + sid).catch(() => null);
  if (!s || s.error || SESSION?.id !== sid) return false;
  if (SEG_GEN !== gen) return false;            // se reabrió la sesión (p. ej. un .srt propio): no pisarla
  if (popupsOpen()) return false;               // se abrió mientras se leía
  clearTimeout(HOVER_TIMER);                    // un hover pendiente apuntaría a otra línea
  const map = SegMap.remap(SEGS, s.transcript);
  const cur = CUR >= 0 ? map(CUR) : -1;
  if (HOVER) { const h = map(HOVER.segIndex); HOVER = h < 0 ? null : { ...HOVER, segIndex: h }; }
  if (s.srt_source !== SESSION.srt_source) setOffset(0);   // otra fuente de tiempos
  for (const f of ["transcript", "srt_source", "model_size", "whisper_done", "live_job"])
    SESSION[f] = s[f];
  SEGS = s.transcript; CUR = cur; SEG_GEN++;
  for (const k in ES_CACHE) delete ES_CACHE[k];
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  const base = SETTINGS?.base_language_effective || "es";
  SEGS.forEach((seg, i) => {
    if (seg.text_es && (seg.es_b || "es") === base) ES_CACHE[i] = seg.text_es;
  });
  renderSegs(); renderSeekMarks(); updateComp(); renderOverlay();
  scrollBrowserTo(CUR);
  return true;
}

// opts.reload: volver a pintar la sesión abierta sin cambiar de página ni
// tocar el historial (un cambio en Ajustes, unos subtítulos propios).
// opts.fromHistory: la abre Atrás o Adelante, que ya tienen su entrada.
async function openSession(sid, opts = {}) {
  const s = await api("/api/sessions/" + sid);
  // Atrás puede llevar a una sesión ya borrada
  if (!s || s.error) { toast(errMsg(s), "err"); return; }
  if (s.id !== SESSION?.id) closeCard();   // otra sesión: su tarjeta ya no vale (la misma, recargada, la conserva)
  SESSION = s; SEGS = s.transcript; STATUS = s.word_statuses || {};
  CUR = -1; POP = null; HOVER = null; PINNED = false; $("word-pop").hidden = true;
  if (!opts.reload) HIDE_CA = false;       // otro vídeo empieza con la línea a la vista
  LIVE = null; SEG_GEN++;               // el seguimiento de otra sesión (o esta) se corta
  setOffset(0);                         // el desfase es por sesión
  // a dónde saltar al cargar: línea buscada > reanudar donde se dejó > inicio
  PENDING_SEEK = 0;
  if (opts.start != null && !isNaN(opts.start)) {
    // por el inicio: si llegó una ventana tras la búsqueda, el número ya no vale
    const hit = SEGS.find((g) => Math.abs(g.start - opts.start) <= 0.001);
    PENDING_SEEK = hit ? hit.start : opts.start;
  } else if (opts.seg != null && SEGS[opts.seg]) PENDING_SEEK = SEGS[opts.seg].start;
  else {
    const rp = s.resume_pos || 0;
    if (rp > 5 && rp < (s.duration_secs || 0) - 15) PENDING_SEEK = rp;
  }
  for (const k in ES_CACHE) delete ES_CACHE[k];
  for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
  // solo sirve el cache de traducción del idioma base activo (es histórico si
  // no está marcado); otra base lo re-traduce bajo demanda
  const base = SETTINGS?.base_language_effective || "es";
  SEGS.forEach((seg, i) => {
    if (seg.text_es && (seg.es_b || "es") === base) ES_CACHE[i] = seg.text_es;
  });
  // las sesiones de texto no tienen vídeo: van al lector, no al reproductor.
  // Netflix (asbplayer) tampoco: el vídeo está en Chrome, aquí los subtítulos.
  // Salvo incrustada sobre Netflix: ahí el reproductor maneja ese vídeo.
  const lector = !EMBED && (s.source_type === "text" || s.source_type === "asbplayer");
  placeFloaters(lector);
  if (lector) {
    stopPlayback();                     // veníamos de un vídeo: apagarlo
    // cada página enseña lo suyo: Lector, el libro; Biblioteca, su lista
    $("home").hidden = false; $("player").hidden = true;
    $("books").hidden = true; $("reader").hidden = false;
    READ_ONE = -1;                      // cada libro empieza en modo página
    $("reader-mode").classList.remove("on");
    $("reader-say").hidden = true;
    $("reader-auto").hidden = false;
    $("reader-auto-cb").checked = !!SETTINGS?.reader_mark_known;
    $("reader-nf").hidden = !isNF();
    READ_PAGE = Math.floor((s.resume_pos || 0) / READ_PER_PAGE);
    if (opts.seg != null) READ_PAGE = Math.floor(opts.seg / READ_PER_PAGE);
    renderReader();
    enterSession("reader", opts);
    return;
  }
  $("home").hidden = true; $("player").hidden = false;
  $("books").hidden = false; $("reader").hidden = true;
  // antes de pedir el vídeo, como hasta ahora: el reproductor sale enseguida,
  // y si se cambia de página mientras carga, la entrada ya está en su sitio
  enterSession("player", opts);
  STALLS = [];
  if (EMBED) {
    PENDING_SEEK = 0;                   // Netflix ya reanuda solo: no se le mueve
  } else if (s.source_type === "stream") {
    await loadStreamUrl(sid, 0);        // URL fresca (las de yt-dlp caducan)
  } else {
    $("quality-btn").hidden = true;
    await setVideoSrc(s.media_url, s.is_hls);   // enlace directo (mp4 o HLS)
  }
  // preferencias por defecto de la configuración
  setDual(SETTINGS?.dual_default ?? DUAL);
  setAutopause(SETTINGS?.autopause_default ?? AUTOPAUSE);
  if (!EMBED) {                         // la velocidad de Netflix no se toca
    const sp = SETTINGS?.speed_default ?? 1;
    $("video").playbackRate = sp;
    SPEED_IX = Math.max(0, SPEEDS.indexOf(sp));
    $("speed-btn").textContent = sp + "×";
  }
  if (!EMBED && !SEGS.length) showColumn();   // la oferta de transcribir tiene que verse, también con la ventana estrecha
  renderSegs();
  renderOverlay();
  renderSeekMarks();
  updateComp();
  sampleTip();
  syncStatuses();
  // transcripción en marcha (volver a la sesión, recargar la página): engancharse
  if (s.live_job) followLive(sid, s.live_job, t("job.tr_start"));
}

// marcadores de subtítulo en la barra (estilo Language Reactor)
function renderSeekMarks() {
  const el = $("seek-marks");
  const dur = SESSION?.duration_secs || 0;
  if (!SEGS.length || dur <= 0) { el.innerHTML = ""; return; }
  // muestrear hasta ~400 marcas para no saturar el DOM en videos largos
  const step = Math.ceil(SEGS.length / 400);
  let html = "";
  for (let i = 0; i < SEGS.length; i += step) {
    const left = Math.min(100, (SEGS[i].start / dur) * 100);
    html += `<i style="left:${left.toFixed(3)}%"></i>`;
  }
  el.innerHTML = html;
}
// ---------- streaming (URL fresca + calidad + auto-bajada) ----------
let STREAM_HEIGHTS = [], STREAM_H = 0, STALLS = [];

// Reproducir HLS (.m3u8) en cualquier plataforma: Safari/WKWebView lo hace
// nativo; Chrome/Firefox/Android necesitan hls.js (se carga solo si hace falta,
// vendido en /vendor para funcionar offline y bajo la CSP de la PWA).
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
// Chrome (desde ~v141) y WebView2 —la ventana de la app en Windows— contestan
// «maybe» a application/vnd.apple.mpegurl, pero su HLS nativo no reproduce
// todos los manifiestos: el de DW da MEDIA_ERR_SRC_NOT_SUPPORTED y el vídeo se
// queda en 0:00 sin decir nada. El nativo solo es fiable en Safari/WKWebView.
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
  V.src = url;                            // nativo (Safari/WKWebView) o fallback
}

// Salir del reproductor sin esto dejaba el vídeo sonando de fondo y, en HLS,
// a hls.js descargando segmentos indefinidamente. Hay dos salidas (volver a la
// biblioteca y abrir un libro), así que el apagado va en un solo sitio.
function stopPlayback() {
  try { V.pause(); } catch (e) {}
  if (HLS) { HLS.destroy(); HLS = null; }
  V.removeAttribute("src");
  try { V.load(); } catch (e) {}        // suelta el búfer y corta la descarga
}

async function loadStreamUrl(sid, height) {
  showProgress(0.5, t("ts.loading_video"));
  const r = await api(`/api/sessions/${sid}/stream-url?height=${height || 0}`);
  hideProgress();
  if (r.error) { showProgress(1, errMsg(r), true); return; }
  const at = V.currentTime || 0, playing = !V.paused;
  STREAM_HEIGHTS = r.is_hls ? [] : (r.heights || []);   // HLS: ABR automático
  STREAM_H = r.height || 0;
  await setVideoSrc(r.url, r.is_hls);
  if (height) {   // cambio de calidad: preservar el punto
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

// auto-bajada: si se atasca repetidamente, baja un escalón de calidad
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

// Cerrar el vídeo o el libro y volver a la página de la que se abrió: «‹» y Atrás.
// Cada vista apaga lo suyo, como hacían sus dos botones de volver.
function closeSession({ fromHistory = false } = {}) {
  closeCard();                          // también en el lector: ya no se pintaría
  releaseFocus([$("player"), $("reader")]);
  if (VIEW === "player") {
    saveResume(true);                   // recordar dónde lo dejamos (antes de soltar el src)
    LIVE = null;                        // deja de seguir la transcripción (sigue en el servidor)
    stopPlayback();
    if (document.fullscreenElement) document.exitFullscreen();
    $("quality-menu").hidden = true; closeMoreMenu();
    setFakeFs(false);
    $("player").hidden = true;
    $("word-pop").hidden = true;
    hideLineToast();
    $("comp").hidden = true; $("rec-chip").hidden = true;
    $("lib-search").value = ""; $("search-results").hidden = true;
    $("session-list").hidden = false;   // volver a la biblioteca limpia
  } else if (VIEW === "reader") {
    $("reader").hidden = true;
    if (RD_AUDIO) { RD_AUDIO.pause(); RD_AUDIO = null; }
  }
  $("home").hidden = false; $("books").hidden = false;
  // sin sesión: el historial y lo que repinta (Ajustes, Anki) ya no la ven.
  // El hover pendiente (180 ms) abriría la ventana de una sesión cerrada.
  clearTimeout(HOVER_TIMER);
  SESSION = null;
  setView("list");
  sbStep("closeSession");
  if (!fromHistory) { showPage(ORIGIN); pushEntry(ORIGIN); }
  loadSessions();
}

$("transcribe-btn").onclick = async () => {
  const btn = $("transcribe-btn");
  if (btn.disabled) return;                 // ya hay una transcripción en curso
  btn.disabled = true;
  try {
    const model = $("model-select").value;
    // los modelos grandes tardan horas en CPU: que nadie lo descubra a mitad
    if (!model.includes("small") && !confirm(t("tr.slow_confirm"))) return;
    // empieza donde está el vídeo: Whisper trabaja en el reloj del medio, sin desfase
    const start = Math.max(0, V.currentTime || 0);
    const r = await api(`/api/sessions/${SESSION.id}/transcribe`,
      { method: "POST", body: JSON.stringify({ model, start }) });
    if (r.error) { toast(errMsg(r), "err"); return; }
    if (r.already_running) toast(t("tr.already"));
    if (LIVE && LIVE.jid === r.job_id) return;     // ya se sigue: sin otro bucle
    await followLive(SESSION.id, r.job_id, t("job.tr_start"));
  } finally { btn.disabled = false; }
};

// ---------- el menú «Más» ----------
// el puntero: mientras HOVER_MUTE esté puesto, pasar sobre una palabra no abre su tarjeta
let HOVER_MUTE = null;
const PTR = { x: 0, y: 0 };
document.addEventListener("mousemove", (e) => {
  PTR.x = e.clientX; PTR.y = e.clientY;
  if (HOVER_MUTE && (e.clientX !== HOVER_MUTE.x || e.clientY !== HOVER_MUTE.y)) HOVER_MUTE = null;
}, true);
const menuItems = () => [...$("more-menu").querySelectorAll("button:not([hidden]):not(:disabled)")]
  .filter((b) => !b.closest("[hidden]"));
function openMoreMenu() {
  $("retranscribe-btn").disabled = !!(LIVE && LIVE.sid === SESSION?.id);   // ya se está transcribiendo
  $("retranscribe-btn").querySelector("span").textContent =
    t(SEGS.length ? "pl.retranscribe" : "pl.transcribe") + (SEGS.length ? "" : "…");
  // abre hacia arriba: con el vídeo pequeño no cabe entero y se desplaza por dentro
  const top = inFullscreen() ? 0 : $("titlebar").getBoundingClientRect().bottom;
  $("more-menu").style.maxHeight =
    Math.max(120, $("more-btn").getBoundingClientRect().top - top - 14) + "px";
  $("more-menu").hidden = false;
  $("more-btn").setAttribute("aria-expanded", "true");
  menuItems()[0]?.focus();
}
function closeMoreMenu() {
  if ($("more-menu").hidden) return;
  HOVER_MUTE = { x: PTR.x, y: PTR.y };     // al irse el menú, la palabra de debajo no se abre sola
  const hadFocus = $("more-menu").contains(document.activeElement);
  $("more-menu").hidden = true;
  $("more-btn").setAttribute("aria-expanded", "false");
  if (hadFocus) $("more-btn").focus();
  wakeControls();                         // en pantalla completa vuelve a contar el tiempo para esconderlos
}
$("more-btn").onclick = () => ($("more-menu").hidden ? openMoreMenu() : closeMoreMenu());
// un clic fuera lo cierra; elegir una acción también (los interruptores y los ajustes no)
document.addEventListener("click", (e) => {
  if ($("more-menu").hidden || e.target.closest("#more-wrap")) return;
  closeMoreMenu();
});
$("more-menu").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || b.getAttribute("role") === "menuitemcheckbox" || b.hasAttribute("data-keep")) return;
  if (b.closest("#quality-menu") || b.getAttribute("role") === "menuitem") closeMoreMenu();
});
// flechas dentro del menú: mueven el foco y no llegan a las teclas del reproductor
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
$("attach-btn").onclick = () => $("subs-input").click();   // el selector de archivos pide un gesto: aquí mismo
$("retranscribe-btn").onclick = () => {
  if (LIVE && LIVE.sid === SESSION?.id) return;            // ya hay una en marcha: no se ofrece otra
  if (cardInColumn()) return;                              // la columna es del editor
  leaveFullscreen();                                       // la columna no se pinta en pantalla completa
  REDO = true;
  showColumn();
  setPanelMode("empty"); renderEmpty();
  $("model-select").focus();
};
$("redo-cancel").onclick = () => setPanelMode(PANEL_TAB);

$("subs-input").addEventListener("cancel", (e) => e.target.blur());
$("subs-input").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.blur();                      // con el foco aquí las teclas del reproductor no responden
  if (!f) return;
  const fd = new FormData();
  fd.append("file", f);
  const sid = SESSION.id;
  const r = await fetch(`/api/sessions/${sid}/subtitles`, { method: "POST", body: fd }).then((x) => x.json());
  if (r.error) { toast(errMsg(r), "err"); return; }
  toast(t("ts.subs_loaded", r.segments), "ok");
  if (SESSION?.id === sid) {
    LIVE = null; hideProgress();        // la transcripción en marcha se para: ganan tus subtítulos
    openSession(SESSION.id, { reload: true });
  }
};

// nombre del idioma de estudio en el de la interfaz («francés»)
function activeLangName() {
  const lc = SETTINGS?.language || "ca";
  const ln = t("lang." + lc);
  if (ln !== "lang." + lc) return ln;
  return (SETTINGS?.languages || []).find((l) => l.code === lc)?.name || lc;  // sin clave i18n → nombre del perfil
}

// tras marcar palabras en masa, el vídeo o libro abierto se repinta con los estados nuevos
async function refreshStatuses() {
  if (!SESSION) return;
  const s = await api("/api/sessions/" + SESSION.id);
  STATUS = s.word_statuses || {};
  renderSegs(); renderOverlay(); updateComp();
}

// sembrar vocabulario desde un mazo de Anki que ya estudias
async function loadSeedDecks() {
  const sel = $("seed-deck");
  try {
    const r = await api("/api/anki/decks");
    const decks = r.decks || [];
    // sin mazos (Anki cerrado) se esconde solo la parte de Anki: el nivel por
    // frecuencia y la lista de palabras funcionan sin él
    $("seed-anki").hidden = !decks.length;
    $("seed-note").hidden = !decks.length;
    const prev = sel.value;  // el mazo elegido sobrevive a la reconstrucción
    sel.innerHTML = decks.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
    if (decks.includes(prev)) sel.value = prev;
    // sin Anki no se escribe nada; con mazos, el estado es del botón de importar
    if (!decks.length) $("seed-status").textContent = "";
  } catch { $("seed-anki").hidden = true; $("seed-status").textContent = ""; $("seed-note").hidden = true; }
}
// Tu nivel: cuántas palabras conoces y cuántas aprendes, con una barra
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
  // sin palabras (instalación nueva) los dos tramos miden 0 %, nunca NaN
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
    // sin tarjetas estudiadas, o sin un campo en el idioma: no se marcó nada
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

// fuentes públicas del idioma de estudio: descubrir contenido sin saberse URLs
const SRC_ICON = { tv: "i-captions", pod: "i-wave", archive: "i-folder" };
function renderSources() {
  const list = SETTINGS?.sources || [];
  $("sources-sec").hidden = !list.length;
  if (!list.length) return;
  $("sources-list").innerHTML = list.map((s) => `
    <a class="src-card" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">
      <svg class="ic"><use href="#${SRC_ICON[s.kind] || "i-globe"}"/></svg>
      <span class="src-name">${esc(s.name)}</span>
      <span class="src-note dim">${esc((UILANG === "en" && s.note_en) || s.note || "")}</span>
    </a>`).join("");
}

// audio condensado: solo el diálogo, en un mp3 para escucha pasiva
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
    const a = document.createElement("a");     // descarga directa
    a.href = res.file; a.download = res.name;
    document.body.appendChild(a); a.click(); a.remove();
  } catch { toast(t("cond.err"), "err"); }
  finally { btn.disabled = false; }
};

// ---------- estados de palabra ----------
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

// Comprensión estilo Migaku: de las palabras del contenido (sin las
// ignoradas), cuántas conoces, cuántas estás aprendiendo («seguimiento»
// cuenta aquí) y cuántas son nuevas; newCount = lemas nuevos distintos.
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
        else learning++;                     // learning y tracking
      }
  return { total, known, learning, unknown, newCount: newLemmas.size };
}

// ¿el contenido está a tu nivel? Escala de LinguaMiner (dic-2026): solo
// cuentan como conocidas las palabras marcadas o minadas, así que lo que se
// entiende de verdad es más; por eso no es la de 95–98 % de la investigación.
function compLevel(pct) {
  return pct >= 90 ? "easy" : pct >= 75 ? "fit" : pct >= 60 ? "hard" : "vhard";
}

// el medidor de comprensión: lo pinta igual en la barra de título (#comp) y
// sobre Netflix (#nf-bar). Las cifras de siempre: % conocido y palabras nuevas.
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
  // «conoces el 0 %» en su primer minuto no le dice nada a nadie
  if (SESSION?.srt_source === "sample") $("comp").hidden = true;
  if (!s.total) return;
  updateRecs();
  if (!$("side-panel").hidden && PANEL_TAB === "words") renderWords();
}

// la barra de arriba sobre Netflix (ver nfBarHover en embed.js)
function renderNfBar(s) {
  const bar = $("nf-bar");
  if (!bar) return;
  renderComp(bar, s);
  if (!s.total) return;
  if (NFB_WANT) bar.classList.add("show");   // el ratón ya estaba arriba
}

// ---------- toggles ----------
$("dual-btn").onclick = () => setDual(!DUAL);
$("autopause-btn").onclick = () => setAutopause(!AUTOPAUSE);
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

// W esconde la línea y ⇧W la traducción. Está pegada a A, S y D: sin decir
// nada, pulsarla sin querer parecía que los subtítulos habían desaparecido.
function toggleHidden(es) {
  if (es && !DUAL) return;
  if (es) { HIDE_ES = !HIDE_ES; $("overlay-es").hidden = HIDE_ES; }
  else { HIDE_CA = !HIDE_CA; renderOverlay(); }
  const key = (SETTINGS?.keymap?.subs || "w").toUpperCase();
  if (es ? HIDE_ES : HIDE_CA) lineToast(t(es ? "ts.subs_es_hidden" : "ts.subs_hidden", key));
  else hideLineToast();
}
// ↑ y ↓ con el ratón en la columna, o recién usada la lista de palabras, la
// desplazan: subir por ella escondía los subtítulos
function arrowsScrollList(e) {
  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return false;
  const p = $("side-panel");
  return p.matches(":hover") || (PANEL_MODE === "words" && p.contains(document.activeElement));
}

function setDual(v) {
  DUAL = v;
  if (v) HIDE_ES = false;                // pedirla es querer verla
  $("dual-btn").classList.toggle("on", v);
  $("dual-btn").setAttribute("aria-checked", v);
  $("overlay-es").hidden = !v || HIDE_ES;
  if (v) fillDual(CUR);
}
function setAutopause(v) {
  AUTOPAUSE = v;
  $("autopause-btn").classList.toggle("on", v);
  $("autopause-btn").setAttribute("aria-checked", v);
}
function setCondensed(v) {
  CONDENSED = v;
  $("condensed-btn").classList.toggle("on", v);
  $("condensed-btn").setAttribute("aria-checked", v);
  if (v) lineToast(t("ts.condensed_on"));
}
function setOffset(v) {
  OFFSET = Math.round(v * 10) / 10;      // pasos de 0.1 s
  $("offset-val").textContent = (OFFSET > 0 ? "+" : "") + OFFSET.toFixed(1) + "s";
  $("offset-ctl").classList.toggle("on", OFFSET !== 0);
}
function bumpOffset(d) { setOffset(OFFSET + d); }
// desde 1100 px la columna se ve siempre y G la esconde; por debajo sale
// escondida y G (o el editor) le pone #stage.col-open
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
  if (cardInColumn()) return;           // con el editor abierto la columna es suya
  if (EMBED || WIDE.matches) $("side-panel").hidden = !$("side-panel").hidden;
  else $("stage").classList.toggle("col-open");
  syncBrowserBtn();
  if (columnShown()) scrollBrowserTo(CUR);
}
// cada tamaño esconde la columna a su manera: al cruzar los 1100 px se pasa de una
// a otra, y lo que se escondió con G en ancho se recuerda para cuando vuelva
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
if (EMBED) $("side-panel").hidden = true;        // la capa de Netflix la abre con G
syncBrowserBtn();
function toggleFullscreen() {
  if (EMBED) { embedPost({ type: "cmd", op: "fullscreen" }); return; }   // la de Netflix
  const col = $("video-col");
  if (document.fullscreenElement) { document.exitFullscreen(); return; }
  if (col.classList.contains("fake-fs")) { setFakeFs(false); return; }
  const p = col.requestFullscreen ? col.requestFullscreen() : Promise.reject();
  Promise.resolve(p).catch(() => setFakeFs(true));
}
// lo que se abre fuera del vídeo (la columna, los atajos) no se ve en pantalla completa
const inFullscreen = () => !!document.fullscreenElement || $("video-col").classList.contains("fake-fs");
function leaveFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  if ($("video-col").classList.contains("fake-fs")) setFakeFs(false);
}
// la pantalla completa falsa (clase en #video-col): el editor abierto cambia de anfitrión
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
// etiqueta amigable de un lema para mostrar: contracciones Apertium
// («de+el» → «del») y homógrafos numerados del diccionario («nit1» → «nit»)
const CONTR_LABEL = { "de+el": "del", "de+els": "dels", "a+el": "al",
                      "a+els": "als", "per+el": "pel", "per+els": "pels" };
function lemmaLabel(l) {
  return CONTR_LABEL[l] || String(l || "").replace(/(\D)\d+$/, "$1");
}

// transcripciones antiguas sin «ws»: reconstruirlo localizando cada token en
// el texto original (así «dels» no se muestra partido en «d els»)
function reconstructWs(seg) {
  if (seg._ws !== undefined) return seg._ws;
  const txt = seg.text || "";
  let cur = 0;
  for (const t of seg.tokens) {
    const idx = txt.indexOf(t.t, cur);
    if (idx < 0) return (seg._ws = false);        // no mapea → join legado
    cur = idx + t.t.length;
    t.ws = /\s/.test(txt[cur] || "") ? " " : "";
  }
  return (seg._ws = true);
}

function tokenHtml(seg) {
  if (!(seg.tokens && seg.tokens.length)) return esc(seg.text);
  const hasWs = seg.tokens[0].ws !== undefined || reconstructWs(seg);
  // recomendación estilo Migaku a nivel de PALABRA: si la frase tiene 1 o 2
  // palabras nuevas, esas palabras objetivo se marcan (verde=i+1, azul=i+2)
  const tier = segRecTier(seg);
  let prevJoined = false;                    // el token anterior va pegado a este
  return seg.tokens.map((t, k) => {
    // nsr/nsl: sin padding en la juntura, para que «d»+«els» se lea «dels»
    const joined = hasWs && t.ws === "" && k < seg.tokens.length - 1;
    const st = t.is_word ? stOf(t.lemma) : "";
    // solo se resalta la palabra recomendable (frecuente + no nombre propio)
    const rec = (tier && isRecWord(t)) ? " rec-w" + tier : "";
    const cls = (joined ? " nsr" : "") + (prevJoined ? " nsl" : "") + rec;
    const html = t.is_word
      ? `<span class="t st-${st}${cls}" data-l="${esc(t.lemma)}">${esc(t.t)}</span>`
      : `<span>${esc(t.t)}</span>`;
    prevJoined = joined;
    // «ws» = espaciado original; sin él, espacio antes de cada palabra (legado)
    if (hasWs) return html + (t.ws ? " " : "");
    return (k > 0 && t.is_word ? " " : "") + html;
  }).join("");
}

function bindTokenEvents(container, segIndex) {
  // una palabra de la línea en pantalla (no de la lista ni del lector): su
  // popup deja esa línea fija mientras el vídeo está en pausa
  const onLine = container.id === "overlay-ca";
  for (const tok of container.querySelectorAll(".t")) {
    tok.onclick = (ev) => {
      ev.stopPropagation();
      clearTimeout(HOVER_TIMER);       // el hover pendiente no debe pisar este popup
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
    // Arrastrar de una palabra a otra no dispara el click de ninguna: el
    // navegador lo manda al ancestro común, este contenedor. Sin esto,
    // marcar una frase entera no abría nada. stopPropagation: el click del
    // documento cerraría el popup recién abierto.
    const s = window.getSelection();
    const sel = s.toString().trim();
    if (!sel || !container.contains(s.anchorNode)) return;
    ev.stopPropagation();
    // Al arrastrar, el ratón acaba de entrar en la última palabra y su hover
    // (180 ms) sigue pendiente: sin cancelarlo, sustituía el popup de la
    // frase por el de esa palabra sola.
    clearTimeout(HOVER_TIMER);
    const first = s.anchorNode.parentElement?.closest(".t") || container.querySelector(".t");
    if (first) openPopup(segIndex, sel, first, true, onLine);
  };
}

function scheduleClose() {
  clearTimeout(CLOSE_TIMER);
  CLOSE_TIMER = setTimeout(() => { if (!PINNED) closePopup(); }, 250);
}

// la columna sin líneas: la oferta de transcribir, o la espera si esta sesión se está transcribiendo
function renderEmpty() {
  const live = !!(LIVE && LIVE.sid === SESSION?.id);
  // sin duración Whisper no va por ventanas: no llega nada hasta el final
  const wait = live ? ((SESSION?.duration_secs || 0) > 0 ? "pl.live_wait" : "job.tr_start") : "";
  // «Volver a transcribir…»: con líneas ya hechas, la misma oferta avisa de que las nuevas las sustituyen
  const redo = REDO && !live && SEGS.length > 0;
  $("empty-title").hidden = $("empty-hint").hidden = live || redo;
  $("redo-title").hidden = $("redo-hint").hidden = $("redo-cancel").hidden = !redo;
  $("model-select").hidden = $("transcribe-btn").hidden = live;
  $("empty-wait").hidden = !live;
  $("empty-wait").textContent = live ? t(wait) : "";
}

function renderSegs() {
  const el = $("subs");
  if (!SEGS.length) {
    el.innerHTML = "";
    setPanelMode("empty");
    renderEmpty();
    return;
  }
  if (PANEL_MODE === "empty") setPanelMode(PANEL_TAB);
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
  // Con una sesión de texto no hay subtítulo que pintar: lo que hay que
  // repintar es la página. Se delega aquí y no en cada sitio que llama,
  // porque son tres y era fácil olvidarse de uno.
  if (!$("reader").hidden) { renderReader(); reanchorPopup(); return; }
  const ca = $("overlay-ca");
  if (CUR < 0 || !SEGS[CUR]) { ca.innerHTML = ""; $("overlay-es").textContent = ""; return; }
  const long = SEGS[CUR].text.length > 140;
  ca.classList.toggle("longtext", long);
  $("overlay-es").classList.toggle("longtext", long);
  ca.style.display = HIDE_CA ? "none" : "";
  ca.innerHTML = tokenHtml(SEGS[CUR]);   // el resaltado va por palabra (ver tokenHtml)
  bindTokenEvents(ca, CUR);
  // el popup abierto sigue a su palabra tras el re-render (su span murió)
  reanchorPopup();
  if (DUAL && !HIDE_ES) fillDual(CUR);
}

async function fillDual(i) {
  const es = $("overlay-es");
  // closeSession() ya soltó la sesión, pero aún llega el timeupdate que
  // dispara V.load() en stopPlayback(): sin sesión no hay nada que traducir
  if (!SESSION) return;
  if (i < 0 || !SEGS[i]) { es.textContent = ""; return; }
  const gen = SEG_GEN;
  // el inicio acompaña al índice: si la lista cambia por el camino, el servidor
  // traduce la línea que se pidió y no la que ahora ocupa ese número
  const tr = (k) => api(`/api/sessions/${SESSION.id}/segments/${k}/translate?start=${SEGS[k].start}`,
    { method: "POST" });
  if (ES_CACHE[i] === undefined) {
    ES_CACHE[i] = "";
    const r = await tr(i);
    if (gen !== SEG_GEN) return;        // la lista cambió: respuesta de otra lista
    ES_CACHE[i] = r.text_es || "";
    if (!SESSION) return;               // se cerró mientras traducía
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
  // con el editor o «Palabras» en la columna, las líneas no se ven: no se toca el desplazamiento
  if (panel.hidden || PANEL_MODE !== "subs" || i < 0) return;
  const row = $("seg-" + i);
  if (!row) return;
  panel.scrollTop = row.offsetTop - panel.clientHeight / 2 + row.offsetHeight / 2;
}

// ---------- video ----------
// incrustada sobre Netflix, el «vídeo» es el de Netflix (ver embed.js)
const V = EMBED ? new RemoteVideo() : $("video");
V.addEventListener("click", () => { V.paused ? V.play() : V.pause(); });
V.addEventListener("play", () => { $("play-btn").classList.add("alt"); RESUME = false; });
V.addEventListener("pause", () => { $("play-btn").classList.remove("alt"); });

// controles auto-ocultables (estilo reproductor): visibles con el ratón o en
// pausa; se desvanecen tras 2.6 s reproduciendo, y al salir del video.
let CTL_TIMER = null;
// altura real de la barra (cambia con flex-wrap) → var CSS para que el
// subtítulo suba por encima de los controles cuando están visibles
function syncCtlH() {
  $("video-wrap").style.setProperty("--ctl-h", ($("controls").offsetHeight + 10) + "px");
}
function wakeControls() {
  syncCtlH();
  $("video-wrap").classList.remove("hide-ctl");
  clearTimeout(CTL_TIMER);
  if (!V.paused)
    CTL_TIMER = setTimeout(() => {
      if (!$("more-menu").hidden) return;        // con el menú abierto no se esconden
      $("video-wrap").classList.add("hide-ctl");
    }, 2600);
}
// en pantalla completa los controles flotan encima pero ya no están dentro de #video-wrap
for (const id of ["video-wrap", "controls"]) {
  $(id).addEventListener("mousemove", wakeControls);
  $(id).addEventListener("touchstart", wakeControls, { passive: true });
}
window.addEventListener("resize", syncCtlH);
// al abrir el popup se pausa el video → aparecen los controles → el subtítulo
// sube (lift): re-pegar el popup a la palabra cuando la transición termina
$("overlay-sub").addEventListener("transitionend", (e) => {
  if (e.propertyName === "bottom" && POP && POP.anchor) positionPopup(POP.anchor);
});
for (const id of ["video-wrap", "controls"]) {
  $(id).addEventListener("mouseleave", (e) => {
    // pasar del vídeo a los controles (o al revés) no los esconde
    if (e.relatedTarget?.closest?.("#video-wrap, #controls")) return;
    if (!V.paused && $("more-menu").hidden) { clearTimeout(CTL_TIMER); $("video-wrap").classList.add("hide-ctl"); }
  });
}
V.addEventListener("play", wakeControls);
V.addEventListener("pause", wakeControls);
V.addEventListener("seeked", wakeControls);   // saltos con A/D también los muestran
// Con una transcripción en marcha, un salto avisa al servidor: el siguiente
// trozo empieza ahí. Como mucho un aviso cada 2 s (el último salto no se pierde).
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

// reanudar / saltar: aplicar el punto pendiente cuando el video ya tiene duración
V.addEventListener("loadedmetadata", () => {
  if (PENDING_SEEK > 0) {
    const target = PENDING_SEEK; PENDING_SEEK = 0;
    V.currentTime = target;
    setCur(SegMap.at(SEGS, target - OFFSET, -1));
    if (target > 5) toast(t("ts.resumed", fmtTime(target)));
  }
});

// guardar la posición para reanudar (limitado a 1 vez / 5 s, y en pausa/salir)
let LAST_SAVE = 0;
function saveResume(force) {
  if (EMBED || !SESSION || !V.duration || V.currentTime < 1) return;   // Netflix lleva la suya
  const now = Date.now();
  if (!force && now - LAST_SAVE < 5000) return;
  LAST_SAVE = now;
  const body = JSON.stringify({ pos: V.currentTime });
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
  if (i === CUR) return;
  CUR = i;
  document.querySelectorAll(".seg.active").forEach((d) => d.classList.remove("active"));
  if (i >= 0) $("seg-" + i)?.classList.add("active");
  scrollBrowserTo(i);
  renderOverlay();
}

function gotoSeg(i) {
  if (!SEGS.length) return;
  const j = Math.min(SEGS.length - 1, Math.max(0, i));
  V.currentTime = SEGS[j].start + OFFSET + 0.01;
  // actualizar CUR ya: si no, el timeupdate con auto-pausa cree que nos
  // "escapamos" del segmento viejo y rebota al final de este.
  setCur(j);
  V.play();
}
// En huecos entre subtítulos CUR = -1: navegar por tiempo, nunca al segmento 0.
function nextSeg() {
  if (!SEGS.length) return;
  const i = SegMap.next(SEGS, V.currentTime - OFFSET, CUR);
  if (i >= 0) { gotoSeg(i); return; }
  // en la última, repetirla parecía que la tecla fallaba
  lineToast(t(LIVE && LIVE.sid === SESSION?.id ? "ts.more_lines_soon" : "ts.last_line"));
}
function prevSeg() {
  if (!SEGS.length) return;
  if (CUR >= 0) { gotoSeg(CUR - 1); return; }
  const t = V.currentTime - OFFSET;
  for (let i = SEGS.length - 1; i >= 0; i--)
    if (SEGS[i].end < t) { gotoSeg(i); return; }
  gotoSeg(0);
}
function replaySeg() {
  if (CUR < 0) return;
  V.currentTime = SEGS[CUR].start + OFFSET + 0.01;
  V.play();
}

let seeking = false;
$("seek").oninput = () => { seeking = true; };
$("seek").onchange = () => {
  V.currentTime = ($("seek").value / 1000) * (V.duration || 0);
  seeking = false;
  // actualizar CUR ya: si no, la auto-pausa cree que "escapamos" del segmento
  // antiguo y devuelve la reproducción al punto de partida.
  setCur(SegMap.at(SEGS, V.currentTime - OFFSET, -1));
};

// Auto-pausa sin rebote: al reanudar aparcados en el final del segmento (ahí
// nos deja la auto-pausa), soltamos CUR para que el guard no vuelva a pausar
// y la reproducción siga hasta el final de la SIGUIENTE frase.
V.addEventListener("play", () => {
  if (CUR >= 0 && SEGS[CUR] && (V.currentTime - OFFSET) >= SEGS[CUR].end - 0.05)
    setCur(-1);
});

V.addEventListener("timeupdate", () => {
  const t = V.currentTime;
  if (!seeking && V.duration) $("seek").value = Math.round((t / V.duration) * 1000);
  $("time-cur").textContent = fmtTime(t);
  const te = t - OFFSET;                 // tiempo en el reloj de los subtítulos
  let i = SegMap.at(SEGS, te, CUR);
  // mientras asbplayer graba una línea (la reproduce), nada de auto-pausa
  if (AUTOPAUSE && !NF_CAPTURING && !V.paused && CUR >= 0 && i !== CUR) {
    V.pause();
    V.currentTime = Math.max(SEGS[CUR].end + OFFSET - 0.02, SEGS[CUR].start + OFFSET);
    return;
  }
  // condensado: en un hueco sin diálogo, saltar al inicio del próximo segmento
  // (con la transcripción en marcha lo sin transcribir aún no es silencio)
  if (CONDENSED && SEGS.length && !(LIVE && LIVE.sid === SESSION?.id) &&
      !NF_CAPTURING && !V.paused && !AUTOPAUSE && i < 0) {
    const nxt = SEGS.find((s) => s.start > te);
    if (nxt) { V.currentTime = nxt.start + OFFSET; }
    else if (te > SEGS[SEGS.length - 1].end) { V.pause(); }
  }
  // Con el popup de una palabra de la línea abierto y el vídeo en pausa, la
  // línea se queda. El hover pausa 180 ms después de entrar en la palabra (y
  // sobre Netflix la pausa viaja por mensajes): si en ese rato la línea
  // terminaba, quedaba el popup solo (prueba real en Netflix, dic-2026).
  if (V.paused && POP?.hold && !$("word-pop").hidden) i = POP.segIndex;
  setCur(i);
});

// ---------- popup de palabra ----------
function markStatusButtons(st) {
  for (const b of $("wp-status").querySelectorAll("button")) {
    b.classList.toggle("on", b.dataset.st === st);
    b.setAttribute("aria-pressed", b.dataset.st === st ? "true" : "false");
  }
}

async function openPopup(segIndex, selection, anchorEl, pin, onLine = false) {
  if (pin && POP && !$("word-pop").hidden &&
      POP.selection === selection && POP.segIndex === segIndex) {
    // la abrió el ratón al pasar: el clic la deja fija. Otro clic la cierra
    if (PINNED) { closePopup(); return; }
    PINNED = true; RESUME = false; clearTimeout(CLOSE_TIMER);
    return;
  }
  if (!V.paused) { V.pause(); RESUME = !pin; }
  PINNED = !!pin;
  // de dónde viene la palabra: el span ancla muere al repintar y se busca su
  // equivalente en ese mismo sitio (refindAnchor)
  const from = anchorEl.closest("#overlay-ca") ? "overlay"
    : anchorEl.closest("#reader-page") ? "reader" : "segs";
  POP = { segIndex, selection, anchor: anchorEl, hold: onLine, from,
          lemma: (anchorEl.dataset?.l || selection).toLowerCase() };
  // la línea de la palabra ya se había ido (el hover llegó en su final):
  // vuelve, y el popup se re-ancla a su palabra (refindAnchor)
  if (onLine && CUR !== segIndex) setCur(segIndex);
  $("wp-body").scrollTop = 0;             // otra palabra empieza por arriba
  $("wp-word").textContent = selection;
  $("wp-ipa").textContent = "";
  $("wp-meta").textContent = "…";
  $("wp-say").hidden = true;
  $("wp-senses").innerHTML = "";
  $("wp-userdefs").hidden = true;
  $("wp-more").hidden = true;
  $("wp-examples").innerHTML = "";
  $("wp-gloss").hidden = true; $("wp-gloss").innerHTML = "";
  $("wp-def").hidden = true; $("wp-def").textContent = "";
  $("wp-sentence-es").textContent = "";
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
    if (gen !== SEG_GEN) return;        // la lista cambió: ese número ya es otra línea
    // con un diccionario a medio bajar, la próxima vez habrá más que enseñar
    if (!r.pending) LOOKUP_CACHE[key] = r;
    // la línea doble enseña la misma traducción que la ventana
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
  if (POP.anchor) positionPopup(POP.anchor);   // recolocar con la altura final
}

function zipfLevel(z) { return z >= 5.5 ? 5 : z >= 5 ? 4 : z >= 4.3 ? 3 : z >= 3.3 ? 2 : 1; }

// La categoría en palabras y en el idioma de la interfaz. spaCy (NOUN…),
// Apertium (n, vblex…) y WikDict (noun, verb…) dicen lo mismo con nombres
// distintos; puntuación,
// símbolos y etiquetas que no están aquí no se enseñan.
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
// «argot», «verlan»…: de dónde sale una acepción que no es la de siempre
const slangLabel = (s) => (s.label ? t("slang." + s.label) : "");
const posLabel = (pos) => (POS_KEY.has(pos) ? t("pos." + POS_KEY.get(pos)) : "");
// «common» / «medium» / «rare» de nlp.freq_badge. Lo que llega del campo Freq
// de una nota de asbplayer puede ser cualquier cosa: eso va tal cual.
const freqLabel = (f) => (["common", "medium", "rare"].includes(f) ? t("freq." + f) : f);

// «plural de clau, sustantivo femenino, frecuente»: de qué palabra es la forma
// («der Handschuh», «anfangen»), su categoría y si sale mucho
function whatIsIt(r, pos) {
  const head = r.headword || lemmaLabel(r.lemma), g = r.grammar || {};
  const name = ["NOUN", "ADJ"].includes(r.pos);
  // «die Kugel (pl. Kugeln)» es la propia «Kugel», con su artículo y su plural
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
  // Las acepciones, numeradas: pulsar una crea la tarjeta con esa traducción.
  // Sin acepciones valen las glosas (el alemán no tiene otra cosa) o la
  // traducción suelta, que es todo lo que hay con una base que no es español.
  const gl = (r.glosses || []).slice(0, 4).map((g) => ({ es: g.es, pos: "" }));
  const x = r.expression;                    // «faire semblant»: fingir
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
  // lo demás va plegado
  // la definición original del argot: la traducción es automática
  const orig = [...(x ? [x] : []), ...r.senses.slice(0, 5)].filter((s) => s.en && s.en !== s.es);
  $("wp-gloss").hidden = !((r.senses.length && gl.length) || orig.length);
  $("wp-gloss").innerHTML = gl.map((g) => `<div class="wp-gl">${esc(g.es)}</div>`).join("")
    + orig.map((s) => `<div class="wp-gl">${esc(s.en)} <small class="dim">${esc(slangLabel(s))}</small></div>`).join("");
  $("wp-dict").hidden = !(SETTINGS?.online_enabled);
  // conjugación: solo verbos y solo con diccionario de formas (catalán)
  $("wp-conj-btn").hidden = !(r.pos === "VERB" && (SETTINGS?.language ?? "ca") === "ca");
  syncWpMore();
  renderExamples(r);
}

// «Más sobre esta palabra» solo sale si dentro hay algo
function syncWpMore() {
  $("wp-more").hidden = ["wp-gloss", "wp-dict", "wp-conj-btn"].every((i) => $(i).hidden)
    && !$("wp-examples").innerHTML;
}
// al desplegarlo la ventana crece: hacia el lado contrario de la palabra
$("wp-more").addEventListener("toggle", () => { if (POP?.anchor) positionPopup(POP.anchor); });

async function openConj(lemma) {
  if (!lemma) return;
  // estudiar la conjugación: el vídeo se queda quieto y el popup no se
  // auto-cierra por detrás (si no, al salir el ratón se reanudaba el vídeo).
  V.pause(); RESUME = false;
  PINNED = true; clearTimeout(CLOSE_TIMER);
  $("conj-title").textContent = t("conj.btn") + " — " + lemma;
  $("conj-body").innerHTML = '<p class="dim">…</p>';
  $("conj-view").hidden = false;
  const table = await api("/api/conjugation?lemma=" + encodeURIComponent(lemma));
  $("conj-body").innerHTML = renderConjTable(table);
}

function renderConjTable(t) {
  if (!t || !t.moods || !t.moods.length)
    return '<p class="dim">— sense conjugació disponible —</p>';
  const nf = t.nonfinite || {};
  const nfHtml = ["Infinitiu", "Gerundi", "Participi"].filter((k) => nf[k])
    .map((k) => `${k}: <b>${nf[k]}</b>`).join(" · ");
  const head = `<tr><th></th>${t.pronouns.map((p) => `<th>${p}</th>`).join("")}</tr>`;
  const body = t.moods.map((m) =>
    `<tr class="conj-mrow"><td colspan="7">${m.mood}</td></tr>` +
    m.tenses.map((te) => `<tr><td class="conj-t">${te.tense}</td>${te.forms.map((f) => `<td>${f || "—"}</td>`).join("")}</tr>`).join("")
  ).join("");
  return (nfHtml ? `<p class="conj-nf">${nfHtml}</p>` : "") +
    `<div class="conj-scroll"><table class="conj-tbl">${head}${body}</table></div>`;
}
$("wp-conj-btn").onclick = () => openConj(POP?.lemma);
function closeConj() { $("conj-view").hidden = true; closePopup(); }
$("conj-close").onclick = closeConj;
$("conj-view").onclick = (e) => { if (e.target === $("conj-view")) closeConj(); };

// frases del propio contenido donde aparece el mismo lema (carga perezosa)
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

// si el overlay se re-renderizó (cambio de estado, sync…), el span ancla
// muere: se relocaliza el token equivalente en el DOM nuevo
function refindAnchor() {
  if (!POP) return null;
  // se busca solo en el sitio de origen: la misma palabra de la misma frase
  // aparece también en otros (subtítulo, transcripción) y no debe saltar
  const where = POP.from === "reader" ? `#reader-page .rd-s[data-i="${POP.segIndex}"] .t`
    : POP.from === "segs" ? `#seg-${POP.segIndex} .t`
    : POP.segIndex === CUR ? "#overlay-ca .t"
    : null;                                        // otra frase: no re-pegar
  if (!where) return null;
  return [...document.querySelectorAll(where)]
    .find((e) => e.textContent === POP.selection && onScreen(e)) || null;
}
// Una palabra que sigue en la página pero no se ve (panel cerrado, pestaña
// oculta) mide cero, y la ventana se iba a la esquina de arriba a la
// izquierda (8, 12): para colocarla solo vale una palabra que se vea.
function onScreen(el) {
  return !!el && el.isConnected && el.getClientRects().length > 0;
}

// tras repintar (cambio de estado, sync…) el popup abierto sigue a su palabra
function reanchorPopup() {
  if (!POP || !POP.anchor || POP.anchor.isConnected) return;
  if (WP.hidden) return;                 // cerrada por el usuario: no reabrir
  positionPopup(POP.anchor);
}

// recuadro de la palabra cuya ventana está abierta (una sola a la vez)
function markPopWord(el) {
  for (const o of document.querySelectorAll(".t.wp-cur")) o.classList.remove("wp-cur");
  if (el) el.classList.add("wp-cur");
}

function positionPopup(anchorEl) {
  if (!onScreen(anchorEl)) {
    anchorEl = refindAnchor();
    if (!anchorEl) return;               // sin ancla: conservar posición actual
    POP.anchor = anchorEl;
  }
  markPopWord(anchorEl);                 // único sitio donde el ancla se asienta
  const pop = $("word-pop");
  const rect = anchorEl.getBoundingClientRect();
  pop.hidden = false;
  // con la palabra dentro del vídeo, la ventana no sale de él; fuera (columna,
  // lista de palabras, lector) los límites son los de la ventana del navegador
  const wrap = $("video-wrap");
  const inVideo = !!wrap && wrap.contains(anchorEl);
  const box = inVideo ? wrap.getBoundingClientRect()
    : { left: 0, top: 0, right: window.innerWidth, bottom: window.innerHeight };
  pop.style.maxWidth = inVideo && box.right - box.left < 345 + 16
    ? (box.right - box.left - 16) + "px" : "";
  const w = pop.offsetWidth || 345, gap = 12;
  const x = Math.min(Math.max(box.left + 8, rect.left + rect.width / 2 - w / 2),
                     box.right - w - 8);
  pop.style.left = Math.round(x) + "px";   // con medio píxel, el borde de los botones se cortaba
  // R30: la ventana no sale de la pantalla ni tapa la barra de título; si el
  // contenido no cabe, se desplaza por dentro. Con la barra a la vista el
  // límite de arriba es su borde inferior; sin ella (Netflix incrustado,
  // pantalla completa falsa o real) son 8 px. Dentro del vídeo, además, los
  // límites son los del vídeo.
  const tb = $("titlebar");
  const tbShown = !EMBED && !document.fullscreenElement &&
    !document.querySelector("#video-col.fake-fs") && tb && tb.offsetParent !== null;
  let topLimit = tbShown ? tb.getBoundingClientRect().bottom + 8 : 8;
  if (inVideo) topLimit = Math.max(topLimit, box.top + 8);
  const bottomLimit = inVideo ? box.bottom - 8 : window.innerHeight - 8;
  // estilo Migaku: nunca tapa la palabra. Con sitio arriba, se ancla por el
  // borde INFERIOR (crece hacia arriba al llegar el contenido async); si no,
  // va debajo anclado por arriba. Así el popup jamás se expande sobre la palabra.
  // Dentro del vídeo se elige el lado con más sitio dentro del vídeo.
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
  // flecha estilo Migaku apuntando a la palabra: horizontal en el centro de la
  // palabra (recortada al ancho del popup), arriba o abajo según el lado.
  const arrow = $("wp-arrow");
  if (arrow) {
    const cx = rect.left + rect.width / 2 - x;      // centro de la palabra rel. al popup
    arrow.style.left = Math.min(Math.max(16, cx), w - 16) + "px";
    arrow.classList.toggle("down", above);          // popup arriba → flecha abajo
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
// seis sitios esconden la ventana sin pasar por closePopup(): al esconderse,
// quitar el recuadro siempre
new MutationObserver(() => { if (WP.hidden) markPopWord(null); })
  .observe(WP, { attributes: true, attributeFilter: ["hidden"] });
WP.onmouseenter = () => clearTimeout(CLOSE_TIMER);
WP.onmouseleave = () => { if (!PINNED) scheduleClose(); };
document.addEventListener("click", (e) => {
  if (!$("word-pop").hidden && !$("word-pop").contains(e.target) && !e.target.classList?.contains("t"))
    closePopup();
});
// En un libro no hay frase grabada: el altavoz dice la palabra (voz Piper o
// espeak), y un segundo icono que hace lo mismo sobra. La fonética sí se queda.
function voiceButtons(r) {
  const book = VIEW === "reader", voice = !!(r.ipa || r.tts), b = $("wp-replay");
  $("wp-say").hidden = book ? !r.ipa : !voice;
  b.hidden = book && !voice;
  b.title = t(book ? "tip.wp_say" : "tip.wp_replay");
  b.setAttribute("aria-label", b.title);
}
// la frase otra vez: la del vídeo o, leyendo un libro, la palabra con la voz de la app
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
// De qué se hace la tarjeta: lo que pulsaste o, si la ventana enseña delante
// una expresión («faire semblant»), la expresión entera y no la palabra suelta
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

// minado en segundo plano: crea + envía a Anki sin panel ni pausa
async function mineQuick(segIndex, selection, paraula_es = "") {
  if (NF_CAPTURING) return;      // la tecla otra vez, con la línea aún grabándose
  const segStart = SEGS[segIndex]?.start, sid = SESSION.id;    // antes de cualquier espera
  // sobre Netflix, asbplayer graba la línea antes: la tarjeta sale con su audio
  if (EMBED && !SEGS[segIndex]?.audio_file) await nfCapture(segIndex);
  lineToast(t("ts.card_making"));
  MINING++;
  let r;
  try {
    r = await api("/api/cards/mine", {
      method: "POST",
      body: JSON.stringify({ session_id: sid, segment_index: segIndex,
        seg_start: segStart, selection, paraula_es, offset: OFFSET }),
    });
  } finally { MINING--; }
  if (r.error) { toast(errMsg(r), "err"); return; }
  if (r.word_status) STATUS[r.lema] = r.word_status;
  renderSegs(); renderOverlay(); updateComp(); refreshAnki();
  if (r.duplicate) lineToast(t("ts.card_dup", r.paraula), "err");
  else lineToast(r.sent_now ? t("ts.card_sent", r.paraula) : t("ts.card_queued", r.paraula),
             r.sent_now ? "ok" : "err");
  if (!r.duplicate) sampleTip(r);
  nfCardToast(r);
}

// ---------- minado ----------
async function mine(segIndex, selection, padB = 0, padA = 0, extra = {}) {
  if (NF_CAPTURING) return;
  const segStart = SEGS[segIndex]?.start, sid = SESSION.id;    // antes de cualquier espera
  // sobre Netflix, asbplayer graba antes la línea (la reproduce una vez, con
  // la capa escondida): el editor se abre ya con su audio y su imagen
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
        seg_start: segStart, selection, pad_before: padB, pad_after: padA, offset: OFFSET }),
    });
  } finally { MINING--; }
  if (p.error) { toast(errMsg(p), "err"); return; }   // p. ej. la línea ya no está: sin editor vacío
  CARD = { ...p, session_id: sid, segment_index: segIndex, seg_start: segStart };
  // el clip animado (WebP) sustituye a la captura estática cuando existe
  CARD.image_file = p.clip_file || p.image_file;
  $("c-paraula").value = p.paraula;
  $("c-paraula-es").value = extra.chosen || p.paraula_es;
  $("c-frase").value = p.frase;
  $("c-frase-es").value = p.frase_es;
  // «‹+» / «+›» rehacen la vista previa: lo que ya escribiste se queda
  if (!padB && !padA) {
    $("c-definicio").value = p.definicio || "";
    $("c-exemples").value = p.exemples || "";
    $("c-notes").value = "";
  }
  $("c-meta").textContent = [p.headword || p.lema, posLabel(p.pos),
    `${freqLabel(p.freq_rank)} (zipf ${p.freq_zipf.toFixed(1)})`, p.font].filter(Boolean).join(" · ");
  $("senses").innerHTML = p.senses.map((s) =>
    `<span class="sense" data-es="${esc(s.es)}">${esc(s.es)} <small>${esc([slangLabel(s), posLabel(s.pos)].filter(Boolean).join(", "))}</small></span>`).join("");
  for (const sp of $("senses").children)
    sp.onclick = () => { $("c-paraula-es").value = sp.dataset.es; };
  // Un src="" deja el icono de imagen rota (y en algún navegador vuelve a
  // pedir la página). Las tarjetas de libro no llevan imagen, así que el
  // elemento se esconde en vez de quedarse vacío.
  const conAudio = !!p.audio_file, conImagen = !!CARD.image_file;
  $("c-audio").hidden = !conAudio;
  $("c-image").hidden = !conImagen;
  if (conAudio) $("c-audio").src = "/media/" + p.audio_file;
  else $("c-audio").removeAttribute("src");
  if (conImagen) $("c-image").src = "/media/" + CARD.image_file;
  else $("c-image").removeAttribute("src");
  openCard();
  if (p.audio_file) $("c-audio").play().catch(() => {});
}

// la línea de la tarjeta se busca por su inicio, no por su número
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
    image_file: CARD.image_file, font: CARD.font,
  };
  const r = await api("/api/cards", { method: "POST", body: JSON.stringify(body) });
  closeCard();
  if (r.word_status) STATUS[CARD.lema] = r.word_status;
  renderSegs();
  if (PANEL_MODE === "subs") scrollBrowserTo(CUR);
  renderOverlay();
  updateComp();
  refreshAnki();
  if (r.duplicate) lineToast(t("ts.card_dup", body.paraula), "err");
  else lineToast(r.sent_now ? t("ts.card_added") : t("ts.card_queue"), r.sent_now ? "ok" : "err");
  if (!r.duplicate) sampleTip(r);
  nfCardToast(r);
}
$("c-send").onclick = sendCard;

// ---------- teclado (mapa Migaku + estados) ----------
// A/← anterior · D/→ siguiente · S/↓ repetir · W/↑ ocultar subs · shift+W ocultar ES ·
// G navegador · C copiar · Q minar · 1-4 estado · E dual · P auto-pausa · F pantalla completa
document.addEventListener("keydown", (e) => {
  // la barra lateral (⌃⌘S, o Ctrl+Mayús+S fuera del Mac), también con el foco
  // en un campo. Incrustada no hay barra: la tecla sigue siendo del reproductor.
  if (!EMBED && LMNav.isSidebarShortcut(e, IS_MAC)) {
    e.preventDefault(); sbStep("toggle"); return;
  }
  // el de archivos no es un campo de escribir: solo Espacio y Enter son suyos
  const typing = e.target.tagName === "INPUT" && (e.target.type !== "file" || e.key === " " || e.key === "Enter");
  if (typing || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT" || e.target.isContentEditable) {
    // la tarjeta a medio hacer se queda en Biblioteca: Enter en un campo de
    // otra página no la manda
    if (e.key === "Enter" && !e.shiftKey && PAGE === LMNav.homeOf(VIEW) && !$("card-panel").hidden) { e.preventDefault(); sendCard(); }
    return;
  }
  if (e.key === "Escape" && !$("more-menu").hidden) {
    closeMoreMenu(); $("more-btn").focus();   // el menú es lo de más arriba
    return;
  }
  if (e.key === "Escape") {
    // las páginas no se cierran con Esc: solo lo que va encima
    closePopup(); closeCard();
    $("help-view").hidden = true; $("conj-view").hidden = true;
    if ($("video-col").classList.contains("fake-fs")) setFakeFs(false);
    sbStep("escape");                   // y la barra, si va encima
    return;
  }
  if (e.key === "?") { e.preventDefault(); toggleHelp(); return; }
  // con el foco en un elemento del menú, Espacio e Intro lo activan (no pausan el vídeo)
  if ((e.key === " " || e.key === "Enter") && e.target.closest?.("#more-menu")) return;
  // las teclas del reproductor y del lector, solo con él a la vista
  const target = LMNav.keysTarget({ page: PAGE, view: VIEW,
    blocked: CAPTURING || !!document.querySelector("dialog[open]") || !$("conj-view").hidden });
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
  // teclas de letra remapeables (configuración) + flechas fijas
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
    // incrustada y con el foco en Netflix, el portapapeles lo escribe esa página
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
  else if (act === "autopause") setAutopause(!AUTOPAUSE);
  else if (act === "fullscreen") toggleFullscreen();
  else if (act === "recommended") nextRec();
  // Cancelar y Crear tarjeta ya responden solos a Enter
  else if (e.key === "Enter" && !$("card-panel").hidden && !e.target.closest?.("#c-cancel, #c-send")) sendCard();
});

// ---------- configuración ----------
// el orden fija cómo se listan en la configuración y en la ayuda; la etiqueta se resuelve
// al pintar (con un objeto fijo se quedaría en el idioma de carga)
const ACTIONS = ["prev", "next", "replay", "mine", "subs", "browser",
                 "copy", "dual", "autopause", "fullscreen", "recommended"];
const actionLabel = (a) => t("act." + a);

function rebuildKeymap() {
  KEY2ACTION = {};
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  for (const [act, key] of Object.entries(km)) KEY2ACTION[key] = act;
}

// las teclas que enseña el menú «Más» son las que tiene puestas el usuario
function syncMenuKeys() {
  const km = SETTINGS?.keymap || DEFAULT_KEYMAP;
  for (const a of ["dual", "autopause", "browser"])
    $(a + "-btn").querySelector("kbd").textContent = (km[a] || "").toUpperCase();
  const mine = (km.mine || "").toUpperCase();
  $("wp-card").querySelector("kbd").textContent = mine;
  $("wp-edit").querySelector("kbd").textContent = mine && "⇧" + mine;
}

function applySettings() {
  document.documentElement.style.setProperty("--sub-scale", SETTINGS.sub_scale);
  setUILang(SETTINGS.ui_lang || "auto");         // "auto" → idioma del navegador
  renderTitlebar();                              // el nombre de la página, en el idioma nuevo
  $("set-ui-lang").value = SETTINGS.ui_lang || "auto";
  $("set-card-layout").value = SETTINGS.card_layout || "reading";
  $("set-card-sentences").value = String(SETTINGS.card_sentences || 1);
  $("set-card-examples").value = String(SETTINGS.card_examples ?? 2);
  // El servidor no ve navigator.languages, así que resuelve "auto" como inglés.
  // En el primer arranque fijamos aquí el valor real: solo quien tenga la
  // interfaz en español traduce a español.
  if (SETTINGS.base_language === "auto") {
    saveSettings({ base_language: detectUILang() === "es" ? "es" : "en" });
  }
  rebuildKeymap();
  syncMenuKeys();
  renderKeyEditor();
  if (USERDICTS) renderUserdicts(USERDICTS);
  $("set-sub-scale").value = Math.round(SETTINGS.sub_scale * 100);
  $("set-sub-val").textContent = Math.round(SETTINGS.sub_scale * 100);
  $("set-dual").checked = SETTINGS.dual_default;
  $("set-autopause").checked = SETTINGS.autopause_default;
  $("set-speed").value = String(SETTINGS.speed_default);
  $("set-ipa").checked = SETTINGS.ipa_enabled;
  $("set-online").checked = SETTINGS.online_enabled;
  $("set-update-notice").checked = SETTINGS.update_notice;
  renderUpdateNotice();
  $("set-audio-trim").checked = SETTINGS.audio_trim;
  $("set-port").value = SETTINGS.anki_port ?? "";
  // puente con asbplayer: siempre 127.0.0.1 (el /ankiconnect solo atiende al equipo anfitrión)
  $("asb-url").textContent = `http://127.0.0.1:${location.port || 80}/ankiconnect`;
  $("asb-ws").textContent = `ws://127.0.0.1:${location.port || 80}/ws`;
  nfState(NF_CONNECTED);
  // idioma: el selector solo aparece cuando hay más de un perfil activable
  const langs = (SETTINGS.languages || []).filter((l) => l.available);
  $("set-lang-section").hidden = langs.length <= 1;
  $("set-language").innerHTML = langs.map((l) =>
    `<option value="${l.code}"${l.code === SETTINGS.language ? " selected" : ""}>${l.name}</option>`).join("");
  // idioma base (traducir a): solo si el idioma de estudio ofrece alternativas
  const bases = SETTINGS.bases || [{ code: "es", name: "Español" }];
  const activeBase = SETTINGS.base_language_effective || "es";
  const baseHidden = bases.length <= 1;
  $("set-base-section").hidden = baseHidden;
  $("set-base-note").hidden = baseHidden;   // la nota va debajo de las filas, no dentro
  $("set-base").innerHTML = bases.map((b) =>
    `<option value="${esc(b.code)}"${b.code === activeBase ? " selected" : ""}>${esc(b.name)}</option>`).join("");
  // nivel de recomendación (zipf mínimo): el valor guardado marca la opción
  const rz = String(SETTINGS.rec_min_zipf ?? 3.5);
  const recSel = $("set-rec-level");
  recSel.value = [...recSel.options].some((o) => o.value === rz) ? rz : "3.5";
  // etiquetas «ES» de la tarjeta y del dual → idioma base activo
  const baseTag = activeBase.toUpperCase();
  $("lbl-word-es").textContent = t("card.word") + " " + baseTag;
  $("lbl-sentence-es").textContent = t("card.sentence") + " " + baseTag;
  $("dual-btn").title = t("dual.title", baseTag);
  // selector de Whisper según el idioma activo (el modelo catalán AINA no
  // debe ofrecerse para transcribir alemán, etc.)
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
  renderSources();                    // fuentes públicas del idioma activo
  syncSampleCta();                    // ¿hay ejemplo en este idioma?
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

// ---------- reportar un problema ----------
// Nada se manda solo: se prepara el texto, se enseña, y abrir GitHub (donde
// hay que pulsar "Submit") lo decide el usuario.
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

// ---------- overlay de ayuda de atajos (tecla ?) ----------
// se resuelve al pintar para que siga al idioma activo
const helpFixed = () => [
  [t("keys.space"), t("hf.space")],
  ["1 – 5", t("hf.states")],
  ["Q / ⇧Q", t("hf.card")],
  ["[  ]", t("hf.sync")],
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
function loadTutorials() {
  renderChapters();
  renderHelp($("tut-keys"));
  $("tut-first").hidden = !SETTINGS?.has_sample;
  $("tut-first-p").textContent = t("tut.first_p", activeLangName());
}
function toggleHelp() {
  const v = $("help-view");
  if (v.hidden) renderHelp();
  v.hidden = !v.hidden;
}
$("help-close").onclick = () => { $("help-view").hidden = true; };
$("help-view").onclick = (e) => { if (e.target === $("help-view")) $("help-view").hidden = true; };

// captura de tecla nueva (fase capture: le gana al handler global)
document.addEventListener("keydown", (e) => {
  if (!CAPTURING) return;
  e.preventDefault(); e.stopPropagation();
  const k = e.key.toLowerCase();
  const act = CAPTURING; CAPTURING = null;
  if (!/^[a-z]$/.test(k)) { toast(t("ts.keys_az"), "err"); renderKeyEditor(); return; }
  saveSettings({ keymap: { [act]: k } });
}, true);

$("set-keys-reset").onclick = () => saveSettings({ keymap: { ...DEFAULT_KEYMAP } });

let USERDICTS = null;                    // los últimos que llegaron, para repintar al cambiar de idioma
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
// ---------- el traductor de macOS ----------
async function refreshMacTranslator() {
  let mac = "";
  try { mac = (await api("/api/translator")).mac; } catch { /* noop */ }
  $("sec-ajustes-mac").hidden = !mac;
  if (mac) $("set-mac-status").textContent = t(mac === "installed" ? "set.mac_on" : "set.mac_get");
}
// ---------- DeepL con la clave de cada uno ----------
function renderDeepl(r) {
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
async function changeDeepl(path, body) {
  $("set-deepl-save").disabled = $("set-deepl-remove").disabled = true;
  try {
    const r = await api(path, { method: "POST", body: JSON.stringify(body) });
    if (r.error) { toast(errMsg(r), "err", null, 6000); return false; }
    $("set-deepl-key").value = "";
    // lo ya consultado se tradujo con el otro traductor
    for (const k in LOOKUP_CACHE) delete LOOKUP_CACHE[k];
    renderDeepl(r);
    return true;
  } catch {
    toast(t("err.deepl_net"), "err");
    return false;
  } finally { $("set-deepl-save").disabled = $("set-deepl-remove").disabled = false; }
}
$("set-deepl-save").onclick = () => {
  const key = $("set-deepl-key").value.trim();
  if (!key) { $("set-deepl-key").focus(); return; }
  toast(t("set.deepl_checking"));
  changeDeepl("/api/deepl", { key }).then((ok) => { if (ok) toast($("set-deepl-status").textContent); });
};
$("set-deepl-key").onkeydown = (e) => { if (e.key === "Enter") $("set-deepl-save").click(); };
$("set-deepl-remove").onclick = () =>
  changeDeepl("/api/deepl/remove", {}).then((ok) => { if (ok) toast(t("set.deepl_removed")); });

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

// Pegar rutas a mano fallaba para media humanidad (los gestores de Linux
// copian file:///…). El selector evita el problema de raíz.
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
  inp.value = "";                       // volver a elegir el mismo archivo
  if (r.error) { toast(errMsg(r), "err"); return; }
  toast(t("ts.dict_done", r.name, r.entries), "ok");
  renderUserdicts(r.dicts || []);
};

async function openSettings() {
  refreshShare();
  refreshUserdicts();
  refreshDeepl(); refreshMacTranslator();
  const st = await api("/api/anki/status");
  // el mazo del idioma activo puede no existir aún en Anki (se crea con la
  // primera tarjeta): si no se añade, el desplegable enseñaba otro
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

// ---------- actualizaciones (solo el equipo anfitrión; invitados: 403) ----------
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
$("update-apply").onclick = async () => {
  $("update-apply").disabled = true;
  $("update-status").textContent = t("set.upd_updating");
  try {
    const r = await api("/api/update/apply", { method: "POST" });
    if (r.error) { $("update-status").textContent = `${t("set.upd_err")}: ${errMsg(r)}`; return; }
    $("update-apply").hidden = true;
    // la instalada con el .exe se cierra, y su instalador la vuelve a abrir
    if (r.closing) { $("update-status").textContent = t("set.upd_closing"); return; }
    // dependencias instaladas por la propia app (Mac/Linux): basta reiniciar
    $("update-status").textContent = r.deps_changed && !r.deps_installed
      ? t("set.upd_done_deps", r.installer) : t("set.upd_done");
  } catch { $("update-status").textContent = t("set.upd_err"); }
  finally { $("update-apply").disabled = false; }
};

// The weekly notice, at the foot of the sidebar
let NEW_VERSION = "";
function renderUpdateNotice() {
  $("update-notice").hidden = !NEW_VERSION;
  $("update-notice").lastElementChild.textContent = NEW_VERSION && t("nav.update", NEW_VERSION);
}
async function refreshUpdateNotice() {
  try { NEW_VERSION = (await api("/api/update/notice")).latest || ""; } catch {}
  renderUpdateNotice();
}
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
$("asb-ws-copy").onclick = () => {
  navigator.clipboard?.writeText($("asb-ws").textContent)
    .then(() => toast(t("ts.link_copied"), "ok"));
};
$("asb-copy").onclick = () => {
  navigator.clipboard?.writeText($("asb-url").textContent)
    .then(() => toast(t("ts.link_copied"), "ok"));
};
$("set-port").onchange = async () => {
  const v = $("set-port").value.trim();
  const r = await api("/api/anki/port", { method: "POST", body: JSON.stringify({ port: v === "" ? null : parseInt(v, 10) }) });
  toast(r.port ? t("ts.anki_port", r.port) : t("ts.anki_none"), r.port ? "ok" : "err");
  refreshAnki();
};
$("set-sub-scale").oninput = () => {
  const v = $("set-sub-scale").value;
  $("set-sub-val").textContent = v;
  document.documentElement.style.setProperty("--sub-scale", v / 100);
};
$("set-sub-scale").onchange = () => saveSettings({ sub_scale: $("set-sub-scale").value / 100 });
$("set-dual").onchange = () => saveSettings({ dual_default: $("set-dual").checked });
$("set-autopause").onchange = () => saveSettings({ autopause_default: $("set-autopause").checked });
$("set-speed").onchange = () => saveSettings({ speed_default: parseFloat($("set-speed").value) });
$("set-ipa").onchange = () => saveSettings({ ipa_enabled: $("set-ipa").checked });
$("set-online").onchange = () => saveSettings({ online_enabled: $("set-online").checked });
$("set-ui-lang").onchange = async () => {
  await saveSettings({ ui_lang: $("set-ui-lang").value });
  refreshAnki(); loadSessions(); refreshOnboarding(); refreshShare();     // lo que no se pinta al entrar en su página
};
$("set-card-layout").onchange = () => saveSettings({ card_layout: $("set-card-layout").value });
$("set-card-sentences").onchange = () => saveSettings({ card_sentences: parseInt($("set-card-sentences").value, 10) });
$("set-card-examples").onchange = () => saveSettings({ card_examples: parseInt($("set-card-examples").value, 10) });
$("set-audio-trim").onchange = () => saveSettings({ audio_trim: $("set-audio-trim").checked });
$("set-language").onchange = async () => {
  await saveSettings({ language: $("set-language").value });
  toast(t("set.lang_changed"));
  loadSessions();
  refreshOnboarding();
};
$("set-base").onchange = async () => {
  await saveSettings({ base_language: $("set-base").value });
  toast(t("set.base_changed"));
  // re-traducir lo visible al nuevo idioma base
  if (SESSION) openSession(SESSION.id, { reload: true });
};
$("set-rec-level").onchange = async () => {
  await saveSettings({ rec_min_zipf: parseFloat($("set-rec-level").value) });
  // re-evaluar las recomendaciones en vivo con el nuevo umbral
  if (SEGS.length) { renderSegs(); renderOverlay(); updateComp(); }
};
$("set-import").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const data = JSON.parse(await f.text());
    const r = await api("/api/words/import", {
      method: "POST",
      body: JSON.stringify({ statuses: data.statuses || data, overwrite: false }),
    });
    if (r.error) { toast(errMsg(r), "err"); return; }
    toast(t("ts.imported", r.imported, r.skipped), "ok");
    if (SESSION) openSession(SESSION.id, { reload: true });
  } catch { toast(t("ts.bad_json"), "err"); }
  e.target.value = "";
};

// ---------- panel de palabras (Language Reactor) ----------
let RANKS = null, RANKS_LANG = "", PANEL_TAB = "subs", PANEL_MODE = "subs", REDO = false;

async function loadRanks() {
  const lang = SETTINGS?.language || "";
  if (!RANKS || RANKS_LANG !== lang) {      // cada idioma tiene los suyos
    RANKS = (await api("/api/vocab/ranks")).ranks || {};
    RANKS_LANG = lang;
  }
  return RANKS;
}

// la columna muestra una sola cosa: las líneas, las palabras, el editor o la oferta de transcribir
function setPanelMode(mode) {
  // con el editor en la columna solo lo cierra closeCard(): un cambio de vista
  // (renderSegs: «empty» sin líneas, PANEL_TAB al llegar) solo corrige a dónde vuelve
  if (mode !== "card" && cardInColumn() && CARD_SAVE) {
    CARD_SAVE.mode = mode;
    if (mode === "subs" || mode === "words") PANEL_TAB = mode;
    return;
  }
  PANEL_MODE = mode;
  if (mode !== "empty") REDO = false;      // la oferta de «Volver a transcribir» se acaba al irte
  if (mode === "subs" || mode === "words") PANEL_TAB = mode;
  $("tab-subs").classList.toggle("on", mode === "subs");
  $("tab-words").classList.toggle("on", mode === "words");
  $("subs").hidden = mode !== "subs";
  $("words-view").hidden = mode !== "words";
  if (cardHome()) $("card-panel").hidden = mode !== "card";   // flotando, no es de la columna
  $("panel-tabs").hidden = mode === "card";                      // el editor se cierra con Cancelar, Esc o creando
  $("subs-empty").hidden = mode !== "empty";
  $("subs-input").tabIndex = mode === "empty" ? 0 : -1;          // sin la oferta, Tab no pasa por un control que no se ve
  if (mode === "words") renderWords();
}
function setPanelTab(t) {
  if (t === "subs" && !SEGS.length) {   // sin líneas no hay qué listar: la oferta (o la espera)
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
  // lemas del video: primera aparición + zipf máximo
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

// ---------- tu nivel, lista a lista ----------
// Como en Language Reactor: se enseñan las palabras y tú dices hasta dónde las
// conoces todas. Las listas son cortas al principio, donde cada una cuenta más.
const LV_ENDS = [100, 200, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000,
  6000, 7000, 8000, 9000, 10000, 11000, 12000, 13000, 14000, 15000];
// Hasta cuántas palabras llega cada nivel, más o menos. Del A1 al B2, Milton y
// Alexiou (2009), con alumnos de inglés; el C1 y el C2, Milton (2022): «algo más
// de 5.000» y «8.000 o 9.000». En francés los mismos niveles piden menos.
const LV_CEFR = [["A1", 1500], ["A2", 2500], ["B1", 3500], ["B2", 5000], ["C1", 8000], ["C2", Infinity]];
const lvCefr = (n) => LV_CEFR.find((l) => n <= l[1])[0];
// words: [lema, cómo se enseña, estado]; at: la lista que se ve (las de antes
// son las que conoces); skip: las que has dicho que no conoces
let LV = { words: [], ends: [], at: 0, skip: new Set() };

const lvFrom = (i) => (i ? LV.ends[i - 1] : 0);
const lvBand = (i) => LV.words.slice(lvFrom(i), LV.ends[i]);
const lvFixed = (w) => w[2] && w[2] !== "known";       // aprendiendo, ignorada…: no se toca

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
  // las listas que ya pasaste otro día no se repiten; lo que en ellas sigue
  // sin marcar es lo que dijiste que no conocías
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
  $("lv-words").scrollTop = top;                       // la lista larga no salta al tocar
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

// la misma ventana desde el panel Palabras y desde Tu nivel
$("vocab-level-btn").onclick = openLevel;
$("set-level-btn").onclick = openLevel;
$("lv-back").onclick = () => levelGo(Math.min(LV.at, LV.ends.length) - 1);
$("lv-next").onclick = () => { levelGo(LV.at + 1); };
$("lv-cancel").onclick = () => $("level-dlg").close();
$("lv-save").onclick = levelSave;

// ---------- lector (sesiones de texto) ----------
// Reutiliza tokenHtml() y bindTokenEvents() del reproductor: mismos colores,
// mismo popup, misma recomendación i+1. Lo único propio es paginar.
const READ_PER_PAGE = 12;         // frases por página, ~una pantalla cómoda
let READ_PAGE = 0;
let READ_ONE = -1;                // >= 0 = modo frase, con esa frase delante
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
  // Las frases del mismo párrafo van seguidas dentro de un <p>: si cada una
  // ocupa su línea, esto se lee como una lista de subtítulos y no como un
  // libro. Cada frase mantiene su propio <span> para poder minarla.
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

// saveResume() vive del elemento <video>, que aquí no existe. La posición del
// lector es el índice de la primera frase de la página: encaja con resume_pos
// porque los segmentos de texto llevan el índice como "tiempo".
function saveReadPos(idx) {
  if (!SESSION) return;
  api("/api/sessions/" + SESSION.id + "/position",
      { method: "POST", body: JSON.stringify({ pos: idx }) }).catch(() => {});
}

// Modo frase: una frase delante, grande, con su audio. El texto lo pinta el
// mismo tokenHtml(), así que colores, popup y recomendación son los de siempre.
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
  // en modo frase no existe "el resto de la página", así que el interruptor
  // no tendría a qué referirse
  $("reader-auto").hidden = frase;
  $("word-pop").hidden = true;
  renderReader();
}

async function saySentence() {
  const i = readerOne() ? READ_ONE : -1;
  if (i < 0 || !SEGS[i]) return;
  if (isNF()) { nfSeek(i); return; }   // la voz es la de la serie, en Netflix
  const btn = $("reader-say");
  btn.disabled = true;
  try {
    const r = await api("/api/tts?text=" + encodeURIComponent(SEGS[i].text));
    if (!r.file) { toast(t("rd.novoice"), "err"); return; }
    if (RD_AUDIO) RD_AUDIO.pause();
    RD_AUDIO = new Audio("/media/" + r.file);
    RD_AUDIO.play().catch(() => {});
  } catch { toast(t("rd.novoice"), "err"); }
  finally { btn.disabled = false; }
}

// Las palabras de la página que siguen sin estado: exactamente lo que LingQ
// marcaría en silencio al pasar de página.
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

// El lector nació sin teclado, y sus botones ya prometían A/← y D/→. Usa el
// mismo mapa remapeable del reproductor; las teclas que aquí no significan
// nada (pausa, subtítulos, pantalla completa) simplemente no hacen nada.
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
  // se calcula ANTES de mover: son las palabras de la página que dejas atrás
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
  const res = await pollJob(r.job_id, t("hero.text"));
  if (res?.session_id) {
    toast(t("rd.imported", res.sentences), "ok");
    openSession(res.session_id);
  }
};

$("reader-prev").onclick = () => readerGo(-1);
$("reader-next").onclick = () => readerGo(1);
$("reader-mode").onclick = () => setReaderMode(!readerOne());
$("reader-say").onclick = saySentence;
$("reader-auto-cb").onchange = (e) =>
  saveSettings({ reader_mark_known: e.target.checked });

// ---------- recomendadas i+1 ----------
// frase óptima para minar = exactamente 1 lema desconocido (estilo Migaku)
function segNewLemmas(seg) {
  const s = new Set();
  for (const t of (seg.tokens || []))
    if (t.is_word && t.lemma && stOf(t.lemma) === "unknown") s.add(t.lemma);
  return s.size;
}

// Migaku no recomienda cualquier palabra desconocida: prioriza vocabulario
// ÚTIL. Una palabra es recomendable si es desconocida, FRECUENTE (según el
// nivel elegido) y NO un nombre propio (nombres/lugares no son vocabulario).
function recFloor() { return SETTINGS?.rec_min_zipf ?? 3.5; }
function isRecWord(t) {
  return !!(t.is_word && t.lemma) && stOf(t.lemma) === "unknown"
      && t.pos !== "PROPN" && (t.zipf || 0) >= recFloor();
}

// nivel de recomendación de la frase: 1 (verde) = i+1 con la palabra nueva
// recomendable · 2 (azul) = i+2 con al menos una recomendable · 0 = no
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
    // el número va aparte de las palabras: con la barra muy estrecha solo queda el número
    const [pre, post] = t("chip.recs", "\u0001").split("\u0001");
    chip.innerHTML = `<svg class="ic ic-xs"><use href="#i-star"/></svg>`
      + `<span class="rec-words">${esc(pre)}</span><span class="rec-num">${RECS.length}</span><span class="rec-words">${esc(post)}</span>`;
    chip.setAttribute("aria-label", t("chip.recs", RECS.length));
    chip.hidden = false;
  }
  // filas del navegador de subtítulos: verde (i+1) / azul (i+2)
  document.querySelectorAll(".seg.rec-1, .seg.rec-2")
    .forEach((d) => d.classList.remove("rec-1", "rec-2"));
  SEGS.forEach((seg, i) => {
    const tier = segRecTier(seg);
    if (tier) $("seg-" + i)?.classList.add("rec-" + tier);
  });
}

function nextRec() {
  if (!RECS.length) { lineToast(t("ts.no_recs"), "err"); return; }
  const now = V.currentTime - OFFSET;
  const nxt = RECS.find((i) => SEGS[i].start > now + 0.05) ?? RECS[0];
  gotoSeg(nxt);
}
$("rec-chip").onclick = () => nextRec();

// ---------- navegación: páginas, historial y barra lateral ----------
// Las reglas están en nav.js (LMNav, sin DOM); aquí se aplican. Incrustada
// sobre Netflix nada de esto toca el historial: initNav() no corre, y
// pushEntry() y replaceEntry() no escriben. Si no, cada línea abierta dejaría
// entradas en la pestaña de Netflix y su Atrás ya no saldría del episodio.
const PAGE_TITLE = { biblioteca: "nav.library", netflix: "nav.netflix",
  lector: "nav.reader", palabras: "nav.words",
  estadisticas: "nav.stats", nivel: "nav.level", tutoriales: "nav.tutorials",
  ajustes: "nav.settings" };
// lo que carga cada página al entrar y lo que para al salir
// la búsqueda espera a que se pare de escribir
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

// La barra de título: con un vídeo o un libro abierto, la flecha a la página de
// la que se abrió y su título; si no, el nombre de la página.
const inSession = () => VIEW !== "list" && PAGE === LMNav.homeOf(VIEW);
function renderTitlebar() {
  $("crumb").hidden = !inSession();
  $("crumb-label").textContent = t(PAGE_TITLE[ORIGIN]);
  $("page-title").textContent = inSession() ? (SESSION?.title || "") : t(PAGE_TITLE[PAGE]);
}

// Lo que se esconde no se queda con el foco: Espacio tocaría el vídeo de
// atrás y una letra haría typeahead en un desplegable. Solo se suelta; no se
// manda el foco a otro sitio (saldría un aro en cada cambio de página).
function releaseFocus(hiding) {
  if (EMBED) return;
  const el = document.activeElement;
  if (el && el !== document.body && (el.id === "crumb" || hiding.some((n) => n?.contains(el)))) el.blur();
}

function showPage(page, { push = false, section = null } = {}) {
  if (!LMNav.PAGES.includes(page)) page = "biblioteca";
  const old = PAGE;
  // Cambiar de página no cierra la sesión: el vídeo y la frase del lector
  // esperan en pausa. Sin RESUME, cerrar la ventana de la palabra (el clic en
  // la barra lateral la cierra) no vuelve a darle al play a escondidas.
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
  // después de enseñarla: refreshNfGuide() no pinta la página escondida
  if (old !== page) PAGE_LOADERS[page]?.();
  // la ventana es la que se desplaza: una página nueva empieza arriba, o en
  // su sección. Atrás y Adelante (sin push) dejan al navegador recolocarla.
  const target = section && document.getElementById(`sec-${page}-${section}`);
  if (target) target.scrollIntoView({ block: "start" });
  else if (push && old !== page) window.scrollTo(0, 0);
  // la misma dirección no se apila dos veces (el estado verde de Anki, otra vez)
  if (push && LMNav.hashFor(page, section) !== location.hash) pushEntry(page, section);
}

function setView(view) {
  VIEW = view;
  $("app").dataset.view = view;
  renderTitlebar();
}

// Cada entrada del historial guarda la página y la sesión abierta (con su vista
// y de dónde vino); Atrás y Adelante las comparan con las de ahora (LMNav.reconcile).
const entryState = (page) =>
  ({ page, session: SESSION?.id ?? null, view: VIEW, from: ORIGIN });

function pushEntry(page, section = null) {
  if (EMBED) return;
  history.pushState(entryState(page), "", LMNav.hashFor(page, section));
}

function replaceEntry(page, section = null) {
  if (EMBED) return;
  history.replaceState(entryState(page), "", LMNav.hashFor(page, section));
}

// La sesión ya está en pantalla: su vista y, si no es volver a pintarla, su
// página, la barra (se pliega sola en ventanas estrechas) y su entrada.
function enterSession(view, opts) {
  const home = LMNav.homeOf(view), from = PAGE;
  // de un vídeo a otro se vuelve a la misma lista que antes
  if (!opts.reload && !inSession())
    ORIGIN = opts.from || (["biblioteca", "netflix", "lector"].includes(from) ? from : home);
  setView(view);
  if (opts.reload) return;
  showPage(home);
  if (from !== home) window.scrollTo(0, 0);           // como una navegación con push
  sbStep("openSession");
  if (!opts.fromHistory) pushEntry(home);
}

function sbStep(type) {
  if (EMBED) return;                    // la capa de Netflix no tiene barra
  SB = LMNav.sidebarStep(SB, { type }, LMNav.layoutFor(innerWidth));
  applySidebar();
}

function applySidebar() {
  const layout = LMNav.layoutFor(innerWidth);
  const shown = LMNav.sidebarShown(SB, layout);
  const over = layout === "narrow" && shown;     // encima, con el fondo oscurecido
  $("app").classList.toggle("sb-hidden", !shown);
  $("app").classList.toggle("sb-open", over);
  $("sb-scrim").hidden = !over;
  $("sb-toggle").setAttribute("aria-expanded", String(shown));
  try { localStorage.setItem("lm.sidebar", SB.pref); } catch (e) {}
}

$("crumb").onclick = () => closeSession();
$("sb-toggle").onclick = () => sbStep("toggle");
$("sb-scrim").onclick = () => sbStep("escape");

// Una sola vez, fuera de la capa de Netflix (al final del archivo: las
// páginas usan cosas que se definen más abajo, como NFG_TIMER).
function initNav() {
  try { if (localStorage.getItem("lm.sidebar") === "hidden") SB.pref = "hidden"; } catch (e) {}
  applySidebar();
  const { page, section } = LMNav.parseHash(location.hash);
  showPage(page, { section });
  // al recargar con un vídeo abierto sale la lista: que history.state no
  // siga apuntando a aquella sesión
  replaceEntry(page, section);
  addEventListener("popstate", (e) => {
    const here = LMNav.parseHash(location.hash);
    const r = LMNav.reconcile(e.state ?? { page: here.page, session: null },
      { page: PAGE, session: SESSION?.id ?? null });
    showPage(r.page, { section: here.section });
    if (r.open) openSession(r.open, { fromHistory: true, from: e.state?.from });
    else if (r.close) closeSession({ fromHistory: true });
  });
  // La dirección editada a mano. Atrás y Adelante también cambian el hash,
  // pero sus entradas ya tienen estado y las atiende popstate: reescribirlas
  // aquí, con openSession() aún cargando, les pondría la sesión de antes.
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
// Los ajustes, primero: traen el idioma de la interfaz. Lo que se pintaba antes
// de que llegaran salía en español, con la app en inglés.
loadSettings().catch(() => {}).then(() => {
  if (!EMBED) loadSessions();           // incrustada no hay biblioteca que pintar
  if (!EMBED) refreshUpdateNotice();
  refreshAnki();
});

// ---------- Netflix (asbplayer) ----------
// asbplayer, conectado por WebSocket, es la grabadora: el vídeo sigue en
// Chrome y aquí están los subtítulos del episodio. Su API no dice en qué
// segundo va el vídeo, así que la línea que acabas de oír llega con
// Ctrl+Shift+Z en Netflix: el servidor la captura (audio e imagen) y aquí se
// salta a ella para elegir la palabra.
const isNF = () => SESSION?.source_type === "asbplayer";
let NF_AFTER = -1, NF_CONNECTED = false;

function nfStamp(seg, i) {
  const cap = seg.audio_file ? " cap" : "";
  return `<button class="rd-ts${cap}" data-i="${i}" title="${esc(t("rd.nf_seek"))}">`
    + `${seg.audio_file ? `<svg class="ic ic-xs"><use href="#i-wave"/></svg> ` : ""}${fmtTime(seg.start)}</button>`;
}

function bindNfStamps() {
  for (const b of $("reader-page").querySelectorAll(".rd-ts"))
    b.onclick = (ev) => { ev.stopPropagation(); nfSeek(Number(b.dataset.i)); };
}

async function nfSeek(i) {
  const r = await api("/api/asbplayer/seek", { method: "POST",
    body: JSON.stringify({ session_id: SESSION.id, segment_index: i }) }).catch(() => null);
  if (r?.error) toast(errMsg(r), "err");
}

function nfState(on) {
  NF_CONNECTED = on;
  const el = $("asb-ws-state");
  if (!el) return;
  el.textContent = on ? t("set.asb_ws_on") : t("set.asb_ws_off");
  el.classList.toggle("on", on);
}

function nfCardToast(r) {
  const k = { requested: "ts.nf_recording", offline: "ts.nf_offline",
              pending: "ts.nf_pending", gone: "ts.nf_gone" }[r?.netflix];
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
// ---------- la guía de Netflix ----------
// Para que alguien que no es el usuario llegue solo a su primera tarjeta: los pasos
// se marcan solos con lo que ve el servidor (/api/netflix/guide).
// El selector de pistas de asbplayer es MacCtrl+Shift+F: en Mac, Control, no Cmd.
const ASB_PICK = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "")
  ? "⌃ Control+Shift+F" : "Ctrl+Shift+F";
let NFG_TIMER = null;
let NFG_SEEN = false;       // la guía ya se abrió o cerró sola una vez

function downloadAsbSettings() {
  const a = document.createElement("a");
  a.href = "/api/asbplayer/settings-file";
  a.download = "linguaminer-asbplayer.json";
  document.body.appendChild(a); a.click(); a.remove();
}

function copyText(text) {
  navigator.clipboard?.writeText(text).then(() => lineToast(t("ts.copied"), "ok")).catch(() => {});
}

function nfMark(li, state) {      // "done" marca · "warn" aviso · "" pendiente · null sin marca
  li.classList.toggle("done", state === "done");
  li.classList.toggle("warn", state === "warn");
  li.querySelector(".nfg-mark").innerHTML =
    state === "done" ? `<svg class="ic ic-xs"><use href="#i-check"/></svg>`
      : state === "warn" ? `<svg class="ic ic-xs"><use href="#i-alert"/></svg>`
      : state === null ? "·" : "";
}

// Lo de arriba de la página. La extensión solo se ve cuando abre un episodio:
// si ya los hay, es que está; si no, hay que cargarla.
function renderNfReady(st) {
  const ready = st.ext && st.asb;
  $("nfp-title").textContent = t(ready ? "nfp.ready_h" : "nfp.h");
  $("nfp-lead").textContent = t(ready ? "nfp.ready_p" : "nfp.p");
  for (const site of ["netflix", "disney"]) {
    const works = !!st.sites?.includes(site);
    nfMark($(`nfp-row-${site}`), works ? "done" : "");
    $(`nfp-${site}`).textContent = t(works ? "nfp.site_on" : site === "netflix" ? "nfp.site_wait"
      : st.ext_store_url ? "nfp.disney_store" : "nfp.disney_wait");
  }
  nfMark($("nfp-row-ext"), st.ext ? "done" : "");
  nfMark($("nfp-row-asb"), st.asb ? "done" : "");
  nfMark($("nfp-row-lang"), "done");
  $("nfp-ext").textContent = t(st.ext ? "nfp.ext_on" : st.episodes ? "nfp.ext_wait" : "nfp.ext_off");
  $("nfp-asb").textContent = t(st.asb ? "nfp.asb_on" : "nfp.asb_off");
  $("nfp-lang").textContent = st.language.name;
  if (!NFG_SEEN) $("nf-guide").open = !st.episodes && !ready;    // luego, como la dejes
  NFG_SEEN = true;
}

// Lo que asbplayer tiene listo y nadie enseña: una web que la extensión no
// cubre, o Netflix sin ella. Solo se escribe cuando cambia: es una zona que se
// anuncia, y reescribir lo mismo cada 2 s la haría repetirse.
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
  await refreshNfGuide();                // si esa pestaña ya no está, el aviso se va ahora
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

// La estructura está en index.html (data-i18n); cada 2 s solo cambian las
// marcas y los datos, así no se cierra «Configurarlo a mano» mientras lees.
function renderNfGuide(st) {
  renderNfReady(st);
  if (!!st.asb !== NF_CONNECTED) nfState(!!st.asb);        // el botón no espera al otro sondeo
  renderNfOffer(st.offer || null);
  nfMark($("nfg-st-asb"), st.asb ? "done" : "");
  nfMark($("nfg-st-settings"), st.big_image ? "warn" : st.asb && st.notes ? "done" : "");
  nfMark($("nfg-st-ext"), st.ext ? "done" : "");
  nfMark($("nfg-st-lang"), null);
  nfMark($("nfg-st-subs"), st.subs ? "done" : "");
  nfMark($("nfg-st-mine"), null);
  $("nfg-ext-store").hidden = !st.ext_store_url;       // desde la tienda, sin modo de desarrollador
  $("nfg-ext-folder").hidden = !!st.ext_store_url;
  $("nfg-ext-link").href = st.ext_store_url || "";
  // la de la tienda pide permiso solo para Netflix (STORE_SITES)
  $("nfg-s3-disney").textContent = t(st.ext_store_url ? "nfg.s3_disney_store" : "nfg.s3_disney");
  $("nfg-disney-btns").hidden = !st.ext_store_url;
  $("nfg-big").hidden = !st.big_image;
  if (st.big_image) $("nfg-big").textContent = t("nfg.big_image", st.image.width);
  $("nfg-ws").textContent = st.ws_url;
  $("nfg-anki").textContent = st.anki_url;
  $("nfg-model").textContent = st.note_type;
  $("nfg-lang").textContent = t("nfg.s4", st.language.name);
  $("nfg-subs").textContent = t("nfg.s5", ASB_PICK);
  const lines = t("nfg.manual_list").split("\n");
  if ($("nfg-manual-list").dataset.lang !== UILANG) {
    $("nfg-manual-list").innerHTML = lines.map((l) => `<li>${esc(l)}</li>`).join("");
    $("nfg-manual-list").dataset.lang = UILANG;
  }
}

// Las fichas de la tienda, en Chrome: un enlace normal abre el navegador
// predeterminado, y en Safari no se pueden instalar. Si no se puede (sin
// Chrome, o desde otro equipo), el enlace de siempre.
async function openInChrome(what, url) {
  const r = await api("/api/chrome/open", { method: "POST", body: JSON.stringify({ what }) }).catch(() => null);
  if (!r?.ok) window.open(url, "_blank", "noopener");
}
document.addEventListener("click", (e) => {
  const a = e.target.closest?.("a[data-chrome]");
  if (!a) return;
  e.preventDefault();
  openInChrome(a.dataset.chrome, a.href);
});

$("nfg-settings").onclick = downloadAsbSettings;
$("nfg-copy-ext").onclick = () => copyText("chrome://extensions");
$("nfg-ws-copy").onclick = () => copyText($("nfg-ws").textContent);
$("nfg-anki-copy").onclick = () => copyText($("nfg-anki").textContent);
$("nfg-model-copy").onclick = () => copyText($("nfg-model").textContent);
$("nfg-reveal").onclick = $("nfg-reveal-disney").onclick = async () => {
  const r = await api("/api/netflix/reveal-extension", { method: "POST" }).catch(() => null);
  if (!r || r.error) toast(errMsg(r, t("err.no_extension")), "err");
};

// La guía es la página «Streaming» (#netflix: así se llamaba): abrir y cerrar solo arranca y para el sondeo.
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

$("asb-settings-file").onclick = downloadAsbSettings;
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
  // no se interrumpe un vídeo de LinguaMiner ni una tarjeta a medio editar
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
  if (r.connected !== NF_CONNECTED) nfState(!!r.connected);
  // una imagen enorme de asbplayer (diálogo, Ctrl+Shift+Z): la tarjeta irá a
  // pocos fps. El servidor la da una vez por ejecución. Después del aviso de
  // la línea capturada («elige la palabra»), que si no lo taparía enseguida.
  if (r.image_warning) {
    const w = r.image_warning;
    setTimeout(() => toast(t("ts.big_image", w), "err", null, 10000), 3000);
  }
  const first = NF_AFTER < 0;
  NF_AFTER = r.last;
  // las líneas que graba el overlay sobre Netflix no hacen saltar esta ventana
  const loud = r.events.filter((e) => !e.quiet);
  if (!first && loud.length) nfJump(loud[loud.length - 1]);
}
if (!EMBED) {                           // incrustada, el overlay ya sigue al vídeo
  setInterval(pollNetflix, 1500);
  pollNetflix();
}

// la navegación, lo último: una página abierta al cargar (#netflix, #ajustes…)
// ya encuentra definido todo lo que usa
if (!EMBED) initNav();
