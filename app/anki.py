"""AnkiConnect client with port auto-discovery.

AnkiConnect defaults to 8765, but another local service may squat that
port (it answers HTTP but not the AnkiConnect JSON shape). We probe the
candidate ports, remember the first real AnkiConnect, and expose a
diagnosis so the UI can tell the user exactly what is wrong.
"""
import base64
import contextlib
import html
import json
import re
import socket
import time
from pathlib import Path

import requests

from . import anki_designs, config, failures, notetypes, readings


class AnkiError(Exception):
    pass


# Why a design of the person can't be put away or put back (the buttons in Settings).
# The last two are also why a card can't go to a note type of theirs.
class DesignNotKept(Exception):
    """There was no way to save a copy, so it wasn't replaced."""


class NoDesignKept(Exception):
    """There is none to put back."""


class NoteTypeGone(Exception):
    """The note type it belongs to (its name) is no longer in Anki."""


class FieldGone(Exception):
    """It names a field that the note type no longer has."""


_PORT: int | None = None  # discovered AnkiConnect port


def _url(port: int) -> str:
    return f"http://{config.ANKI_HOST}:{port}"


def _port_open(port: int) -> bool:
    """Is anything listening on that port? TCP check with a short timeout.

    On Windows, connecting to a closed local port does not fail at once: the
    system retries and takes seconds. With three candidate ports and requests
    waiting up to 3 s each, /api/health took several seconds on a Windows
    machine without Anki open (install-test uncovered it), and Docker's
    HEALTHCHECK only allows 5. An AnkiConnect that is listening accepts in
    milliseconds."""
    try:
        with socket.create_connection((config.ANKI_HOST, port), timeout=0.3):
            return True
    except OSError:
        return False


def probe(port: int) -> str:
    """Return 'ok' (real AnkiConnect), 'squatted' (other service), 'down'."""
    if not _port_open(port):
        return "down"
    try:
        r = requests.post(_url(port),
                          json={"action": "version", "version": 6},
                          timeout=3)
        data = r.json()
        if isinstance(data, dict) and "result" in data and "error" in data:
            return "ok"
        return "squatted"
    except Exception:
        return "down"


def find_port(preferred: int | None = None) -> tuple[int | None, dict]:
    """Locate AnkiConnect. Returns (port or None, {port: probe_result})."""
    global _PORT
    # The cache only counts if it matches the requested port. It used to be
    # returned every time: /api/health probed without a port, kept the first
    # AnkiConnect that answered, and from then on a hand-set anki_port was
    # ignored and the cards ended up in another Anki.
    if (_PORT is not None and (preferred is None or _PORT == preferred)
            and probe(_PORT) == "ok"):
        return _PORT, {str(_PORT): "ok"}
    ports = [preferred] if preferred else list(config.ANKI_PORTS)
    diag = {}
    for p in ports:
        st = probe(p)
        diag[str(p)] = st
        if st == "ok":
            _PORT = p
            return p, diag
    _PORT = None
    return None, diag


def invoke(action: str, **params):
    port = _PORT or config.ANKI_PORTS[0]
    r = requests.post(_url(port),
                      json={"action": action, "version": 6, "params": params},
                      timeout=10)
    data = r.json()
    if not (isinstance(data, dict) and "result" in data and "error" in data):
        raise AnkiError(f"port {port} is not AnkiConnect")
    if data.get("error"):
        raise AnkiError(data["error"])
    return data.get("result")


def is_up(preferred: int | None = None) -> bool:
    return find_port(preferred)[0] is not None


def forward(payload: dict, preferred: int | None = None) -> dict:
    """A whole AnkiConnect request (with its version and key) to the real Anki,
    and its response as it is. For the asbplayer bridge (ankiproxy).
    The timeout is long: an animated clip of the sentence weighs several MB."""
    port, _ = find_port(preferred)
    if port is None:
        raise AnkiError("anki-down")
    r = requests.post(_url(port), json=payload, timeout=60)
    return r.json()


