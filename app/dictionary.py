"""Apertium bidix (spa-cat) as a ca->es sense dictionary.

The bidix is downloaded once from GitHub (config.BIDIX_URL) and parsed as
plain XML — Apertium itself is never installed. <l> = Spanish, <r> = Catalan.
"""
import io
import xml.etree.ElementTree as ET

import requests

from . import config

_BIDIX_PATH = config.MODELS_DIR / "apertium-spa-cat.dix"


def _collect(el, parts: list[str]):
    parts.append(el.text or "")
    for child in el:
        if child.tag in ("b", "j"):
            parts.append(" ")
        elif child.tag in ("s", "v", "par"):
            pass
        else:
            _collect(child, parts)
        parts.append(child.tail or "")


def _side_text(el) -> str:
    """Text of <l>/<r>: <b/>/<j/> are spaces; <s>/<v> are grammar symbols
    (no surface text); <g> groups nest and are recursed into."""
    parts: list[str] = []
    _collect(el, parts)
    return " ".join("".join(parts).split())


def _first_symbol(el) -> str:
    s = el.find("s")
    return s.get("n", "") if s is not None else ""


def parse_bidix(xml_text: str, src: str = "r") -> dict[str, list[tuple[str, str]]]:
    """Return {source_lemma_lower: [(spanish, pos), ...]} in the order of the file, but with
    what is only for translating the other way at the end.

    ``src`` says which side of the pair holds the source language (the one
    being looked up): "r" for apertium-spa-cat (<l>=spa, <r>=cat → cat→spa)
    and "l" for apertium-fra-spa (<l>=fra, <r>=spa → fra→spa). Spanish (the
    target) is always the other side.
    """
    return read_bidix(io.StringIO(xml_text), src)


def read_bidix(file, src: str = "r") -> dict[str, list[tuple[str, str]]]:
    """The same, from an open file and entry by entry: the whole tree of a
    dictionary took 127 MB more than what is kept of it."""
    index: dict[str, list[tuple[str, str]]] = {}
    last: list[tuple[str, tuple[str, str]]] = []
    around: list = []                  # the elements still open, outermost first
    for event, e in ET.iterparse(file, events=("start", "end")):
        if event == "start":
            around.append(e)
            continue
        around.pop()
        if e.tag != "e":
            continue
        entry = _entry(e, src)
        if entry and e.get("r") == ("RL" if src == "l" else "LR"):
            last.append(entry)         # «henchido» → «ple», and not «ple» → «henchido»
        elif entry:
            bucket = index.setdefault(entry[0], [])
            if entry[1] not in bucket:
                bucket.append(entry[1])
        if around:
            around[-1].clear()         # already read: off its parent and out
    for key, sense in last:
        if sense not in (bucket := index.setdefault(key, [])):
            bucket.append(sense)
    return index


def _entry(e, src: str) -> tuple[str, tuple[str, str]] | None:
    p = e.find("p")
    if p is None:
        return None
    left, right = p.find("l"), p.find("r")
    if left is None or right is None:
        return None
    key_el, val_el = (left, right) if src == "l" else (right, left)
    # «vela_cirio»: which «vela» it is, for the translator of Apertium
    key, es = (_side_text(side).partition("_")[0] for side in (key_el, val_el))
    return (key.lower(), (es, _first_symbol(val_el))) if key and es else None


class Dictionary:
    def __init__(self, index: dict[str, list[tuple[str, str]]]):
        self._index = index

    @property
    def empty(self) -> bool:
        return not self._index

    def lookup(self, term: str) -> list[tuple[str, str]]:
        return self._index.get(term.strip().lower(), [])

    def translations(self) -> list[tuple[str, str]]:
        """[(translation, part of speech)] of all the entries."""
        return [x for senses in self._index.values() for x in senses]

    def phrases(self) -> list[tuple[str, str]]:
        """[(entry, part of speech)] of the ones with several words."""
        return [(k, v[0][1]) for k, v in self._index.items() if " " in k]


def load() -> Dictionary:
    """Load from disk cache, downloading the bidix on first use."""
    from . import languages
    prof = languages.profile()
    path = config.MODELS_DIR / prof["bidix_file"]
    if not path.exists():
        if not prof.get("bidix_url"):
            return Dictionary({})
        resp = requests.get(prof["bidix_url"], timeout=60)
        resp.raise_for_status()
        config.write_whole(path, resp.text)
    try:
        with path.open(encoding="utf-8") as f:
            return Dictionary(read_bidix(f, src=prof.get("bidix_src", "r")))
    except ET.ParseError:
        # cut halfway by an earlier version: set aside, so that Download brings it
        if prof.get("bidix_url"):
            path.replace(path.with_name(path.name + ".bad"))
        raise
