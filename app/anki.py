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

from . import anki_designs, config, failures


class AnkiError(Exception):
    pass


# Why a design of the person can't be put away or put back (the buttons in Settings)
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


# After changing the design of the cards: python scripts/anki_designs.py (anki_designs.py)
CARD_CSS = """.card { font-family: -apple-system, sans-serif; font-size: 22px;
text-align: center; color: #222; background: #fdfdfd; }
.front { font-size: 34px; font-weight: 700; }
.frase { margin-top: 12px; } .es { color: #666; font-size: 18px; }
.font { color: #999; font-size: 13px; margin-top: 10px; }
.def { color: #888; font-size: 15px; font-style: italic; margin-top: 8px; }
.ex { color: #555; font-size: 16px; margin-top: 10px; }
.notes { font-size: 16px; margin-top: 10px; padding-top: 8px;
  border-top: 1px dashed #bbb; }
img { max-width: 90%; border-radius: 8px; margin-top: 10px; }"""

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

CARD_LAYOUTS = ("reading", "listening")
CARD = "Card 1"             # the name of the note type's only card


def templates(layout: str = "reading", fields=None) -> tuple[str, str]:
    """(front, back) of the template according to the card_layout setting.

    `fields` are the fields the note type has (None: all of them). Optional
    ones that are missing are removed from the template: one that names a field
    the note type lacks shows an error on every card
    ("{{Definicio}}: field not found")."""
    front, back = (LISTEN_FRONT, LISTEN_BACK) if layout == "listening" else (FRONT, BACK)
    for name, block in OPTIONAL.items():
        if fields is not None and name not in fields:
            back = back.replace(block + "\n", "")
    return front, back


def model_in_use() -> str:
    """Name of the model in the user's Anki. Earlier installs created
    "CatalaMiner"; if it exists (and the new one does not) it is still used, so
    as not to split the collection into two note types."""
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


def _ours(layout: str, fields) -> dict[str, tuple[str, ...]]:
    return {"cards": templates(layout, fields), "css": (CARD_CSS,)}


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


def design() -> dict[str, bool]:
    """For Settings: which parts of the design are the person's and, if none is,
    whether there is one of theirs kept, to go back to."""
    model = model_in_use()
    if model not in (invoke("modelNames") or []):
        return {"cards": False, "css": False, "kept": False}
    theirs = {part: not _is_ours(model, part, texts) for part, texts in _in_anki(model)[1].items()}
    return {**theirs, "kept": not any(theirs.values())
                              and model in _read(config.ANKI_OWN_DESIGN_PATH)}


def use_our_design(layout: str = "reading") -> None:
    """Our design in place of the person's, who asked for it in Settings. Theirs is
    saved first, to be able to go back (use_own_design). If it can't be, or Anki
    doesn't let it, nothing changes, and neither does what was saved before."""
    model = ensure_note_type(layout)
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
    ours = {part: texts for part, texts in _ours(layout, fields).items() if part in theirs}
    try:
        _swap_design(model, name, now, ours)
    except Exception:
        with contextlib.suppress(Exception):      # not sure that theirs is still there: the copy stays
            if _in_anki(model)[1] == now:
                _keep_designs(before)
        raise
    _remember(model, **{part: anki_designs.fingerprint(*texts) for part, texts in ours.items()})


def use_own_design() -> None:
    """The reverse of use_our_design: the person's design, as it was. The copy stays."""
    model = model_in_use()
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


def ensure_note_type(layout: str = "reading") -> str:
    """Create the note type, or sync its templates/styling if it exists
    (so template improvements reach decks created by older versions).
    What the person changed in Anki stays as they left it.
    Returns the model name in use."""
    model = model_in_use()
    if model not in (invoke("modelNames") or []):
        front, back = templates(layout)
        invoke("createModel", modelName=model,
               inOrderFields=config.NOTE_FIELDS, css=CARD_CSS,
               cardTemplates=[{"Name": CARD, "Front": front, "Back": back}])
        _remember(model, cards=anki_designs.fingerprint(front, back),
                  css=anki_designs.fingerprint(CARD_CSS))
        return model
    # New fields (Definicio, Exemples, Notes) on note types created by earlier
    # versions. If they can't be added (AnkiConnect older than modelFieldAdd,
    # or an edit window left open), the card still goes through, without that
    # field:
    # it would be worse if no card reached Anki at all.
    have = list(invoke("modelFieldNames", modelName=model) or [])
    for field in config.NOTE_FIELDS:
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
        _update_design(model, _ours(layout, have))
    except AnkiError as e:
        failures.warn_once(
            "anki-template",
            "no pude actualizar la plantilla de las tarjetas en Anki (¿hay una "
            "ventana de edición abierta?). Se aplicará en el próximo envío.", e)
    return model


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
    card_ids = invoke("findCards",
                      query=f'"note:{model_in_use()}"')
    infos = invoke("cardsInfo", cards=card_ids) or []
    out: dict[int, int] = {}
    wanted = set(note_ids)
    for info in infos:
        nid = info.get("note")
        if nid in wanted:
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
    return {
        "deckName": deck,
        "modelName": model or config.NOTE_TYPE,
        "fields": {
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
        },
        "options": {"allowDuplicate": False},
        "tags": ["lingua-miner"],
    }


def notes_without_audio(note_ids: list[int]) -> set[int]:
    """Those of these notes whose Audio field is empty. One that was deleted, or
    whose note type has no such field, isn't among them."""
    return {n["noteId"] for n in invoke("notesInfo", notes=note_ids) or []
            if n and "Audio" in n["fields"] and not n["fields"]["Audio"]["value"].strip()}


def add_notes(note_id: int, notes: str) -> bool:
    """Puts the notes of a card into the note it already has, if it says nothing there:
    what the person wrote in Anki stays. True if they are in it."""
    info = (invoke("notesInfo", notes=[note_id]) or [{}])[0]
    now = ((info or {}).get("fields") or {}).get("Notes")
    if now is None or now["value"].strip():
        return False
    invoke("updateNoteFields", note={"id": note_id, "fields": {"Notes": notes}})
    return True


def ensure_deck(deck: str) -> None:
    """Creates the deck if it isn't there yet: AnkiConnect does not on adding a note."""
    if deck not in (invoke("deckNames") or []):
        invoke("createDeck", deck=deck)


def send_card(card: dict, deck: str, layout: str = "reading") -> int:
    """Upload media + note. Raises AnkiError/requests errors if Anki is down."""
    model = ensure_note_type(layout)
    ensure_deck(deck)
    _store_media(card)
    return invoke("addNote", note=build_note(card, deck, model))


def _store_media(card: dict) -> None:
    for key in ("audio_file", "image_file"):
        path = media_path(card.get(key))
        if path and path.exists():
            invoke("storeMediaFile", filename=path.name,
                   data=base64.b64encode(path.read_bytes()).decode())


def update_media(card: dict) -> None:
    """The card's audio and image, into the note it already has. The rest of the
    note isn't touched: it may have been edited in Anki."""
    _store_media(card)
    fields = build_note(card, "")["fields"]
    invoke("updateNoteFields", note={"id": card["anki_note_id"], "fields": {
        k: fields[k] for k in ("Audio", "Imatge") if fields[k]}})