# After changing the design of the cards: python scripts/anki_designs.py (anki_designs.py).
# A card with only the definition has it in the place, and the size, of the translation.
CARD_CSS = """.card { font-family: -apple-system, sans-serif; font-size: 22px;
text-align: center; color: #222; background: #fdfdfd; }
.front { font-size: 34px; font-weight: 700; }
.frase { margin-top: 12px; } .es { color: #666; font-size: 18px; }
.font { color: #999; font-size: 13px; margin-top: 10px; }
.def { color: #888; font-size: 15px; font-style: italic; margin-top: 8px; }
.es:empty + .es:empty + .def, .es:empty + .word + .def { color: #333; font-size: 19px;
  font-style: normal; }
.ex { color: #555; font-size: 16px; margin-top: 10px; }
.notes { font-size: 16px; margin-top: 10px; padding-top: 8px;
  border-top: 1px dashed #bbb; }
img { max-width: 90%; border-radius: 8px; margin-top: 10px; }
ruby rt { font-size: 0.5em; font-weight: 400; visibility: hidden; user-select: none; -webkit-user-select: none; }
ruby:hover rt, ruby:active rt { visibility: visible; }
@media (hover: none) { .card:has(#answer) ruby rt { visibility: visible; } }"""

# Migaku-style: full context (sentence + image + audio) on the FRONT
FRONT = """<div class="front">{{Paraula}}</div>
<div class="frase">{{Frase}}</div>
{{Imatge}}<br>{{Audio}}"""
# The Wiktionary definition only when there is one (phrases have none).
DEF = """{{#Definicio}}<div class="def">{{Definicio}}</div>{{/Definicio}}"""
# Other sentences from your videos with the same word, and whatever you want to note.
EX = """{{#Exemples}}<div class="ex">{{Exemples}}</div>{{/Exemples}}"""
NOTES = """{{#Notes}}<div class="notes">{{Notes}}</div>{{/Notes}}"""
# Fields that a note type from an earlier version may not have yet
OPTIONAL = {"Definicio": DEF, "Exemples": EX, "Notes": NOTES}
EXTRA = DEF + "\n" + EX + "\n" + NOTES + "\n"
# The ones of Japanese (readings.py): with the reading over the kanji, hidden until the mouse
# is over it. In a phone, where there is none, on the back. {field: the one it goes instead of}
READINGS = {"Lectura": "Paraula", "FraseLectura": "Frase"}
BACK = """{{FrontSide}}<hr id=answer>
<div class="es">{{ParaulaES}}</div>
<div class="es">{{FraseES}}</div>
""" + EXTRA + """<div class="font">{{Font}} · {{Freq}}</div>"""

# For training your ear: only the scene and the audio on the front, no text; the
# word, the sentence and the translations go on the back.
LISTEN_FRONT = """{{Imatge}}<br>{{Audio}}"""
LISTEN_BACK = """{{FrontSide}}<hr id=answer>
<div class="front">{{Paraula}}</div>
<div class="frase">{{Frase}}</div>
<div class="es">{{ParaulaES}}</div>
<div class="es">{{FraseES}}</div>
""" + EXTRA + """<div class="font">{{Font}} · {{Freq}}</div>"""

# The cards of a sentence have a note type of their own, so choosing them doesn't change the
# ones already made. The sentence comes with its word marked (notetypes.mark).
SENTENCE_FRONT = """<div class="sentence">{{Frase}}</div>
{{Imatge}}<br>{{Audio}}"""
_ANSWER = """<div class="es">{{FraseES}}</div>
<div class="word"><b>{{Paraula}}</b>{{#ParaulaES}}: {{ParaulaES}}{{/ParaulaES}}</div>
""" + EXTRA + """<div class="font">{{Font}} · {{Freq}}</div>"""
SENTENCE_BACK = """{{FrontSide}}<hr id=answer>
""" + _ANSWER
SENTENCE_LISTEN_BACK = """{{FrontSide}}<hr id=answer>
<div class="sentence">{{Frase}}</div>
""" + _ANSWER
SENTENCE_CSS = CARD_CSS + """
.sentence { font-size: 28px; line-height: 1.35; }
.sentence b { color: #b3261e; }
.word { margin-top: 12px; }"""

CARD_KINDS = ("word", "sentence")
OUR_NOTE_TYPES = (config.NOTE_TYPE, config.NOTE_TYPE_LEGACY, config.NOTE_TYPE_SENTENCE)
CARD_LAYOUTS = ("reading", "listening")
CARD = "Card 1"             # the name of the note type's only card


