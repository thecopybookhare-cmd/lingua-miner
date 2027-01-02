// «Revisar mis tarjetas antiguas»: the cards already in Anki are looked up again in the
// server (/api/old-cards), and here it is seen which ones would say something else today.
// The person ticks, changes them in Anki and can take it back.
//
// What was found stays until the page is closed. Loaded before app.js; it uses its functions
// only when run.

let OLD = null;                  // {lang, rows, ticks, done, why}: what was found
let OLD_JOB = null;              // {doing: "look" | "change" | "undo", lang, args, stopping}
let OLD_SAYS = "";
let OLD_HAVE = { available: false, cards: 0, undo: 0 };

const oldRows = () => (OLD ? OLD.rows.filter((r) => !OLD.done.has(r.id)) : []);
const oldPicked = () => oldRows().filter((r) => OLD.ticks.has(r.id));

// ---------- in Settings ----------
async function oldRefresh() {
  const have = await api("/api/old-cards").catch(() => null);
  OLD_HAVE = have && !have.error ? have : { available: false, cards: 0, undo: 0 };
  if (OLD && OLD.lang !== SETTINGS.language) { OLD = null; OLD_SAYS = ""; }
  const none = !OLD_HAVE.available || !(OLD_HAVE.cards || OLD_HAVE.undo);
  $("set-old").hidden = $("set-old-note").hidden = none;
  $("set-old-undo").hidden = !OLD_HAVE.undo;
  oldFoot();
  // it goes on in the server if the page is closed
  if (OLD_HAVE.job_id && !OLD_JOB) {
    OLD_JOB = { doing: OLD_HAVE.doing, lang: SETTINGS.language };
    oldFollow(OLD_HAVE.job_id);
  }
}

// ---------- its box ----------
function oldOpen() {
  if (!$("old-dlg").open) $("old-dlg").showModal();
  oldPaint();
  return OLD_JOB || OLD ? null : oldRun("look");
}
function oldClose() { $("old-dlg").close(); }

function oldPaint() {
  const rows = oldRows();
  $("old-head").hidden = !rows.length;
  $("old-found").textContent = rows.length ? tn("old.found", rows.length) : "";
  $("old-list").hidden = !rows.length;
  const row = (r) => {
    const why = OLD.why.get(r.id);
    return `<label class="oc"><input type="checkbox" data-id="${esc(r.id)}"${OLD.ticks.has(r.id) ? " checked" : ""}${why ? " disabled" : ""}>` +
      `<span class="oc-b"><span class="oc-m"><b>${esc(r.word)}</b> <del>${esc(r.was)}</del> → <ins>${esc(r.new)}</ins></span>` +
      `<span class="oc-s">${esc(r.sentence)}</span>${why ? `<span class="oc-why">${esc(t("old.why_" + why))}</span>` : ""}</span></label>`;
  };
  const doubt = rows.filter((r) => !r.sure);
  $("old-list").innerHTML = rows.filter((r) => r.sure).map(row).join("") +
    (doubt.length ? `<p class="dim">${esc(t("old.doubt"))}</p>` : "") + doubt.map(row).join("");
  oldFoot();
}

function oldFoot() {
  const job = OLD_JOB, rows = oldRows(), n = oldPicked().length;
  $("old-says").textContent = OLD_SAYS;
  $("old-list").inert = $("old-head").inert = !!job;
  $("old-change").hidden = !!job || !rows.length;
  $("old-change").disabled = !n;
  $("old-change").textContent = n ? tn("old.change", n) : t("old.change_none");
  $("old-look").hidden = !!job;
  $("old-look").textContent = t(OLD ? "old.again" : "old.look");
  $("old-undo").hidden = !!job || !OLD_HAVE.undo;
  $("old-job").hidden = !job;
  if (!job) return;
  $("old-now").textContent = job.args ? t(job.key, ...job.args) : t("old.start");
  $("old-bar").value = job.args ? (job.args[0] - 1) / job.args[1] : 0;
  $("old-stop").disabled = !!job.stopping;
  $("old-stop").textContent = t(job.stopping ? "best.stopping" : "best.stop");
}

function oldTick(id, on) {
  if (on) OLD.ticks.add(id); else OLD.ticks.delete(id);
  oldFoot();
}
function oldAll(on) {
  OLD.ticks = new Set(on ? oldRows().map((r) => r.id).filter((id) => !OLD.why.has(id)) : []);
  oldPaint();
}

