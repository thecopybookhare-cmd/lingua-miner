"""Export cards to .apkg, for people who don't use AnkiConnect.

Creating cards required Anki open with the AnkiConnect add-on: exactly the two
steps that, going by the reviews across the whole category, put people off.
A .apkg is imported by opening it in desktop Anki, AnkiDroid or AnkiMobile,
with no add-ons.

Same note type, fields and templates that anki.py creates through AnkiConnect,
so that a card looks the same whichever way it arrives.
"""
import hashlib
from pathlib import Path

import genanki

from . import anki, config

# Fixed identifiers: Anki recognises the note type and the deck from one export
# to the next, and each note carries a guid derived from the card id, so
# importing the same .apkg twice updates instead of duplicating.
MODEL_ID = 1874263951
MODEL_ID_SENTENCE = 1874263952
JAPANESE = 2                            # added to them: with two fields more it is another note type


def _model(layout: str = "reading", kind: str = "word", japanese: bool = False) -> genanki.Model:
    fields = anki.note_fields(kind, japanese)
    front, back = anki.templates(layout, fields, kind)
    sentence = kind == "sentence"
    return genanki.Model(
        (MODEL_ID_SENTENCE if sentence else MODEL_ID) + JAPANESE * japanese,
        (config.NOTE_TYPE_SENTENCE if sentence else config.NOTE_TYPE) + " Japanese" * japanese,
        fields=[{"name": f} for f in fields],
        templates=[{"name": "Card 1", "qfmt": front, "afmt": back}],
        css=anki.styling(kind))


def deck_id(name: str) -> int:
    return int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:8], 16)


def guid(card_id: str) -> str:
    return genanki.guid_for("lingua-miner", card_id)


def build(cards: list[dict], deck_name: str, dest: Path,
          layout: str = "reading", deck_for=None) -> int:
    """Writes the .apkg to `dest` with its audio and images. Returns how many
    notes it holds. A media file no longer on disk is left out: the card still
    goes, as AnkiConnect would do.

    `deck_for(card)` splits into decks (one per language); without it, all go
    to `deck_name`."""
    models: dict[tuple[str, bool], genanki.Model] = {}
    decks: dict[str, genanki.Deck] = {}
    media = []
    for c in cards:
        name = (deck_for(c) if deck_for else None) or deck_name
        deck = decks.setdefault(name, genanki.Deck(deck_id(name), name))
        fields = anki.build_note(c, name)["fields"]
        which = (c.get("kind") or "word", "Lectura" in fields)
        if which not in models:
            models[which] = _model(layout, *which)
        deck.add_note(genanki.Note(model=models[which], guid=guid(c["id"]), tags=["lingua-miner"],
                                   fields=list(fields.values())))
        for key in ("audio_file", "image_file"):
            path = anki.media_path(c.get(key))
            if path and path.is_file():
                media.append(str(path))
    pkg = genanki.Package(list(decks.values()) or genanki.Deck(deck_id(deck_name), deck_name))
    pkg.media_files = media
    pkg.write_to_file(str(dest))
    return len(cards)