def templates(layout: str = "reading", fields=None, kind: str = "word") -> tuple[str, str]:
    """(front, back) of the template according to the card_layout setting.

    `fields` are the fields the note type has (None: all but the readings). Optional
    ones that are missing are removed from the template: one that names a field
    the note type lacks shows an error on every card
    ("{{Definicio}}: field not found")."""
    if kind == "sentence":
        front, back = ((LISTEN_FRONT, SENTENCE_LISTEN_BACK) if layout == "listening"
                       else (SENTENCE_FRONT, SENTENCE_BACK))
    else:
        front, back = (LISTEN_FRONT, LISTEN_BACK) if layout == "listening" else (FRONT, BACK)
    for name, block in OPTIONAL.items():
        if fields is not None and name not in fields:
            back = back.replace(block + "\n", "")
    for name, plain in READINGS.items():
        if name in (fields or ()):
            shown = "{{#X}}{{furigana:X}}{{/X}}{{^X}}{{Y}}{{/X}}".replace("X", name).replace("Y", plain)
            front, back = (side.replace("{{" + plain + "}}", shown) for side in (front, back))
    return front, back


def styling(kind: str = "word") -> str:
    return SENTENCE_CSS if kind == "sentence" else CARD_CSS


def model_in_use(kind: str = "word") -> str:
    """Name of our model in the user's Anki. Earlier installs created
    "CatalaMiner"; if it exists (and the new one does not) it is still used, so
    as not to split the collection into two note types."""
    if kind == "sentence":
        return config.NOTE_TYPE_SENTENCE
    names = invoke("modelNames") or []
    if config.NOTE_TYPE not in names and config.NOTE_TYPE_LEGACY in names:
        return config.NOTE_TYPE_LEGACY
    return config.NOTE_TYPE


def _read(path: Path) -> dict:
    """One of the two files about the design, by note type. Broken or missing: empty."""
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return seen if isinstance(seen, dict) else {}


def _remember(model: str, **parts: str) -> None:
    """What the app has just written there: {note type: {"cards": fingerprint, "css": …}}."""
    seen = _read(config.ANKI_DESIGN_PATH)
    seen[model] = {**seen.get(model, {}), **parts}
    try:
        config.write_whole(config.ANKI_DESIGN_PATH, json.dumps(seen))
    except OSError:
        pass                # the table of designs knows it as well: not worth losing the card


def _is_ours(model: str, part: str, texts: tuple[str, ...]) -> bool:
    """Did the app write that, this version or another one? If not, the person did."""
    known = anki_designs.CARDS if part == "cards" else anki_designs.CSS
    found = anki_designs.fingerprint(*texts)
    return found in known or found == _read(config.ANKI_DESIGN_PATH).get(model, {}).get(part)


def _in_anki(model: str) -> tuple[str, dict[str, tuple[str, ...]]]:
    """What the note type has now: the name of its card (it can be renamed in Anki),
    and its two parts, "cards" (front and back) and "css" (the styling)."""
    cards = invoke("modelTemplates", modelName=model) or {}
    name = CARD if CARD in cards else next(iter(cards), CARD)
    card = cards.get(name) or {}
    css = (invoke("modelStyling", modelName=model) or {}).get("css")
    return name, {"cards": (card.get("Front") or "", card.get("Back") or ""), "css": (css or "",)}


def _ours(layout: str, fields, kind: str = "word") -> dict[str, tuple[str, ...]]:
    return {"cards": templates(layout, fields, kind), "css": (styling(kind),)}


def _write(model: str, name: str, part: str, texts: tuple[str, ...]) -> None:
    if part == "cards":
        front, back = (t or " " for t in texts)       # AnkiConnect skips an empty side
        invoke("updateModelTemplates",
               model={"name": model,
                      "templates": {name: {"Front": front, "Back": back}}})
    else:
        invoke("updateModelStyling",
               model={"name": model, "css": texts[0]})


def _update_design(model: str, ours: dict[str, tuple[str, ...]]) -> None:
    """Our design in the note type, except what the person changed in Anki. Front
    and back go together, as the back repeats the front or not; the styling goes
    apart, so changing one doesn't leave the other without improvements.

    It writes only if it changes: with an edit window open in Anki, AnkiConnect
    rejects the write ("Close the affected editor…") and, as this runs before
    every card, the whole queue got stuck on «enviando N»."""
    name, now = _in_anki(model)
    for part, texts in ours.items():
        new = anki_designs.fingerprint(*texts)
        if anki_designs.fingerprint(*now[part]) != new and _is_ours(model, part, now[part]):
            _write(model, name, part, texts)
            _remember(model, **{part: new})


