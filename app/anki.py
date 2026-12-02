"""AnkiConnect client with port auto-discovery.

AnkiConnect defaults to 8765, but another local service may squat that
port (it answers HTTP but not the AnkiConnect JSON shape). We probe the
candidate ports, remember the first real AnkiConnect, and expose a
diagnosis so the UI can tell the user exactly what is wrong.
"""
import base64
import socket

import requests

from . import config, failures


class AnkiError(Exception):
    pass


_PORT: int | None = None  # discovered AnkiConnect port


def _url(port: int) -> str:
    return f"http://{config.ANKI_HOST}:{port}"


def _port_open(port: int) -> bool:
    """¿Escucha algo en ese puerto? Comprobación TCP con límite corto.

    En Windows, conectar a un puerto local cerrado no falla al instante: el
    sistema reintenta y tarda segundos. Con tres puertos candidatos y requests
    esperando hasta 3 s cada uno, /api/health tardaba varios segundos en un
    Windows sin Anki abierto (lo destapó install-test), y el HEALTHCHECK de
    Docker solo le da 5. Un AnkiConnect que escucha acepta en milisegundos."""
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
    # La caché solo vale si coincide con el puerto pedido. Antes se devolvía
    # siempre: /api/health sondeaba sin puerto, se quedaba con el primer
    # AnkiConnect que contestara, y a partir de ahí un anki_port puesto a mano
    # se ignoraba y las tarjetas acababan en otro Anki.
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
    """Una petición AnkiConnect entera (con su versión y su key) al Anki de
    verdad, y su respuesta tal cual. Para el puente de asbplayer (ankiproxy).
    El plazo es largo: un clip animado de la frase pesa varios MB."""
    port, _ = find_port(preferred)
    if port is None:
        raise AnkiError("anki-down")
    r = requests.post(_url(port), json=payload, timeout=60)
    return r.json()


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
# La definición del Wikcionario solo cuando la hay (las frases no tienen).
DEF = """{{#Definicio}}<div class="def">{{Definicio}}</div>{{/Definicio}}"""
# Otras frases de tus vídeos con la misma palabra, y lo que quieras apuntar.
EX = """{{#Exemples}}<div class="ex">{{Exemples}}</div>{{/Exemples}}"""
NOTES = """{{#Notes}}<div class="notes">{{Notes}}</div>{{/Notes}}"""
# Campos que un tipo de nota de una versión anterior puede no tener todavía
OPTIONAL = {"Definicio": DEF, "Exemples": EX, "Notes": NOTES}
EXTRA = DEF + "\n" + EX + "\n" + NOTES + "\n"
BACK = """{{FrontSide}}<hr id=answer>
<div class="es">{{ParaulaES}}</div>
<div class="es">{{FraseES}}</div>
""" + EXTRA + """<div class="font">{{Font}} · {{Freq}}</div>"""

# Para entrenar el oído: delante solo la escena y el audio, sin texto; la
# palabra, la frase y las traducciones van detrás.
LISTEN_FRONT = """{{Imatge}}<br>{{Audio}}"""
LISTEN_BACK = """{{FrontSide}}<hr id=answer>
<div class="front">{{Paraula}}</div>
<div class="frase">{{Frase}}</div>
<div class="es">{{ParaulaES}}</div>
<div class="es">{{FraseES}}</div>
""" + EXTRA + """<div class="font">{{Font}} · {{Freq}}</div>"""

CARD_LAYOUTS = ("reading", "listening")


def templates(layout: str = "reading", fields=None) -> tuple[str, str]:
    """(anverso, reverso) de la plantilla según el ajuste card_layout.

    `fields` son los campos que tiene el tipo de nota (None: todos). Los
    opcionales que falten se quitan de la plantilla: una que nombra un campo
    que el tipo de nota no tiene enseña un error en cada tarjeta
    («{{Definicio}}: field not found»)."""
    front, back = (LISTEN_FRONT, LISTEN_BACK) if layout == "listening" else (FRONT, BACK)
    for name, block in OPTIONAL.items():
        if fields is not None and name not in fields:
            back = back.replace(block + "\n", "")
    return front, back


def model_in_use() -> str:
    """Nombre del modelo en el Anki del usuario. Las instalaciones previas
    crearon «CatalaMiner»; si existe (y no el nuevo) se sigue usando para
    no partir la colección en dos tipos de nota."""
    names = invoke("modelNames") or []
    if config.NOTE_TYPE not in names and config.NOTE_TYPE_LEGACY in names:
        return config.NOTE_TYPE_LEGACY
    return config.NOTE_TYPE


