// The lines are in another language than the one studied: each word was being looked up in
// the wrong dictionary, and nothing said so. The app notices it (app/other_language.py);
// here it is said, in the player, in the reader and over a page, without stopping the
// video, and the video changes to its language with a click.
//
// It uses app.js's functions only when run.

let OL_BUSY = false;
const OL_LEFT = new Set();        // told to leave them as they are: an answer on its way doesn't bring it back

// When the lines arrive, and each time there are more of them.
function otherLanguage() {
  if (OL_BUSY) return;
  const box = $("other-lang"), code = SESSION?.seems;
  box.hidden = !code || OL_LEFT.has(SESSION.id);
  if (box.hidden) return;
  const over = $(FLOAT_READER ? "reader-page" : "video-wrap");
  if (box.nextElementSibling !== over) over.before(box);
  // in the person's own language they are only the wrong subtitles
  const own = $("ol-move").hidden = code === (SETTINGS?.base_language_effective || "es");
  olSay(t(own ? "ol.own" : "ol.says", langName(code), langName(SESSION.language)));
  $("ol-move").textContent = t("ol.move", langName(code));
}

function olSay(text) {            // the same again would be read out again
  if ($("ol-text").textContent !== text) $("ol-text").textContent = text;
}

function olWork(on) {
  OL_BUSY = $("ol-move").disabled = $("ol-leave").disabled = on;
}

const olPost = (sid, what, body) => api(`/api/sessions/${sid}/${what}`, { method: "POST", body: JSON.stringify(body) }).catch(() => null);

async function olLeave() {
  OL_LEFT.add(SESSION.id);
  otherLanguage();
  await olPost(SESSION.id, "language", { language: SESSION.language });
}

async function olMove() {
  const sid = SESSION.id, code = SESSION.seems, name = langName(code);
  const hearing = LIVE?.sid === sid && (SESSION.srt_source === "whisper" ? SESSION.model_size : $("model-select").value);
  closePopup();                   // what was open had been looked up in the other one
  closeCard();
  olSay(t("ol.moving", name));
  olWork(true);
  try {
    const r = await olPost(sid, "language", { language: code });
    if (!r || r.error) { toast(errMsg(r, t("err.net")), "err"); return; }
    if (LIVE?.sid === sid) { LIVE = null; hideProgress(); }       // it has been told to stop
    if (EMBED) embedRenamed(sid, code);
    await loadSettings();
    await olReread(sid);
  } finally {
    olWork(false);
    otherLanguage();
  }
  if (hearing !== false) olListen(sid, hearing);
  if (EMBED) await olReady(sid, t("ol.done", name));
  else await languageChanged(t("ol.done", name));
}

// The same lines, with their words split and looked up in the new language.
async function olReread(sid) {
  if (SESSION?.id !== sid) return;
  if (FLOAT_READER) { await openSession(sid, { reload: true }); return; }
  stopDict();
  resetBest();
  for (let n = 0; n < 5 && SESSION?.id === sid; n++) {
    if (await refreshTranscript()) break;
    closePopup();                 // opened meanwhile
  }
  if (SESSION?.id !== sid) return;
  await refreshStatuses();
  setPanelMode(PANEL_MODE);       // the words and the best lines, if they are on view
  loadTracks(sid);
}

// It was being transcribed as if it were in the other one: it goes on in this one, when
// what is being listened to now ends.
async function olListen(sid, model) {
  if (!(SETTINGS.whisper_models || []).includes(model)) model = SETTINGS.default_whisper;
  for (let n = 0; n < 90 && SESSION?.id === sid; n++) {
    const r = await olPost(sid, "transcribe", { model, start: Math.max(0, V.currentTime || 0) });
    if (r?.error_key === "err.transcribe_stopping") { await new Promise((f) => setTimeout(f, 2000)); continue; }
    if (!r || r.error) toast(errMsg(r, t("err.net")), "err");
    else if (SESSION?.id === sid) followLive(sid, r.job_id, t("job.tr_start"));
    return;
  }
}

// Over a page there is no guide to send anyone to: what the language is missing is
// downloaded from here.
async function olReady(sid, done) {
  const st = await api("/api/setup-status").catch(() => null);
  if (!st || langReady(st)) { toast(done); return; }
  toast(t("onb.lang_missing"), "err", { label: t("gd.lang_get"), fn: async () => {
    await setupDownload();
    await olReread(sid);
  } }, 20000);
}

function initOtherLanguage() {
  $("ol-leave").onclick = olLeave;
  $("ol-move").onclick = olMove;
}