def _swap_design(model: str, name: str, now: dict, new: dict) -> None:
    """The texts in `new` in place of the ones there, all or none: if Anki stops
    halfway, what was there goes back."""
    tried = []
    try:
        for part, texts in new.items():
            tried.append(part)
            _write(model, name, part, texts)
    except Exception:
        for part in tried:
            with contextlib.suppress(Exception):
                _write(model, name, part, now[part])
        raise


def _keep_designs(kept: dict) -> None:
    config.write_whole(config.ANKI_OWN_DESIGN_PATH, json.dumps(kept, ensure_ascii=False, indent=1))


_FIELD = re.compile(r"\{\{[#^/]?(?:[^{}]*:)?([^{}:]+)\}\}")       # {{Frase}}, {{#Notes}}, {{hint:Notes}}


def design(kind: str = "word") -> dict[str, bool]:
    """For Settings: which parts of the design are the person's and, if none is,
    whether there is one of theirs kept, to go back to."""
    model = model_in_use(kind)
    if model not in (invoke("modelNames") or []):
        return {"cards": False, "css": False, "kept": False}
    theirs = {part: not _is_ours(model, part, texts) for part, texts in _in_anki(model)[1].items()}
    return {**theirs, "kept": not any(theirs.values())
                              and model in _read(config.ANKI_OWN_DESIGN_PATH)}


def use_our_design(layout: str = "reading", kind: str = "word") -> None:
    """Our design in place of the person's, who asked for it in Settings. Theirs is
    saved first, to be able to go back (use_own_design). If it can't be, or Anki
    doesn't let it, nothing changes, and neither does what was saved before."""
    model = ensure_note_type(layout, kind)
    name, now = _in_anki(model)
    theirs = {part: texts for part, texts in now.items() if not _is_ours(model, part, texts)}
    if not theirs:
        return
    fields = invoke("modelFieldNames", modelName=model) or []
    before = _read(config.ANKI_OWN_DESIGN_PATH)
    saved = before.get(model) or {}
    # the one already saved may have more: Anki stopped halfway the last time
    if any(saved.get(part) != list(texts) for part, texts in theirs.items()):
        named = {f.strip() for f in _FIELD.findall("".join(theirs.get("cards", ())))}
        try:
            _keep_designs({**before, model: {
                "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "fields": [f for f in fields if f in named],
                **{part: list(texts) for part, texts in theirs.items()}}})
        except OSError as e:
            raise DesignNotKept(str(e)) from e
    ours = {part: texts for part, texts in _ours(layout, fields, kind).items() if part in theirs}
    try:
        _swap_design(model, name, now, ours)
    except Exception:
        with contextlib.suppress(Exception):      # not sure that theirs is still there: the copy stays
            if _in_anki(model)[1] == now:
                _keep_designs(before)
        raise
    _remember(model, **{part: anki_designs.fingerprint(*texts) for part, texts in ours.items()})


def use_own_design(kind: str = "word") -> None:
    """The reverse of use_our_design: the person's design, as it was. The copy stays."""
    model = model_in_use(kind)
    saved = _read(config.ANKI_OWN_DESIGN_PATH).get(model)
    if not saved:
        raise NoDesignKept()
    if model not in (invoke("modelNames") or []):
        raise NoteTypeGone(model)
    fields = invoke("modelFieldNames", modelName=model) or []
    for field in saved["fields"]:
        if field not in fields:
            raise FieldGone(field)
    name, now = _in_anki(model)
    # they may have changed it again since the page was painted: that one stays
    if all(_is_ours(model, part, texts) for part, texts in now.items()):
        _swap_design(model, name, now, {part: tuple(saved[part]) for part in now if part in saved})


def note_fields(kind: str = "word", japanese: bool = False) -> list[str]:
    return [*(config.NOTE_FIELDS_SENTENCE if kind == "sentence" else config.NOTE_FIELDS),
            *(config.NOTE_FIELDS_READING if japanese else ())]


