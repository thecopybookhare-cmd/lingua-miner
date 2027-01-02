// The cards: of a word or of a sentence, and in which note type of Anki they go. The
// buttons in the word popup and in the editor, and their rows in Settings → Anki.
//
// Loaded before app.js; it uses its functions only when run.

const cardKind = () => SETTINGS?.card_kind || "word";
let NOTE_TYPES = { up: true, types: [] };      // the ones in their Anki: GET /api/anki/note-types
let NOTE_TYPE = null;                          // the chosen one: {name, fields, places}, or why it can't be used

function paintCards() {
  const kind = cardKind(), sentence = kind === "sentence";
  for (const b of document.querySelectorAll("#wp-kind button, #c-kind button"))
    b.setAttribute("aria-pressed", String(b.dataset.kind === kind));
  $("set-card-kind").value = kind;
  $("set-card-back").value = SETTINGS.card_back || "both";
  $("set-card-picture").value = SETTINGS.card_picture || "light";
  const back = $("set-back-note");
  back.hidden = SETTINGS.card_back !== "definition";
  back.dataset.i18n = SETTINGS.language === "en" ? "set.back_note_en" : "set.back_note";
  back.textContent = t(back.dataset.i18n);
  const reading = $("set-layout-reading");
  reading.dataset.i18n = sentence ? "set.layout_reading_s" : "set.layout_reading";
  reading.textContent = t(reading.dataset.i18n);
  paintNoteType();
}

async function setCardKind(kind) {
  if (kind === cardKind()) return;
  SETTINGS.card_kind = kind;
  paintCards();
  const r = await api("/api/settings", { method: "POST", body: JSON.stringify({ card_kind: kind }) })
    .catch(() => ({ error: "net", error_key: "err.net" }));
  // a guest can't change the settings: for them it lasts until they leave
  if (r.error && r.error_key !== "err.host_only") toast(errMsg(r), "err");
}

// ---------- a note type of theirs ----------
// in the order they are asked about: the front of a card, and then its back
const PLACES = ["word", "word_reading", "sentence", "sentence_reading", "picture", "audio", "word_tr", "sentence_tr",
  "definition", "examples", "notes", "source", "freq"];
const isPlace = (what) => !what.endsWith("_reading") || SETTINGS?.language === "ja";     // how the kanji are read
const chosenNoteType = () => SETTINGS?.note_types?.use?.[cardKind()] || "";

async function refreshNoteTypes() {
  const kind = cardKind(), name = chosenNoteType();
  const found = await api("/api/anki/note-types").catch(() => ({ up: false, types: [] }));
  const now = name && found.up
    ? await api(`/api/anki/note-type?kind=${kind}&name=${encodeURIComponent(name)}`).catch(() => null) : null;
  if (kind !== cardKind() || name !== chosenNoteType()) return;      // changed meanwhile: another one is coming
  NOTE_TYPES = { up: !!found.up, types: found.types || [] };
  NOTE_TYPE = now;
  paintNoteType();
}

function paintNoteType() {
  const name = chosenNoteType(), kind = cardKind(), select = $("set-note-type");
  const label = $("set-note-type-label");
  label.dataset.i18n = "set.note_type_" + kind;
  label.textContent = t(label.dataset.i18n);
  // the chosen one is always there, even with Anki closed or if it was deleted
  const names = [...new Set([...NOTE_TYPES.types, name].filter(Boolean))];
  select.innerHTML = [["", t("set.nt_ours")], ...names.map((n) => [n, n])].map(([v, text]) =>
    `<option value="${esc(v)}"${v === name ? " selected" : ""}>${esc(text)}</option>`).join("");
  select.value = name;
  select.disabled = !NOTE_TYPES.up;
  $("set-ours").hidden = !!name;                    // our design has nothing to do with theirs
  const mine = name && NOTE_TYPE?.name === name ? NOTE_TYPE : null, wrong = name && NOTE_TYPE?.error;
  const msg = $("set-nt-msg");
  msg.hidden = !name && NOTE_TYPES.up;
  msg.textContent = !NOTE_TYPES.up ? t("set.nt_closed") : wrong ? errMsg(NOTE_TYPE) : t("set.nt_fields");
  $("set-nt-fields").innerHTML = !mine ? "" : PLACES.filter(isPlace).map((what) =>
    `<div class="set-row"><label for="nt-${what}">${esc(t("nt." + what))}</label><select id="nt-${what}" data-what="${what}">${
      ["", ...mine.fields].map((f) => `<option value="${esc(f)}"${f === (mine.places[what] || "") ? " selected" : ""}>${
        esc(f || t("set.nt_none"))}</option>`).join("")}</select></div>`).join("")
    // Anki refuses a note with nothing in its first field
    + (Object.values(mine.places).includes(mine.fields[0]) ? ""
      : `<p class="dim">${esc(t("set.nt_first_" + kind, mine.fields[0]))}</p>`);
  for (const s of $("set-nt-fields").querySelectorAll("select")) s.onchange = () => savePlaces(s);
}

async function chooseNoteType(name, places) {
  const r = await api("/api/anki/note-type", { method: "POST",
    body: JSON.stringify({ kind: cardKind(), name, ...(places && { places }) }) })
    .catch(() => ({ error: "net", error_key: "err.net" }));
  if (r.error) toast(errMsg(r), "err", null, 6000);
  else {
    SETTINGS.note_types = r.note_types;
    NOTE_TYPE = r;
    refreshAnki();                                   // the ones that were waiting have gone
  }
  paintNoteType();                                   // with an error, back to what there was
  return !r.error;
}
async function pickNoteType() {
  const name = $("set-note-type").value;
  if (!await chooseNoteType(name)) return;
  toast(name ? t("ts.nt_theirs", name) : t("ts.nt_ours"), "ok");
  if (!name) refreshCardDesign();
}
async function savePlaces(changed) {
  const { what } = changed.dataset;
  if (await chooseNoteType(NOTE_TYPE.name, { ...NOTE_TYPE.places, [what]: changed.value })) toast(t("ts.nt_saved"), "ok");
  $("nt-" + what)?.focus();                          // the rows were painted again
}

function initCards() {
  for (const b of document.querySelectorAll("#wp-kind button, #c-kind button"))
    b.onclick = () => setCardKind(b.dataset.kind);
  $("set-card-kind").onchange = async () => {
    await setCardKind($("set-card-kind").value);
    refreshNoteTypes(); refreshCardDesign();          // each kind has its own
  };
  $("set-card-picture").onchange = () => saveSettings({ card_picture: $("set-card-picture").value });
  $("set-card-back").onchange = () => saveSettings({ card_back: $("set-card-back").value });
  $("set-note-type").onchange = pickNoteType;
}
