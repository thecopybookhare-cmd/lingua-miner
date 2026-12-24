"""Read word lists exported by other tools.

Whoever comes from Migaku, jpdb, LingQ or an Anki deck already knows thousands
of words. If the app marks them all as new, the first video comes out entirely
red and the recommendation is useless: exactly the moment at which a tool gets
abandoned.

**There is no per-format support, and that is on purpose.** I don't have real
exports from Migaku or jpdb to verify their schemas, and saying "compatible with
Migaku" without having tried it would be lying. What there is is a tolerant
reader that recognises the FOUR SHAPES in which all of them store a list: plain
text, CSV/TSV, JSON of strings and JSON of objects. If a tool changes its format
tomorrow, this will probably still read it.
"""
import csv
import io
import json
import re

# Headers that usually hold the word in a CSV. In order of preference:
# "word" beats "expression" if both are there.
_COLS = ("word", "vocab", "vocabulary", "term", "expression", "lemma",
         "headword", "spelling", "front", "palabra", "kanji", "reading")

# Statuses that mean "I do NOT know this": if the file has a status column, it
# makes no sense to import as known what is marked new. "learning" is in here on
# purpose: whoever is learning a word doesn't know it, and marking it known would
# take it out of the recommendations just when they are most needed. Restoring
# statuses as they were is what /api/words/import does.
_NOT_KNOWN = {"new", "unknown", "nuevo", "nueva", "0", "never-forget-no",
              "ignore", "ignored", "suspended", "blacklisted",
              "learning", "aprendiendo", "aprenent", "tracking"}
_STATUS_COLS = ("status", "state", "known", "estado", "card_state")


def _clean(w: str) -> str:
    w = (w or "").strip().strip('"\'' + "﻿")
    # exports usually have "word (note)" or "word [reading]"
    w = re.sub(r"\s*[\(\[（【].*?[\)\]）】]\s*$", "", w)
    return w.strip()


def _from_json(data) -> list[str]:
    out: list[str] = []
    if isinstance(data, dict):
        # {"statuses": {...}}: our own export
        for k in ("statuses", "words", "vocabulary", "terms", "cards", "data"):
            if k in data:
                return _from_json(data[k])
        # {"palabra": "known", ...}
        for k, v in data.items():
            if isinstance(v, str) and v.lower() in _NOT_KNOWN:
                continue
            out.append(str(k))
        return out
    if isinstance(data, list):
        for item in data:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                estado = next((str(item[c]).lower() for c in _STATUS_COLS
                               if c in item), "")
                if estado in _NOT_KNOWN:
                    continue
                for c in _COLS:
                    if item.get(c):
                        out.append(str(item[c]))
                        break
    return out


def _from_table(text: str) -> list[str]:
    """CSV or TSV. Picks the word column by header; if there is no recognisable
    header, uses the first one."""
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if "\t" in sample else csv.excel
    filas = list(csv.reader(io.StringIO(text), dialect))
    if not filas:
        return []
    cabecera = [c.strip().lower().lstrip("﻿") for c in filas[0]]
    i_word = next((cabecera.index(c) for c in _COLS if c in cabecera), None)
    i_est = next((cabecera.index(c) for c in _STATUS_COLS if c in cabecera), None)
    cuerpo = filas[1:] if i_word is not None or i_est is not None else filas
    if i_word is None:
        i_word = 0
    out = []
    for fila in cuerpo:
        if len(fila) <= i_word:
            continue
        if i_est is not None and len(fila) > i_est:
            if fila[i_est].strip().lower() in _NOT_KNOWN:
                continue
        out.append(fila[i_word])
    return out


def parse(raw: bytes | str) -> list[str]:
    """Words from an exported file, whatever its shape.

    Returns the strings as they are (not lemmatised): the importer takes care of
    that, with the active language's model.
    """
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
    text = text.lstrip("﻿").strip()
    if not text:
        return []

    crudas: list[str] = []
    if text[0] in "[{":
        try:
            crudas = _from_json(json.loads(text))
        except Exception:
            crudas = []
    if not crudas and re.search(r"[,;\t|]", text.split("\n", 1)[0]):
        try:
            crudas = _from_table(text)
        except Exception:
            crudas = []
    if not crudas:                       # plain text, one per line
        crudas = text.splitlines()

    vistas: set[str] = set()
    out: list[str] = []
    for w in crudas:
        w = _clean(str(w))
        # comments and stray header lines aren't vocabulary
        if not w or w.startswith("#") or w.lower() in _COLS:
            continue
        clave = w.lower()
        if clave in vistas:
            continue
        vistas.add(clave)
        out.append(w)
    return out