def ensure_note_type(layout: str = "reading", kind: str = "word", japanese: bool = False) -> str:
    """Create our note type, or sync its templates/styling if it exists
    (so template improvements reach decks created by older versions).
    What the person changed in Anki stays as they left it.
    Returns the model name in use."""
    model = model_in_use(kind)
    fields = note_fields(kind, japanese)
    if model not in (invoke("modelNames") or []):
        front, back = templates(layout, fields, kind)
        invoke("createModel", modelName=model, inOrderFields=fields,
               css=styling(kind),
               cardTemplates=[{"Name": CARD, "Front": front, "Back": back}])
        _remember(model, cards=anki_designs.fingerprint(front, back),
                  css=anki_designs.fingerprint(styling(kind)))
        return model
    # New fields (Definicio, Exemples, Notes) on note types created by earlier
    # versions. If they can't be added (AnkiConnect older than modelFieldAdd,
    # or an edit window left open), the card still goes through, without that
    # field:
    # it would be worse if no card reached Anki at all.
    have = list(invoke("modelFieldNames", modelName=model) or [])
    for field in fields:
        if field not in have:
            try:
                invoke("modelFieldAdd", modelName=model, fieldName=field,
                       index=len(have))
                have.append(field)
            except AnkiError as e:
                failures.warn_once(
                    "anki-field",
                    f"no pude añadir el campo «{field}» al tipo de nota de Anki: "
                    "las tarjetas llegan sin él. Cierra las ventanas de "
                    "edición de Anki y actualiza el complemento AnkiConnect.", e)
    # If Anki rejects it, the card is sent with whatever template is there.
    try:
        _update_design(model, _ours(layout, have, kind))
    except AnkiError as e:
        failures.warn_once(
            "anki-template",
            "no pude actualizar la plantilla de las tarjetas en Anki (¿hay una "
            "ventana de edición abierta?). Se aplicará en el próximo envío.", e)
    return model


def sync_note_types(layout: str = "reading", theirs: dict | None = None) -> None:
    """Our note types, up to date. The one of the words is created if it isn't there, unless
    those cards go to a note type of the person's; the one of the sentences waits for the
    first of them."""
    names = invoke("modelNames") or []
    for kind in CARD_KINDS:
        if model_in_use(kind) in names or (kind == "word" and not _chosen(theirs, kind)):
            ensure_note_type(layout, kind)


def deck_names() -> list[str]:
    return invoke("deckNames") or []


def studied_notes(deck: str, max_cards: int = 50_000) -> list[dict]:
    """Notes in a deck with at least one card already studied, to seed the
    vocabulary you ALREADY know.

    New cards don't count: a freshly downloaded 5,000-word deck says nothing
    about your level. Before, every note was read (and only its first field,
    which in Refold FR1K is the card number).

    Returns [{"model", "fields": {name: (order, value)}, "interval"}], with the
    longest interval of the note's cards in days. While learning, Anki stores
    it in seconds and negative: it counts as 0.
    """
    cids = invoke("findCards", query=f'"deck:{deck}" -is:new') or []
    ivl: dict[int, int] = {}
    for i in range(0, min(len(cids), max_cards), 500):     # in batches
        for c in invoke("cardsInfo", cards=cids[i:i + 500]) or []:
            nid = c.get("note")
            if nid is not None:
                ivl[nid] = max(ivl.get(nid, 0), max(0, int(c.get("interval") or 0)))
    nids = list(ivl)
    out: list[dict] = []
    for i in range(0, len(nids), 200):
        for n in invoke("notesInfo", notes=nids[i:i + 200]) or []:
            fields = n.get("fields") or {}
            out.append({
                "model": n.get("modelName") or "",
                "fields": {k: (int(f.get("order", 0)), f.get("value") or "")
                           for k, f in fields.items()},
                "interval": ivl.get(n.get("noteId"), 0),
            })
    return out


def find_cards(query: str) -> list[int]:
    return invoke("findCards", query=query) or []


def cards_info(card_ids: list[int]) -> list[dict]:
    if not card_ids:
        return []
    return invoke("cardsInfo", cards=card_ids) or []


def note_intervals(note_ids: list[int]) -> dict[int, int]:
    """Max card interval (days) per note id, for status sync."""
    if not note_ids:
        return {}
    out: dict[int, int] = {}
    for i in range(0, len(note_ids), 500):             # in batches
        # by note and not by note type: they can be in several, and in the person's
        cids = invoke("findCards", query="nid:" + ",".join(map(str, note_ids[i:i + 500])))
        for info in (invoke("cardsInfo", cards=cids) or []) if cids else []:
            nid = info.get("note")
            out[nid] = max(out.get(nid, 0), int(info.get("interval") or 0))
    return out


def media_path(name: str | None) -> Path | None:
    """Where a card's audio or image is. Only a plain file name inside our media
    folder: the name can come from a guest's browser, and "../x" or "/x" would
    put any file of this computer in the card."""
    if not name or not re.fullmatch(r"\w[\w.-]*", name):
        return None
    return config.MEDIA_DIR / name