// ---------- what is asked of the server ----------
async function oldRun(doing, body) {
  if (OLD_JOB) return;
  OLD_JOB = { doing, lang: SETTINGS.language };
  OLD_SAYS = "";
  oldFoot();
  $("old-stop").focus();
  const r = await api("/api/old-cards/" + doing, { method: "POST", ...(body && { body: JSON.stringify(body) }) }).catch(() => null);
  if (!r?.job_id) { oldEnded(errMsg(r, t("err.net"))); return; }
  OLD_JOB.doing = r.doing;               // another page may have one of the others running
  await oldFollow(r.job_id);
}

const oldChange = () => {
  const cards = oldPicked().map((r) => ({ id: r.id, what: r.what, old: r.old, new: r.new }));
  return cards.length ? oldRun("change", { cards }) : null;
};
const oldUndo = () => oldRun("undo");

async function oldStop() {
  if (!OLD_JOB || OLD_JOB.stopping) return;
  OLD_JOB.stopping = true;
  oldFoot();
  await api("/api/old-cards/stop", { method: "POST" }).catch(() => null);
}

async function oldFollow(jid) {
  const job = OLD_JOB;
  let r;
  for (;;) {
    const j = await api("/api/jobs/" + jid).catch(() => null);
    if (!j?.status) { oldEnded(t("job.lost")); return; }             // the server was started again
    if (j.status === "error") { oldEnded(jobMsg(j, t("job.failed"))); return; }
    if (j.status === "done") { r = j.result; break; }
    Object.assign(job, { key: j.key, args: j.key && j.args?.length ? j.args : null });
    oldFoot();
    await new Promise((ok) => setTimeout(ok, 500));
  }
  // how many can be taken back now
  const have = await api("/api/old-cards").catch(() => null);
  if (have && !have.error) OLD_HAVE = have;
  $("set-old-undo").hidden = !OLD_HAVE.undo;
  if (job.doing === "look") oldFound(r, job); else oldWritten(r, job);
}

function oldFound(r, job) {
  if (job.lang !== SETTINGS.language) { oldEnded(""); return; }      // of the other language
  OLD = { lang: job.lang, rows: r.cards, ticks: new Set(r.cards.filter((c) => c.sure).map((c) => c.id)),
    done: new Set(), why: new Map() };
  oldEnded([r.stopped && t("old.stopped", r.seen, r.total), !r.stopped && !r.cards.length && t("old.nothing"),
    r.missed && t("old.missed", r.missed)].filter(Boolean).join(" "), r.cards.length ? tn("old.found", r.cards.length) : "");
}

function oldWritten(r, job) {
  const undo = job.doing === "undo";
  for (const id of OLD ? r.changed : []) {
    if (undo) OLD.done.delete(id); else OLD.done.add(id);
    OLD.ticks.delete(id);
  }
  for (const why of undo || !OLD ? [] : ["edited", "gone", "shared"])
    for (const id of r[why]) { OLD.why.set(id, why); OLD.ticks.delete(id); }
  const n = r.changed.length;
  oldEnded([n ? tn(undo ? "old.undone" : "old.changed", n) : t(undo ? "old.undone_none" : "old.changed_none"),
    ...["edited", "gone", "shared", "failed"].map((why) => r[why].length && tn("old." + why, r[why].length)),
    r.closed && t("old.closed")].filter(Boolean).join(" "));
}

// notice: with the box closed, what there is to see in it
function oldEnded(text, notice = "") {
  OLD_JOB = null;
  OLD_SAYS = text;
  oldPaint();
  if ($("old-dlg").open) $("old-close").focus();
  else if (text || notice) toast([text, notice].filter(Boolean).join(" "), "", null, 8000);
}

function initOldCards() {
  $("set-old-go").onclick = oldOpen;
  $("set-old-undo").onclick = () => {
    if (!$("old-dlg").open) $("old-dlg").showModal();
    oldPaint();
    return oldUndo();
  };
  $("old-list").onchange = (e) => oldTick(e.target.dataset.id, e.target.checked);
  $("old-all").onclick = () => oldAll(true);
  $("old-none").onclick = () => oldAll(false);
  $("old-look").onclick = () => oldRun("look");
  $("old-change").onclick = oldChange;
  $("old-undo").onclick = oldUndo;
  $("old-stop").onclick = oldStop;
  $("old-close").onclick = oldClose;
}