def ensure_note_type(layout: str = "reading") -> str:
    """Create the note type, or sync its templates/styling if it exists
    (so template improvements reach decks created by older versions).
    Returns the model name in use."""
    model = model_in_use()
    if model not in (invoke("modelNames") or []):
        front, back = templates(layout)
        invoke("createModel", modelName=model,
               inOrderFields=config.NOTE_FIELDS, css=CARD_CSS,
               cardTemplates=[{"Name": "Card 1", "Front": front, "Back": back}])
        return model
    # Campos nuevos (Definicio, Exemples, Notes) en tipos de nota creados por
    # versiones previas. Si no se puede añadir (AnkiConnect anterior a
    # modelFieldAdd, o una ventana de edición abierta), la tarjeta sale igual,
    # sin ese campo:
    # peor sería que ninguna tarjeta llegara a Anki.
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
    front, back = templates(layout, fields=have)
    # Escribir solo si cambia: con una ventana de edición abierta en Anki,
    # AnkiConnect rechaza la escritura («Close the affected editor…») y, como
    # esto va antes de cada tarjeta, la cola entera se quedaba en «enviando N».
    # Y si aun así la rechaza, la tarjeta se manda con la plantilla que haya.
    try:
        current = (invoke("modelTemplates", modelName=model) or {}).get("Card 1") or {}
        if current.get("Front") != front or current.get("Back") != back:
            invoke("updateModelTemplates",
                   model={"name": model,
                          "templates": {"Card 1": {"Front": front, "Back": back}}})
        if (invoke("modelStyling", modelName=model) or {}).get("css") != CARD_CSS:
            invoke("updateModelStyling",
                   model={"name": model, "css": CARD_CSS})
    except AnkiError as e:
        failures.warn_once(
            "anki-template",
            "no pude actualizar la plantilla de las tarjetas en Anki (¿hay una "
            "ventana de edición abierta?). Se aplicará en el próximo envío.", e)
    return model


def deck_names() -> list[str]:
    return invoke("deckNames") or []


def deck_words(deck: str, max_notes: int = 5000) -> list[str]:
    """Palabras del anverso de las notas de un mazo.

    Para sembrar el vocabulario que YA estudias en Anki: se lee solo el primer
    campo (el anverso suele ser la palabra/expresión), se limpia el HTML y se
    descartan las entradas largas (frases enteras, no vocabulario)."""
    import html
    import re
    ids = invoke("findNotes", query=f'"deck:{deck}"') or []
    words: list[str] = []
    for i in range(0, min(len(ids), max_notes), 200):     # por lotes
        for n in invoke("notesInfo", notes=ids[i:i + 200]) or []:
            fields = n.get("fields") or {}
            if not fields:
                continue
            first = min(fields.values(), key=lambda f: f.get("order", 0))
            raw = html.unescape(re.sub(r"<[^>]+>", " ", first.get("value") or ""))
            raw = re.sub(r"\[sound:[^\]]*\]", " ", raw).strip()
            if raw and len(raw) <= 40 and len(raw.split()) <= 3:
                words.append(raw)
    return words


def studied_notes(deck: str, max_cards: int = 50_000) -> list[dict]:
    """Notas de un mazo con alguna tarjeta ya estudiada, para sembrar el
    vocabulario que YA sabes.

    Las tarjetas nuevas no cuentan: un mazo de 5.000 palabras recién bajado
    no dice nada de tu nivel. Antes se leían todas las notas (y solo su primer
    campo, que en Refold FR1K es el número de la tarjeta).

    Devuelve [{"model", "fields": {nombre: (orden, valor)}, "interval"}], con
    el intervalo mayor de las tarjetas de la nota en días. En aprendizaje
    Anki lo guarda en segundos y negativo: cuenta como 0.
    """
    cids = invoke("findCards", query=f'"deck:{deck}" -is:new') or []
    ivl: dict[int, int] = {}
    for i in range(0, min(len(cids), max_cards), 500):     # por lotes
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


def build_note(card: dict, deck: str, model: str | None = None) -> dict:
    return {
        "deckName": deck,
        "modelName": model or config.NOTE_TYPE,
        "fields": {
            # Paraula es el primer campo: si va vacío Anki rechaza la nota
            # («cannot create note because it is empty») y, como el envío se
            # para en el primer error, la cola entera quedaba atascada en
            # «enviando N». El lema siempre está.
            "Paraula": card["paraula"] or card.get("lema") or "",
            "ParaulaES": card["paraula_es"] or "",
            "Frase": card["frase"] or "",
            "FraseES": card["frase_es"] or "",
            "Audio": f"[sound:{card['audio_file']}]" if card.get("audio_file") else "",
            "Imatge": f'<img src="{card["image_file"]}">' if card.get("image_file") else "",
            "Font": card.get("font") or "",
            "Freq": card.get("freq_rank") or "",
            "Definicio": card.get("definicio") or "",
            "Exemples": card.get("exemples") or "",
            "Notes": card.get("notes") or "",
        },
        "options": {"allowDuplicate": False},
        "tags": ["lingua-miner"],
    }


def ensure_deck(deck: str) -> None:
    """Crea el mazo si aún no está: AnkiConnect no lo crea al añadir la nota."""
    if deck not in (invoke("deckNames") or []):
        invoke("createDeck", deck=deck)


def send_card(card: dict, deck: str, layout: str = "reading") -> int:
    """Upload media + note. Raises AnkiError/requests errors if Anki is down."""
    model = ensure_note_type(layout)
    ensure_deck(deck)
    for key in ("audio_file", "image_file"):
        name = card.get(key)
        if name:
            path = config.MEDIA_DIR / name
            if path.exists():
                invoke("storeMediaFile", filename=name,
                       data=base64.b64encode(path.read_bytes()).decode())
    return invoke("addNote", note=build_note(card, deck, model))