def build_note(card: dict, deck: str, model: str | None = None) -> dict:
    # Anki's fields are HTML and these are plain text, written by whoever made the
    # book, the subtitles or the video. Definicio, Exemples and Notes come escaped.
    def text(value) -> str:
        return html.escape(value or "", quote=False)
    kind = _kind(card)
    fields = {
        # Paraula is the first field: if it is empty Anki rejects the note
        # ("cannot create note because it is empty") and, as sending stops
        # at the first error, the whole queue stayed stuck on «enviando N».
        # The lemma is always there.
        "Paraula": text(card["paraula"] or card.get("lema")),
        "ParaulaES": text(card["paraula_es"]),
        "Frase": text(card["frase"]),
        "FraseES": text(card["frase_es"]),
        "Audio": f"[sound:{card['audio_file']}]" if card.get("audio_file") else "",
        "Imatge": f'<img src="{card["image_file"]}">' if card.get("image_file") else "",
        "Font": text(card.get("font")),
        "Freq": text(card.get("freq_rank")),
        "Definicio": card.get("definicio") or "",
        "Exemples": card.get("exemples") or "",
        "Notes": card.get("notes") or "",
    }
    if kind == "sentence":
        fields["Frase"] = notetypes.mark(card["frase"] or "", card["paraula"] or "") or fields["Paraula"]
        fields = {f: fields[f] for f in config.NOTE_FIELDS_SENTENCE}
    fields |= readings.on_card(card)
    return {
        "deckName": deck,
        "modelName": model or (config.NOTE_TYPE_SENTENCE if kind == "sentence" else config.NOTE_TYPE),
        "fields": fields,
        "options": {"allowDuplicate": False},
        "tags": ["lingua-miner"],
    }


def _kind(card: dict) -> str:
    return card.get("kind") or "word"


# `theirs`, below, is the note_types setting: {"use": {kind of card: name of a note type of the
# person's, or ""}, "fields": {kind: {name: its places (notetypes.py)}}}. Those of a note type
# they no longer use stay: the cards that went there are still in it.

def _chosen(theirs: dict | None, kind: str) -> str:
    return ((theirs or {}).get("use") or {}).get(kind) or ""


def places_of(model: str, theirs: dict | None, kind: str) -> dict[str, str] | None:
    """Where things go in this note type, if it is one of the person's."""
    return ((theirs or {}).get("fields") or {}).get(kind, {}).get(model)


def note_now(note_id: int) -> tuple[str, dict[str, str]]:
    """(its note type, {field: what it has}) of a note, as it is in Anki now."""
    n = (invoke("notesInfo", notes=[note_id]) or [{}])[0] or {}
    return n.get("modelName") or "", {k: f["value"] for k, f in (n.get("fields") or {}).items()}


def notes_without_audio(note_ids: list[int], theirs: dict | None = None) -> set[int]:
    """Those of these notes with nothing where the audio goes. One that was deleted, or
    whose note type has no place for it, isn't among them."""
    out = set()
    for n in invoke("notesInfo", notes=note_ids) or []:
        if not n:
            continue
        places = [p for k in CARD_KINDS if (p := places_of(n.get("modelName") or "", theirs, k)) is not None]
        found = [n["fields"][f]["value"] for f in ({p.get("audio") for p in places} or {"Audio"}) if f in n["fields"]]
        # a field of theirs can have other things besides the audio
        if found and not any("[sound:" in v if places else v.strip() for v in found):
            out.add(n["noteId"])
    return out


def add_notes(note_id: int, notes: str, theirs: dict | None = None, kind: str = "word") -> bool:
    """Puts the notes of a card into the note it already has, if it says nothing there:
    what the person wrote in Anki stays. True if they are in it."""
    model, now = note_now(note_id)
    places = places_of(model, theirs, kind)
    field = "Notes" if places is None else places.get("notes")
    if field not in now:
        return False
    fields = {field: notes}
    if now[field].strip():
        if not places or list(places.values()).count(field) == 1:
            return False
        fields = notetypes.add({"Notes": notes}, places, now)       # a shared field
    if fields:
        invoke("updateNoteFields", note={"id": note_id, "fields": fields})
    return True


def ensure_deck(deck: str) -> None:
    """Creates the deck if it isn't there yet: AnkiConnect does not on adding a note."""
    if deck not in (invoke("deckNames") or []):
        invoke("createDeck", deck=deck)


def _searched(text: str) -> str:
    """As it goes inside quotes in a search of Anki's."""
    return re.sub(r'([\\"*_:])', r"\\\1", text)


def _check_duplicate(note: dict, kind: str, word: str, sentence: str) -> None:
    """Anki takes for a duplicate the note whose first field is already in another one. That
    is right when it is the word, on the cards of a word. If it is the sentence, the second
    word of a sentence would be refused; and on the cards of a sentence, the second sentence
    of a word. So it is looked at here: the same word and, on those, in the same sentence.
    `word` and `sentence` are the fields they are in."""
    fields = note["fields"]
    if not fields.get(word) or (kind == "word" and next(iter(fields)) == word):
        return
    note["options"]["allowDuplicate"] = True
    same = [word] + ([sentence] if kind == "sentence" and sentence in fields else [])
    found = invoke("findNotes", query=f'"note:{_searched(note["modelName"])}" '
                                      f'"{_searched(word)}:{_searched(fields[word])}"') or []
    for n in (invoke("notesInfo", notes=found) or []) if found else []:
        if n and all((n["fields"].get(f) or {}).get("value") == fields[f] for f in same):
            raise AnkiError("cannot create note because it is a duplicate")


def _their_note(card: dict, deck: str, name: str, theirs: dict) -> dict:
    """The card as a note of theirs. Nothing of the note type is written: if it isn't as it
    was when they chose it, they are told instead of getting cards with holes."""
    if name not in (invoke("modelNames") or []):
        raise NoteTypeGone(name)
    places = places_of(name, theirs, _kind(card)) or {}
    fields = invoke("modelFieldNames", modelName=name) or []
    for field in places.values():
        if field and field not in fields:
            raise FieldGone(field)
    note = build_note(card, deck, name)
    if any(note["fields"].get(f) and places.get(w) for w, f in (("word_reading", "Lectura"), ("sentence_reading", "FraseLectura"))):
        note["fields"] = notetypes.readings_for(note["fields"], places, invoke("modelTemplates", modelName=name) or {})
    filled = notetypes.fill(note["fields"], places, fields, _kind(card))
    # in the order they have there: the first one is the one Anki looks at
    note["fields"] = {f: filled[f] for f in fields if f in filled}
    return note


def send_card(card: dict, deck: str, layout: str = "reading", theirs: dict | None = None) -> int:
    """Upload media + note. Raises AnkiError/requests errors if Anki is down, and
    NoteTypeGone or FieldGone if it can't go to the note type they chose."""
    kind = _kind(card)
    chosen = _chosen(theirs, kind)
    if chosen:
        note = _their_note(card, deck, chosen, theirs)
        places = places_of(chosen, theirs, kind) or {}
        alone = [f for f in places.values() if list(places.values()).count(f) == 1]
        word, sentence = (f if (f := places.get(what)) in alone else "" for what in ("word", "sentence"))
    else:
        note = build_note(card, deck, model_in_use(kind))
        ensure_note_type(layout, kind, "Lectura" in note["fields"])
        word, sentence = "Paraula", "Frase"
    _check_duplicate(note, kind, word, sentence)
    ensure_deck(deck)
    _store_media(card)
    return invoke("addNote", note=note)


def _store_media(card: dict) -> None:
    for key in ("audio_file", "image_file"):
        path = media_path(card.get(key))
        if path and path.exists():
            invoke("storeMediaFile", filename=path.name,
                   data=base64.b64encode(path.read_bytes()).decode())


def update_media(card: dict, theirs: dict | None = None, old_image: str = "") -> None:
    """The card's audio and image, into the note it already has. The rest of the
    note isn't touched: it may have been edited in Anki."""
    _store_media(card)
    ours = build_note(card, "")["fields"]
    fields = {k: ours[k] for k in ("Audio", "Imatge") if ours[k]}
    if any(((theirs or {}).get("fields") or {}).values()):
        model, now = note_now(card["anki_note_id"])
        places = places_of(model, theirs, _kind(card))
        if places is not None:
            before = build_note({**card, "image_file": old_image}, "")["fields"]["Imatge"]
            fields = notetypes.add(fields, places, now, {"Imatge": before})
    if fields:
        invoke("updateNoteFields", note={"id": card["anki_note_id"], "fields": fields})
