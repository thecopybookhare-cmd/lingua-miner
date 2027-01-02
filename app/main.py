"""LinguaMiner — FastAPI backend + static frontend."""
import json
import logging
import math
import os
import re
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import unquote as url_unquote
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, Query, Request, UploadFile, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import (
    anki,
    ankiproxy,
    apple_translate,
    asbws,
    basics,
    catalan_made,
    colloquial,
    config,
    conjugation,
    counterpart,
    db,
    deepl,
    dictionary,
    door,
    english,
    examples,
    explain,
    expressions,
    failures,
    feed,
    forms,
    french_bases,
    imgsize,
    instance,
    ipa,
    jobs,
    languages,
    little_words,
    media,
    net,
    nlp,
    notetypes,
    nouns,
    old_cards,
    opensubs,
    other_language,
    piper_tts,
    progress,
    progressive,
    readings,
    sample,
    share,
    slang,
    spacy_models,
    spanish,
    stream,
    subs,
    textimport,
    tickets,
    translate,
    tts,
    userdict,
    verbforms,
    vocab,
    wikdict,
    wordlist,
    ytdlp,
)


def _gc_media():
    """Every preview leaves cm-*.mp3/.jpg/.webp even if the card is cancelled, and
    every pronunciation a wav; without this MEDIA_DIR grows for ever. Deletes
    the cm-* older than 1 day that no card references and the voice wavs older
    than 30 days (cached by hash: they regenerate by themselves)."""
    import time
    now = time.time()
    try:
        used = {r[0] for r in CON.execute(
            "SELECT audio_file FROM cards UNION SELECT image_file FROM cards")}
    except Exception:
        return
    for f in config.MEDIA_DIR.glob("cm-*"):
        try:
            if f.name not in used and now - f.stat().st_mtime > 86400:
                f.unlink()
        except OSError:
            pass
    for pat in ("piper-*.wav", "tts-*.wav"):
        for f in config.MEDIA_DIR.glob(pat):
            try:
                if now - f.stat().st_mtime > 30 * 86400:
                    f.unlink()
            except OSError:
                pass


def _warm_models():
    """Preloads in the background what is already downloaded, so the first popup
    doesn't wait for the translation engine / the bidix to load. Never starts
    new downloads: it only touches resources already on disk."""
    prof = languages.profile()
    try:
        if translate.is_downloaded():
            translate.translate("hola")            # loads the CT2 engine
    except Exception:
        pass
    try:
        if (config.MODELS_DIR / prof["bidix_file"]).exists():
            _dict()                                # loads the bidix into memory
    except Exception:
        pass
    try:
        # the language model, the frequencies and the expressions: without this
        # the first word looked up took a second and a half
        nlp.tokenize("Hola.")
        nlp.zipf("hola")
        expressions.in_sentence("Hola.", _book())
    except Exception:
        pass
    try:
        if languages.active_code() == "fr":
            with languages.held("fr"):
                if french_bases.tidy(CON, config.APP_DIR, _means_something):
                    _META_CACHE.clear()
    except Exception:
        _log.exception("the French words couldn't be put under their real base")
    try:
        _gc_media()
    except Exception:
        pass


def _sweep_whisper_wavs():
    """On start-up no jobs are running: any whisper-*.wav left in DL_DIR comes
    from a window that was cut off when the app closed (≈10 MB each)."""
    try:
        for f in [*config.DL_DIR.glob("whisper-*.wav"), *config.DL_DIR.glob("whisper-*.part")]:
            # A recent one may be in use: on a disk without locks the app can still
            # be open twice (see instance.py).
            if time.time() - f.stat().st_mtime > 3600:
                f.unlink(missing_ok=True)
    except OSError:
        pass


_STARTED = False


@asynccontextmanager
async def lifespan(_app):
    global _STARTED
    if not instance.hold():
        raise RuntimeError("LinguaMiner is already open with this data folder. Close it "
                           "first, or give this one another folder with LINGUAMINER_DIR.")
    if not _STARTED:                  # share mode starts a second server in this process
        _STARTED = True
        _sweep_whisper_wavs()
        threading.Thread(target=_warm_models, daemon=True).start()
    yield


_log = logging.getLogger("cards")

from . import diagnostics  # noqa: E402

diagnostics.install()          # capture the log even if not started through the launcher

app = FastAPI(title="LinguaMiner", lifespan=lifespan)


# the sites where the extension puts LinguaMiner over the video (?embed=<site>)
_EMBED_SITES = {"netflix": "https://www.netflix.com",
                "disney": "https://www.disneyplus.com"}


@app.middleware("http")
async def no_stale_ui(request, call_next):
    """Without this the browser caches index.html/app.js heuristically and may
    serve an old UI days after an update. no-cache = always revalidate
    (ETag -> 304, free on localhost)."""
    resp = await call_next(request)
    p = request.url.path
    site = request.query_params.get("embed") if p == "/" else None
    # any other page: only with a ticket (tickets.py)
    page = tickets.take(request.query_params.get("ticket")) if site == "web" else ()
    if site in _EMBED_SITES or page:
        _nf_ext_seen(site)                            # the extension opens it: it works
        # a page with Cross-Origin-Embedder-Policy only takes frames that say this
        resp.headers["Cross-Origin-Embedder-Policy"] = "credentialless"
        resp.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if p == "/" or p.endswith((".html", ".js", ".css")):
        resp.headers["Cache-Control"] = "no-cache"
    if p == "/" or p.endswith(".html"):
        # the overlay puts the app in an iframe (extension → Netflix or Disney+);
        # no other site may frame it to trick people into clicking
        resp.headers["Content-Security-Policy"] = "frame-ancestors " + " ".join(
            ["chrome-extension:", *page] if page else
            ["'self'", "chrome-extension:", *_EMBED_SITES.values(),
             *config.EMBED_ORIGINS])
    return resp


# Admin endpoints: with share mode on, guests on the network can only study
# (watch, mine, dictionary). Importing paths from disk, touching settings,
# starting downloads or stopping sharing is reserved for the host machine.
_ADMIN_POSTS = {
    "/api/userdict/import", "/api/userdict/upload", "/api/userdict/remove",
    # his cards, in his Anki
    "/api/old-cards/look", "/api/old-cards/change", "/api/old-cards/undo", "/api/old-cards/stop",
    "/api/share/start", "/api/share/stop",
    "/api/deepl", "/api/deepl/remove",
    # it is the host's key that pays
    "/api/explain", "/api/explain/remove", "/api/explain/models", "/api/explain/word",
    # the few a day are the host's
    "/api/opensubtitles/search", "/api/opensubtitles/get",
    "/api/settings", "/api/anki/deck", "/api/anki/port",
    "/api/anki/design", "/api/anki/design/own", "/api/anki/note-type",
    "/api/setup/download", "/api/words/import", "/api/words/import-list",
    "/api/sessions/upload", "/api/sessions/youtube", "/api/sessions/stream",
    "/api/sessions/text", "/api/sessions/paste", "/api/sessions/url",
    "/api/sessions/sample",
    "/api/update/apply", "/api/update/later", "/api/words/seed-anki",
    # the asbplayer bridge reaches your entire Anki collection
    "/ankiconnect",
    # creating sessions and moving the host's Netflix
    "/api/asbplayer/open", "/api/asbplayer/seek", "/api/asbplayer/capture",
    "/api/streaming/open", "/api/streaming/title", "/api/streaming/clip", "/api/streaming/film",
    # letting a page frame the app, and opening its video here
    "/api/streaming/ticket", "/api/streaming/link", "/api/streaming/link/take",
    # the extension of the host's Chrome, not a guest's
    "/api/extension/hello",
    # opens a Finder / Explorer window on the host, or brings the app's to the front
    "/api/netflix/reveal-extension", "/api/netflix/open", "/api/chrome/open",
    "/api/window/show",
}


def _err(key: str, msg: str, code: int = 400, args: tuple | list = ()):
    """Error with a translation key besides the text.

    `error` is still the usual Spanish (fallback and logs);
    `error_key`+`error_args` is what the browser translates. Without this,
    someone using the app in English got the warnings in Spanish just when
    something failed, which is when understanding them matters most.
    """
    return JSONResponse(
        {"error": msg, "error_key": key, "error_args": list(args)},
        status_code=code)


def _is_local_client(request) -> bool:
    if config.TRUST_ALL_CLIENTS:      # Docker: see config.TRUST_ALL_CLIENTS
        return True
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "testclient")


def _host_allowed(request) -> bool:
    """Anti DNS-rebinding: the Host must be localhost, a private/tailnet IP or a
    Tailscale MagicDNS name, never a third-party domain."""
    import ipaddress
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
    if not host or host in ("localhost", "testserver"):
        return True
    if host.endswith(".ts.net"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")
    except ValueError:
        return False


# Routes that already check the Origin themselves (asbplayer arrives from its
# own website or extension, not from the app; tickets and hello are for the extension).
_OWN_ORIGIN_CHECK = {"/ankiconnect", "/api/streaming/ticket", "/api/extension/hello"}


def _cross_site(request) -> bool:
    """Anti CSRF: is it sent by a foreign site from this machine's browser?

    The browser of whoever uses the app is a local client with Host localhost,
    so any website they have open passes _host_allowed and _is_local_client. A
    POST with no body, a form or a multipart upload need no CORS preflight:
    without this, any page could turn on share mode (the whole app open to the
    network) or start the update. Requests that change something must come from
    the app itself; without Origin (curl, desktop programs) they are accepted,
    as until now."""
    if request.url.path in _OWN_ORIGIN_CHECK:
        return False
    if request.method in ("GET", "HEAD", "OPTIONS"):
        # Another page can't read the answer, but it can ask thousands of times
        # with an <img>, and some answers leave a file or save a setting. The
        # browser says where the request comes from. "/" stays open: the
        # extension frames it.
        return (request.headers.get("sec-fetch-site") == "cross-site"
                and request.url.path.startswith(("/api/", "/media")))
    origin = request.headers.get("origin")
    if origin is None:
        return False
    host = (request.headers.get("host") or "").lower()
    return origin.strip().lower() not in (f"http://{host}", f"https://{host}")


@app.middleware("http")
async def guest_gate(request, call_next):
    if not _host_allowed(request):
        return _err("err.bad_host", "host no permitido", 421)
    if _cross_site(request):
        return _err("err.cross_site", "petición de otra web rechazada", 403)
    if not _is_local_client(request):
        p = request.url.path
        # deleting sessions is an admin action: the only DELETE in the API. Guests
        # on the network only study, they don't touch the library.
        gated = ((request.method == "POST"
                  and (p in _ADMIN_POSTS or p.endswith("/transcribe")
                       # moving where the transcription jumps to is the host's business
                       or p.endswith("/transcribe/focus")
                       # his film's subtitles, on their time for everyone
                       or p.endswith(("/sync", "/autosync", "/autosync/heard"))
                       # replaces the transcript, and there is no way back
                       or p.endswith(("/subtitles", "/track"))
                       # changes the language studied, for everyone
                       or p.endswith("/language")))
                 or request.method == "DELETE")
        if gated:
            return _err("err.host_only",
                        "solo disponible desde el equipo anfitrión", 403)
    return await call_next(request)


CON = db.connect(config.DB_PATH)
try:
    db.backup_daily(CON, config.APP_DIR)
except Exception:
    pass


def _follow_folder() -> None:
    for sid in db.follow_folder(CON, config.APP_DIR):
        (config.MEDIA_DIR / f"thumb-{sid}.failed").unlink(missing_ok=True)


try:
    _follow_folder()             # after the backup
except Exception:
    logging.getLogger("cards").exception("the sessions couldn't follow the data folder")
STATIC = Path(__file__).resolve().parent.parent / "static"
_DICTS: dict = {}   # bidix per language



def _dict():
    code = languages.active_code()
    if code not in _DICTS:
        try:
            _DICTS[code] = dictionary.load()
        except Exception:
            _DICTS[code] = dictionary.Dictionary({})
    return _DICTS[code]


def _forget_failed_dictionaries() -> None:
    """What couldn't be loaded (a word looked up offline) stayed empty until
    restarting, and Download said "done" without asking for anything."""
    for code in [c for c, d in _DICTS.items() if d.empty]:
        _DICTS.pop(code, None)
    forms.forget_failure()
    nouns.forget_failure()


def _book():
    """The bidix, if translating into Spanish: with an English base it has no place."""
    return _dict() if languages.spanish_sources_active() else None


def _senses(selection: str, lemma: str, d=None) -> list[tuple[str, str]]:
    """Senses from the bidix: lemma first (single word) so that a surface
    homograph (e.g. the acronym ETS) doesn't hide the lemma."""
    d = d or _dict()
    if " " in selection.strip():
        return d.lookup(selection) or d.lookup(lemma)
    return d.lookup(lemma) or d.lookup(selection)


class _Line(set):
    """The words of a line, and the line."""
    text = ""


def _es_words(text: str) -> set[str]:
    line = _Line(re.findall(r"[^\W\d_]+", text.lower(), re.UNICODE))
    line.text = text
    return line


def _said_sense(senses, words: set[str], sure: int = 1) -> int | None:
    """The sense the translated sentence says: better the word, in whatever form
    («escalera» in «escaleras»), than another starting the same («escala»).
    sure: how many of the first ones count even if they are in ANYWHERE."""
    lang = languages.tongue()
    for close in (True, False):
        for i, (es, _p) in enumerate(senses):
            parts = _es_words(es)
            if not parts or parts <= lang.TINY or (i >= sure and parts <= lang.ANYWHERE):
                continue
            if all(lang.inflected(p, words) for p in parts) if close else expressions.echoes(es, words):
                return english.longest([es for es, _ in senses], i, getattr(words, "text", "")) if close and lang is english else i
    return None


def _active_sense(senses, sentence_es: str, word_es: str) -> int:
    """The sentence's sense: the one its translation says; if it says none, the
    one the translator gives for the word alone; failing that, the first."""
    if not senses:
        return -1
    for words in (_es_words(sentence_es), _es_words(word_es)):
        at = _said_sense(senses, words)
        if at is not None:
            return at
    return 0


def _best_first(senses: list, pos: str) -> list:
    """Those of the part of speech the word has in the sentence go first; proper
    names last. «avez» started with «depósito», and «va» with «Aller»."""
    kind = _kind(pos)
    return sorted(senses, key=lambda x: 0 if _kind(x[1]) == kind else 2 if _kind(x[1]) == "name" else 1)


def _entries(senses: list) -> list:
    """Without the ones that are another one of the list, conjugated or in the plural («pida»
    next to «pedir»), nor what isn't a word («•»)."""
    lang = languages.tongue()

    def another(es: str, pos: str) -> bool:
        return any(other != es and _kind(p) == _kind(pos) and " " not in es and (
            lang.one(es) == other or _kind(pos) in ("verb", "") and not lang.is_infinitive(es) and lang.is_infinitive(other) and lang.says(other, {es}))
            for other, p in senses)
    senses = list(dict.fromkeys((lang.tidy(es), pos) for es, pos in senses))
    return [(es, pos) for es, pos in senses if _es_words(es) and (len(es) > 1 or es.lower() in "aeouy") and not another(es, pos)]


def _opens(word: str, sentence: str) -> bool:
    """Does it start a sentence, where the capital letter doesn't make it a name? «¡Cuidado!»"""
    return not word[:1].isupper() or bool(re.search(rf"(?:^|[.!?…:¡¿«\"“—-])\s*{re.escape(word)}\b", sentence))


def _everyday(selection: str, senses: list, info: dict) -> list:
    """The most used words, with their usual meaning first (basics.py); and before, the small
    ones, by their form (little_words.py). The form, if it is in the list: «deures» is not «deure»."""
    kind, code, terms = _kind(info["pos"]), languages.active_code(), dict.fromkeys((selection, info["gloss_key"], info["lemma"]))
    small = little_words.senses(code, selection, info["pos"], info.get("sentence", ""))
    if code == "es" and not small and info.get("headword", "").endswith("rse"):      # «me levanto», get up; and then, lift
        small = [es for t in (info["headword"], info["lemma"]) for es, _ in basics.senses(code, t, kind)]
    first = [(es, kind) for es in small] or next((b for t in terms if (b := basics.senses(code, t, kind))), [])
    if not first and code == "es" and kind != "verb" and (info["pos"] != "PROPN" or _opens(selection, info.get("sentence", ""))):
        first = next((b for t in terms if (b := basics.whatever_it_is(code, t))), [])
    info["small"], info["everyday"] = bool(small), len(first)
    info["doubted"] = set().union(*(basics.doubted(code, t, kind) for t in terms))
    if not first:
        return senses
    once: dict = {}                      # «haber» comes twice, as an auxiliary and as a verb
    for es, pos in [*first, *senses]:
        once.setdefault(_bare(es), (es, pos))
    return list(once.values())


def _book_senses(selection: str, info: dict,
                 sentence_es: str) -> tuple[list[tuple[str, str]], str, bool]:
    """(senses, translation of the word, do they come from WikDict?).

    The senses are the bidix ones. If it doesn't have the word, WikDict's
    translations («sournois»: astuto, marrullero, insidioso…). In that case,
    what the translator says of the word alone, which is often made up
    («sournoise» → «asquerosa», «ficelée» → «aceituna»), is only kept if the
    translated sentence says it too; if not, the word becomes the sense the
    sentence uses (or the first). It is what goes on the card."""
    lemma, key, word_es = info["lemma"], info["gloss_key"], info["word_es"]
    info["book_first"] = False
    words = set(re.findall(r"[^\W\d_]+", sentence_es.lower(), re.UNICODE))
    if info.get("other") and languages.line_decides():
        def said(term):
            return any(expressions.echoes(es, words, conjugated=False) for es, _ in
                       _dict().lookup(term) + wikdict.translations(term))
        if said(info["other"]["gloss_key"]) and not said(key):
            info.update(info["other"])
            key, word_es = info["gloss_key"], info["word_es"]
    if info.get("as_verb"):
        selection = lemma = key          # «je me barre»: barrer, not la barra
    senses = []
    if languages.spanish_sources_active():
        senses = _best_first(_entries(_senses(selection, lemma) or (
            _senses(selection, key) if key != lemma else [])), info["pos"])
    kind = _kind(info["pos"])
    tr = next((t for term in dict.fromkeys((key, lemma, selection))
               if (t := wikdict.translations(term, kind))), [])
    tr = _entries(tr) if languages.line_decides() else tr
    if not senses and not tr and languages.active_code() == "ca" and languages.spanish_sources_active():
        senses = catalan_made.senses(key, kind, _catalan_entry) or catalan_made.senses(selection, kind, _catalan_entry)
    if senses:
        return _both_books(senses, tr, info, words, sentence_es)
    if not tr:
        return [], word_es, False
    mt = word_es.strip(" .")
    low, pos = mt.lower(), info["pos"]
    found = [x for x in tr if x[0].lower() == low]
    said = set(re.findall(r"[^\W\d_]+", low, re.UNICODE)) <= words
    first = None
    if not mt or low == selection.strip().lower():
        pass
    elif found:
        # translator and dictionary agree: «fly» is volar, and not huir, which comes
        # first. But «mayo» is not the verb «may» if the sentence doesn't say it,
        # and with small words the translator, without it, is not to be trusted
        if pos not in _GRAMMAR:
            first = next((x for x in found if x[1] == kind), found[0] if said else None)
    elif said or (pos == "AUX" and info.get("mt")):
        # the sentence says it; or it is an auxiliary, where it is right more often
        # than the list («can»: cerrar, despedir, echar… and poder at the end)
        first = (_as_entry(mt, info), tr[0][1])
        low = first[0].lower()
    if first:
        tr = [first] + [x for x in tr if x[0].lower() != low]
    if info.get("mt"):
        word_es = tr[max(_active_sense(tr[:8], sentence_es, ""), 0)][0]
    return tr, word_es, True


def _catalan_entry(word: str) -> list[tuple[str, str]]:
    return [x for kind in ("verb", "noun", "adj", "adv") for x in basics.senses("ca", word, kind)] + _dict().lookup(word)


def _both_books(senses: list, tr: list, info: dict, words: set[str],
                sentence_es: str) -> tuple[list[tuple[str, str]], str, bool]:
    """The bidix ones plus those WikDict adds.

    The bidix has few («dupe» → ingenuo, and nothing else), and WikDict's
    («engañado») stayed hidden under «Más sobre esta palabra». They go after,
    up to three; but if the translated sentence says one of them and none from
    the bidix, that is the right one: it goes first, and onto the card."""
    word_es = info["word_es"]
    if info.get("as_verb"):              # the translator reads it as another word
        word_es = senses[max(_active_sense(senses[:8], sentence_es, ""), 0)][0]
    have = {_bare(es) for es, _ in senses}
    new = [x for x in tr if _bare(x[0]) not in have]
    if not new or info["pos"] in _GRAMMAR:
        return senses, word_es, False
    if not any(expressions.echoes(es, words) for es, _ in senses):
        said = next((x for x in new if expressions.echoes(x[0], words)), None)
        if said:
            info["book_first"] = True
            return [said, *senses], said[0], True
    return senses + new[:max(0, 3 - len(senses))], word_es, True


# spaCy (NOUN), Apertium (n) and Wiktionary (noun) say the same
_POS_KIND = {"NOUN": "noun", "n": "noun", "PROPN": "name", "np": "name",
             "VERB": "verb", "AUX": "verb", "vblex": "verb", "vbser": "verb",
             "vbhaver": "verb", "vbmod": "verb", "ADJ": "adj", "ADV": "adv",
             "INTJ": "intj", "ij": "intj", "ADP": "prep", "PRON": "pron", "DET": "det",
             "CCONJ": "conj", "SCONJ": "conj", "PART": "particle", "NUM": "num"}


_GRAMMAR = {"ADP", "DET", "PRON", "CCONJ", "SCONJ", "PART"}


def _kind(pos: str) -> str:
    return _POS_KIND.get(pos, pos)


def _bare(es: str) -> str:
    return es.strip(" .¡!¿?").lower()


def _said(es: str, words: set[str]) -> bool:
    """Does the translated sentence say any of the sense's synonyms?"""
    return any(w and w <= words for part in es.lower().split(",")
               if (w := set(re.findall(r"[^\W\d_]+", part, re.UNICODE))))


def _word_senses(selection: str, info: dict,
                 sentence_es: str) -> tuple[list[tuple[str, str]], str, bool]:
    """(senses, the card's one, any from WikDict?), already ordered and with the
    sentence's one chosen (_settle)."""
    senses, word_es, from_wd = _all_senses(selection, info, sentence_es)
    if languages.line_decides():
        code = languages.active_code()
        if basics.of_any_kind(code, selection) or little_words.senses(code, selection, info["pos"], info.get("sentence", "")):
            info["slang_first"] = info["book_first"] = False
        if not info["slang_first"] and not info["book_first"]:
            senses = _everyday(selection, senses, info)
        senses, word_es, from_wd = _by_the_line(selection, info, senses, word_es, from_wd, sentence_es)
        senses, word_es = _settle(senses, word_es, info, sentence_es)
        if name := _a_name(selection, info, senses, sentence_es):
            senses = [name, *(x for x in senses if x[0] != name[0])]
            word_es, info["at"] = name[0], 0
        elif not senses and word_es.lower() == selection.strip().lower():
            word_es = selection.strip()              # left as it was: «Laurenz», and not «laurenz»
        elif not senses and info["pos"] == "PROPN" and re.search(rf"\b{re.escape(selection.strip())}\b", sentence_es):
            word_es = selection.strip()              # «Calvin», and not «Calvino»
    if info["pos"] == "PROPN" and selection.islower() and senses:
        # «relou»: the analyser doesn't know it, but in lowercase it is not a proper name
        kind = _kind(senses[info.get("at", 0)][1])
        info["pos"] = {"noun": "NOUN", "verb": "VERB", "adj": "ADJ", "adv": "ADV", "intj": "INTJ"}.get(kind, "PROPN")
    return senses, word_es, from_wd


def _a_name(selection: str, info: dict, senses: list, sentence_es: str) -> tuple[str, str] | None:
    """Somebody's name, which isn't translated: «Carter» came out as «carretero», «Gomes» as
    «goma» and «Marc» as «marco»."""
    word, pos = selection.strip(), info["pos"]
    if not word[:1].isupper() or word[1:] != word[1:].lower() or info.get("everyday") or info.get("slang_first"):
        return None
    if pos == "PROPN" and (known := next((x for x in senses if x[0] == word and _kind(x[1]) == "name"), None)):
        return known
    before = re.search(rf"([^\W\d_]['’]?|[,;])\s*\b{re.escape(word)}\b", info.get("sentence", ""))     # not the first word
    if pos != "PROPN" and (pos != "NOUN" or languages.active_code() == "de" or not before):
        return None
    if not re.search(rf"\b{re.escape(word)}\b", sentence_es) or any(_bare(es) == word.lower() for es, _ in senses):
        return None
    return (word, "np") if senses else None


def _by_the_line(selection: str, info: dict, senses: list, word_es: str, from_wd: bool,
                 sentence_es: str) -> tuple[list[tuple[str, str]], str, bool]:
    """If the translated line says none of the senses, what it says instead.

    The word of the line that stands for this one (counterpart.py) can be a sense
    of another reading («caus»: «cau», madriguera, and «caure», caer), one of the
    list said with another word of the family («tort»: perjuicio, and the line
    says «perjudicar») or one the dictionary doesn't have («soudés»: unido)."""
    pos, sentence, lang = info["pos"], info.get("sentence", ""), languages.tongue()
    same = (senses, word_es, from_wd)
    info["by_line"] = ""
    if pos in _GRAMMAR or pos in ("NUM", "INTJ", "EXPR") or info.get("small") or not sentence or len(expressions.split(selection)) > 1:
        return same
    words, everyday = _es_words(sentence_es), info.get("everyday", 0)
    if _said_sense([*senses, (word_es, "")], words, len(senses) if pos == "AUX" else max(1, everyday)) is not None:
        return same
    said = counterpart.find(selection, sentence, sentence_es)
    if not said or counterpart.turned_round(sentence, sentence_es, said.word):
        return same
    for key, kind in counterpart.readings(selection, sentence, info["gloss_key"].lower(), pos):
        if any(_kind(p) in (_kind(kind), "") and " " not in es and lang.inflected(es, {said.word})
               for es, p in _dict().lookup(key) + wikdict.translations(key)):
            other = {**info, "gloss_key": key, "pos": kind, "headword": key if key != selection.strip().lower() else "",
                     "as_verb": True, "other": None, "reflexive": False}
            found = _all_senses(selection, other, sentence_es)
            if found[0]:
                info.update(other)
                if not info["slang_first"] and not info["book_first"]:
                    return _everyday(selection, found[0], info), *found[1:]
                return found
    # In Catalan the dictionary's first one is nearly always right, and the line is
    # the local model's, which is weak («em sembla» → «es mentira»)
    if pos not in ("NOUN", "VERB", "ADJ", "PROPN") or (senses and (everyday or languages.active_code() == "ca")):
        return same
    near = next((x for x in senses[:8] if lang.related(x[0], said.word)), None)
    of_the_verb = _kind(pos) == "verb" and near and not lang.is_infinitive(near[0])
    if of_the_verb and (verb := counterpart.sense(said, "verb", _dict())):
        near = (verb, "verb")                # «disminuyen» is «disminuir», and not «disminución»
    if near:
        info["slang_first"], info["book_first"] = False, True
        return [near, *(x for x in senses if x is not near)], near[0], from_wd
    if _of_another(selection, sentence, info, said.word):
        return same
    kinds = [_kind(pos), *([_kind(senses[0][1])] if senses else ["noun", "adj", "verb"])]
    new = next(((es, kind) for kind in kinds if (es := counterpart.sense(said, kind, _dict()))), None)
    if not new:
        return same
    info["by_line"] = new[0]
    info["slang_first"], info["book_first"] = False, True
    return [new, *senses], new[0], from_wd


def _of_another(selection: str, sentence: str, info: dict, said: str) -> bool:
    """Does another word of the sentence translate as that one?"""
    mine = {selection.strip().lower(), info["lemma"].lower(), info["gloss_key"].lower()}
    for t in nlp.tokenize(sentence):
        keys = {(t["lemma"] or "").lower(), t["t"].lower()}
        if t["is_word"] and t["pos"] not in _GRAMMAR and not keys & mine and any(
                languages.tongue().inflected(es.removesuffix(" de"), {said})
                for key in keys for es, _ in _dict().lookup(key) + wikdict.translations(key)):
            return True
    return False


def _all_senses(selection: str, info: dict,
                sentence_es: str) -> tuple[list[tuple[str, str]], str, bool]:
    """Those from _book_senses and, beside them, the slang or colloquial ones.

    Slang only goes first, and onto the card, if something supports it: it is
    verlan and is spelt like another word («vénère», from énervé, not from
    vénérer), there is no other sense, the translated sentence says it, or it
    has the part of speech the word has in the sentence and the others don't
    («c'est galère»). Otherwise it goes after, with its label: «casse» is
    nearly always to break, not a robbery.

    Leaves in info["slang"] the label and English definition of each one, and in
    info["slang_first"] whether the first is the right one."""
    senses, word_es, from_wd = _book_senses(selection, info, sentence_es)
    info["slang"], info["slang_first"], info["own_form"] = {}, False, False
    form, lemma = selection.strip().lower(), info["lemma"].lower()
    own = slang.lookup(form)
    if not own and form.endswith("s"):         # «vénères»: the plural isn't always there
        own = [x for x in slang.lookup(form[:-1]) if x["label"] == "verlan"]
    found = own + [x for t in dict.fromkeys((info["gloss_key"].lower(), lemma))
                   if t != form for x in slang.lookup(t)]
    if not found or (senses and info["pos"] in _GRAMMAR):
        return senses, word_es, from_wd
    words = set(re.findall(r"[^\W\d_]+", sentence_es.lower(), re.UNICODE))
    mt = word_es.strip()
    if not senses and mt and mt.lower() != form and _said(mt, words):
        senses = [(mt, "")]                # «soûlée»: drunk, and the sentence says so
    have = {_bare(es) for es, _ in senses}
    new: list[dict] = []
    for x in found:
        # if it starts with what is already there («comer, preocuparse»), nothing new
        main_word = _bare(x["es"].split(",")[0])
        if main_word not in have:
            have.add(main_word)
            new.append(x)
    pos = _kind(info["pos"])
    itself = info.get("reflexive", False)      # «je me casse», not «je casse»
    ranked = sorted(new, key=lambda x: (
        x["refl"] != itself, not _said(x["es"], words), x["pos"] != pos))
    if not ranked:
        return senses, word_es, from_wd
    info["slang"] = {x["es"]: x for x in ranked}
    verlan = next((x for x in own if x["label"] == "verlan"), None)
    info["own_form"] = bool(verlan and form != info["gloss_key"].lower())
    book_said = any(_said(es, words) for es, _ in senses)
    top = ranked[0]
    first = (not senses or info["own_form"] or (not book_said and (
        _said(top["es"], words) or (itself and top["refl"])
        or (top["pos"] == pos and all(_kind(p) != pos for _, p in senses)))))
    if info["own_form"]:
        ranked.sort(key=lambda x: x is not verlan)
        info["pos"], info["headword"] = verlan["pos"].upper(), ""
    extra = [(x["es"], x["pos"]) for x in ranked]
    if first:
        info["slang_first"] = True
        return extra[:3] + senses, extra[0][0], from_wd
    return senses[:3] + extra[:2] + senses[3:], word_es, from_wd


def _sense_rows(senses: list, info: dict) -> list[dict]:
    """The senses as the page asks for them, with their label if slang."""
    rows = []
    for es, p in senses[:8]:
        x = (info.get("slang") or {}).get(es)
        rows.append({"es": es, "pos": p, **(
            {"label": x["label"], "en": x["en"]} if x else {})})
    return rows


def _active(senses: list, info: dict, sentence_es: str, word_es: str) -> int:
    """The one the popup highlights; _word_senses has already decided it (info["at"])."""
    if not senses:
        return -1
    return info["at"] if "at" in info else _active_sense(senses[:_SHOWN], sentence_es, word_es)


_SHOWN = 5                # the ones that fit in the popup


def _settle(senses: list, word_es: str, info: dict, sentence_es: str) -> tuple[list, str]:
    """(senses, the card's one), and in info["at"] which it is: the highlighted one.

    The translated sentence rules. If it says no sense, the one the translator
    gives if the dictionary has it too. If the dictionary doesn't have it but
    the sentence does, it is added in front («embarassada» → «embarazada», and
    not «embarazar»). And if nothing supports it, the dictionary's first: the
    translator, with the word alone, makes things up («Klappe» → «la bola»)."""
    info["at"] = 0
    if not senses:
        return senses, _as_entry(word_es, info)
    if info.get("slang_first") or info.get("book_first"):
        return senses, word_es
    if info["pos"] == "EXPR":            # «faire semblant»: several go on the card
        info["at"] = _active_sense(senses[:_SHOWN], sentence_es, word_es)
        return senses, word_es
    lang = languages.tongue()
    words, guess = _es_words(sentence_es), lang.ARTICLE.sub("", _bare(word_es))
    if guess in (info["gloss_key"].lower(), info["lemma"].lower()) and not any(
            _bare(es) == guess and _kind(p) != "name" for es, p in senses):
        guess = ""                       # it gave the word back: it doesn't know it
    pos, theirs = info["pos"], _es_words(guess)
    everyday, doubted = info.get("everyday", 0), info.get("doubted", set())
    copied = {info["gloss_key"].lower(), info["lemma"].lower()} if everyday else set()
    # what the line repeats as it was («quina pudor» → «qué pudor») proves nothing
    heard = [(es if i < everyday or _bare(es) not in doubted | copied else "", p) for i, (es, p) in enumerate(senses)]
    at = _said_sense(heard, words, len(senses) if pos == "AUX" else max(1, everyday))
    if lang.PARTICIPLE.search(guess) and guess in words and not words & lang.HAVE:
        # «Estoy embarazada»: that is the word, and not «embarazar»
        at = next((i for i, (es, _) in enumerate(senses) if _bare(es) == guess), None)
        if at is None:
            senses, at = _in_front(_as_entry(guess, info), senses)
    if at is None and everyday:
        at = 0                           # for these, the translator gets it wrong without the sentence
    if at is None and guess:
        at = next((i for i, (es, _) in enumerate(senses) if _bare(es) == guess), None)
        if at is None:
            at = _said_sense(senses, theirs)
    if at is None and pos in _GRAMMAR and theirs and theirs <= words:
        senses, at = _in_front(guess, senses)           # «ellos», and the dictionary has «él»
    if at is None and any(len(w) >= 4 for w in theirs) and expressions.echoes(guess, words):
        senses, at = _in_front(_as_entry(guess, info), senses)
    at = at or 0
    es, p = senses[at]
    if pos == "NOUN" and es.lower() in lang.PEOPLE and es.lower() not in words:
        if words & {es[:-1].lower() + "a", es[:-1].lower() + "as"}:
            es = es[:-1] + "a"
            senses = [*senses[:at], (es, p), *senses[at + 1:]]
    if at >= _SHOWN:                     # one that wasn't visible got highlighted
        senses, at = [senses[at], *senses[:at], *senses[at + 1:]], 0
    info["at"] = at
    # «el perro»: with its article, if the translator says the same
    return senses, word_es if lang is spanish and _bare(es) == guess and lang.ARTICLE.match(_bare(word_es)) else es


def _in_front(es: str, senses: list) -> tuple[list, int]:
    """(the senses with that one, where it is): in front, unless it was there already."""
    at = next((i for i, (other, _) in enumerate(senses) if _bare(other) == es.lower()), None)
    return (senses, at) if at is not None else ([(es, ""), *senses], 0)


def _as_entry(es: str, info: dict) -> str:
    """What the translator says, as a dictionary would: «Apesta» → apestar, «deudas» → deuda."""
    word = es.strip(" .")
    if not languages.line_decides() or info["pos"] == "PROPN" or word[1:] != word[1:].lower():     # «ADN», «Nueva York»
        return es
    if languages.tongue() is english:
        return english.entry(word, info["pos"] in ("VERB", "AUX"), info["pos"] == "NOUN")
    word = word[:1].lower() + word[1:]
    if " " in word:
        return word
    if info["pos"] == "NOUN":                                          # «la mamada» isn't «mamado»
        return spanish.one(word)
    return spanish.entry(word, info["pos"] in ("VERB", "AUX"))


def _adds_nothing(es: str, shown: str) -> bool:
    """Is the idiom's Spanish the word, as the popup already says it, and nothing else? «Tener
    frío» for «frío», and whoever clicks it learns the word. Not «echar una mano» for «mano»."""
    lang = languages.tongue()

    def own(text: str) -> list[str]:
        return [w for w in re.findall(r"[^\W\d_]+", text.lower(), re.UNICODE) if w not in lang.LIGHT]
    words, rest = own(shown), own(es.split(", ")[0])
    return bool(words) and bool(rest) and all(any(lang.inflected(w, {r}) for w in words) for r in rest)


def _expression(selection: str, sentence: str, senses: list, sentence_es: str, by_line: str = "",
                shown: str = "") -> dict | None:
    """The expression in the sentence that the word is part of, or None.

    first: it goes ahead of the word, and onto the card. It goes after if the
    translated sentence says the word and not the expression («c'est pas
    possible» → «no es posible», and not «imposible»), unless it is an idiom
    from idioms.py (those it translates literally) or is joined with hyphens:
    the «peut» of «peut-être» is never «puede».

    shown: the sense of the word that the popup highlights.

    by_line: what _by_the_line took from the translated line. It belongs to the
    whole expression («à la pointe»: a la vanguardia), whose own translation
    («al estado del arte») the line doesn't say."""
    if len(expressions.split(selection)) != 1:
        return None                          # the popup is already the expression's
    try:
        found = expressions.find(selection, sentence, _book())
    except Exception as e:                              # noqa: BLE001
        failures.warn_once("expressions", "sin expresiones en la ventana", e)
        return None
    words = set(re.findall(r"[^\W\d_]+", sentence_es.lower(), re.UNICODE))
    # the translations the sentence says: «turn off» has «cerrar, salir,
    # apagar…», and in «Apaga la luz» the right one can't stay behind
    says = [[es for es in x.get("all") or x["es"].split(", ")
             if expressions.echoes(es, words)] for x in found]
    said = [bool(s) for s in says]
    best = next((n for n, x in enumerate(found) if said[n] or not x["doubtful"]), None)
    if best is None:
        return None
    word_said = any(expressions.echoes(es, words) for es, _ in senses[:5] if es != by_line)
    first = found[best]["sure"] or found[best]["joined"] or not word_said or (said[best] and not found[best]["doubtful"])
    if found[best]["sure"] and not found[best]["joined"] and shown != by_line and _adds_nothing(found[best]["es"], shown):
        first = False
    x = found[best]
    es = x["es"]
    if x.get("all"):
        own = x["all"]
        if x["sure"]:                    # its own, and WikDict's only if the sentence says them
            own = es.split(", ")
            # the most precise first: «ha dejado caer» says «dejar caer», not «dejarlo»
            says[best].sort(key=lambda es: -len(es.split()))
        es = ", ".join(list(dict.fromkeys(says[best] + own))[:3])
    if first and by_line and not said[best] and not x["sure"]:
        es = f"{by_line}, {es}"
    return {"entry": x["entry"], "es": es, "label": x["label"], "en": x["en"], "first": first}


def _word_es(selection: str, lemma: str) -> str:
    """Translation of the word keeping the conjugation: if 'Ets' is not a proper
    name, translates 'ets' -> 'eres'; if it still doesn't change, falls back to
    the lemma."""
    w = selection
    if not forms.known_exact(w) and forms.knows_lower(w):
        w = w.lower()
    out = translate.translate(w)
    if (out.strip().lower() == selection.strip().lower()
            and lemma and lemma != w.lower()):
        alt = translate.translate(lemma)
        if alt:
            out = alt
    return out


def _word_info(selection: str, sentence: str) -> dict:
    """Lemma (status key), part of speech, dictionary form and translation.

    In German the dictionary form carries article and singular («Handschuhe» →
    «der Handschuh») or is the infinitive of the separable verb («fängt … an» →
    «anfangen»). That form is translated and not the word alone: «fängt» on its
    own is «captura», and the card showed that."""
    si = nlp.selection_info(selection, sentence)
    lemma, pos = si["lemma"], si["pos"]
    phrase = _phrase_info(selection, sentence)
    if phrase:
        return phrase
    # «clau1»: the form dictionary numbers the homographs
    headword, key, word_es = "", re.sub(r"(?<=[^\W\d_])\d+$", "", lemma), ""
    prof = languages.profile()
    if pos == "NOUN" and prof.get("noun_articles"):
        hw = nouns.headword(selection, lemma)
        if hw:
            headword, key, genus = hw
            word_es = _noun_es(key, genus)
    elif si["separable"] or (pos in ("VERB", "AUX") and prof.get("verb_purpose")):
        # The verb alone translates badly («weiß» → «Blancos», «diskutiere» →
        # «Discuta»): it goes in the infinitive, which is also the form studied
        if si["separable"] or lemma != selection.strip().lower():
            headword = lemma
        word_es = _verb_es(lemma, si["separable"])
    itself = slang.reflexive(selection, sentence) and slang.infinitive(selection)
    reflexive, other = bool(itself), None
    if itself:
        # «je me barre»: spaCy says «barre», and «barra» came out
        key, pos = itself, "VERB"
        headword = "" if itself == selection.strip().lower() else itself
    if not itself:
        # «il dupe personne»: spaCy says adverb, and «ingenuo» came out; «Mets ton
        # manteau», noun, and «plato» came out
        verb = next((v for v in verbforms.misread(selection, sentence, lemma, pos)
                     if _is_verb(v)), "")
        if verb:
            if not (nlp.after_subject(selection, sentence) or verbforms.sure(selection)):
                # «une confiance aveugle»: spaCy gets it wrong the other way round. If the
                # sentence says «ciega», _book_senses comes back to this
                other = {"pos": pos, "headword": headword, "gloss_key": key,
                         "as_verb": False, "other": None}
                if word_es:
                    other["word_es"] = word_es
            if prof.get("verb_purpose"):
                word_es = _verb_es(verb)
            itself, headword, key, pos = verb, verb, verb, "VERB"
            reflexive = False
        elif pos == "VERB" and lemma != selection.strip().lower() and nlp.found_verb(selection, sentence) and _is_verb(lemma):
            itself, headword, key = lemma, lemma, lemma     # «souviens» alone came out as «recuerdo»
    if not word_es and not itself:
        itself = _only_a_verb(selection, sentence, lemma, pos)
        if itself:
            headword, key, pos = itself, itself, "VERB"
    if not word_es and not itself:
        # «Adeu» for «adéu»: the gloss and the translation come from the accented
        # entry. The word status key is still the lemma.
        entry = _respelled(pos, key, lemma, selection)
        if entry:
            key, word_es = entry, translate.translate(entry)
        elif not headword and not _known_word(lemma, selection):
            # «tu kiffes»: spaCy says «kiffe», a noun, which is in no dictionary; as a
            # verb it is «kiffer», which is
            alt = next(((a, p) for a, p in nlp.other_lemmas(selection, sentence)
                        if a != lemma and _known_word(a)), None)
            if alt:
                headword, key, pos = alt[0], alt[0], alt[1]
    if languages.active_code() == "es" and pos in ("VERB", "AUX") and basics.senses("es", f"{lemma}se", "verb") \
            and expressions.done_to_oneself(selection, sentence):
        headword = f"{lemma}se"
        word_es = _verb_es(headword)
    mt = not word_es
    word_es = word_es or _word_es(selection, key if headword == key else lemma)
    if prof.get("readings"):
        headword = _guarded(readings.headword, selection, lemma, pos, sentence) or headword
    return {"lemma": lemma, "pos": pos, "headword": headword,
            "gloss_key": key, "word_es": word_es, "mt": mt,
            "reflexive": reflexive, "as_verb": bool(itself), "other": other, "sentence": sentence}


def _phrase_info(selection: str, sentence: str) -> dict | None:
    """_word_info for several words that are a dictionary expression:
    «fait semblant» → faire semblant, «fingir, simular»."""
    if len(expressions.split(selection)) < 2:
        return None
    try:
        x = next(iter(expressions.find(selection, sentence, _book())), None)
    except Exception as e:                              # noqa: BLE001
        failures.warn_once("expressions", "sin expresiones en la tarjeta", e)
        return None
    if not x:
        return None
    entry = x["entry"]
    same = entry.lower() == selection.strip().lower().replace("’", "'")
    return {"lemma": entry.lower(), "pos": "EXPR", "headword": "" if same else entry,
            "gloss_key": entry, "word_es": x["es"], "mt": False,
            "reflexive": False, "as_verb": False}


_FR_DETERMINERS = (r"(?:une?|ma|mon|mes|ta|ton|tes|sa|son|ses|des|cet|cette|ces|nos|vos|leurs?"
                   r"|chaque|quelles?)")


def _only_a_verb(selection: str, sentence: str, lemma: str, pos: str) -> str:
    """The infinitive of a form that is in no dictionary, or ''.

    «la roue tourne»: spaCy says «tourn», an adjective, and the accent that
    seemed to be missing made it «tourné», «agrio». Not so with a name («Marie»
    isn't marier), a noun («une copine») or a feminine («prête», from «prêt»)."""
    word = selection.strip().lower()
    if pos == "PROPN" or _known_word(lemma, selection) or re.search(
            rf"\b{_FR_DETERMINERS}\s+{re.escape(word)}\b", sentence, re.I):
        return ""
    verb = next((v for v in verbforms.infinitives(word) if _is_verb(v)), "")
    if not verb or pos in ("VERB", "AUX"):
        return verb
    base = re.sub(r"(?:es|e|s)$", "", word)
    adjective = base != word and any(
        _kind(p) == "adj" for _, p in _dict().lookup(base) + wikdict.lookup(base) + wikdict.translations(base))
    return "" if adjective else verb


def _means_something(word: str) -> bool:
    """Does a dictionary give it a meaning of its own, and not just «plural of…»? With
    no dictionary there is no way to know, and the answer is yes."""
    return bool(not wikdict._cons() or _dict().lookup(word) or wikdict.meanings(wikdict.lookup(word, limit=12)))


def _is_verb(word: str) -> bool:
    """Does any dictionary list it as a verb?"""
    rows = _dict().lookup(word) + wikdict.lookup(word) + wikdict.translations(word)
    return (bool(basics.senses(languages.active_code(), word, "verb"))
            or any(_kind(p) == "verb" for _, p in rows)
            or any(x["pos"] == "verb" for x in slang.lookup(word)))


def _respelled(pos: str, *terms: str, only_one: bool = False) -> str:
    """The entry for a word written without its accents: «Adeu» → «adéu».

    Netflix writes «Adeu», the dictionary only knows «adéu», and the
    translator, given the unaccented word, made up «adeo». A word that exists
    is left alone: «te» has an entry and doesn't become «té», and «més» has no
    glosses but is in the bidix (see _known_word). If there are several
    («italia»: «italià» and «itàlia»), the one with the word's part of speech
    wins and, failing that, the most frequent; with only_one, none. If the
    dictionary fails, '': everything is done as before."""
    terms = tuple(t for t in dict.fromkeys(terms) if t)
    want = _GLOSS_POS.get(pos or "", set())
    try:
        if any(wikdict.lookup(t, limit=1) for t in terms):
            return ""
        cands = next((c for t in terms if (c := wikdict.respellings(t))), [])
        if not cands or (only_one and len(cands) > 1) or _known_word(*terms):
            return ""
        return max(cands, key=lambda w: (
            any(p in want for _, p in wikdict.lookup(w, limit=12)), nlp.zipf(w)))
    except Exception:                                  # noqa: BLE001
        return ""


def _known_word(*terms: str) -> bool:
    """The word exists even if it has no glosses.

    The Catalan gloss dictionary has about 3,200 words: it lacks «més»,
    «placa» or «sòl», which have an accented twin («mes», «plaça», «sol»), and
    without this they turned into those. Apertium's bidix knows them. Since it
    works on lemmas, all the lemmas of the form in the forms dictionary count
    («salva» → «salvar»), without the number Softcatalà uses to tell
    homographs apart («angles» → «angle1»)."""
    lemmas = set(terms)
    for t in terms:
        lemmas |= {lemma for lemma, _ in forms.lookup(t)}
    lemmas = {re.sub(r"\d+$", "", x.lower()) for x in lemmas}
    d = _dict()
    return any(d.lookup(x) or wikdict.lookup(x, limit=1) for x in lemmas if x)


# Words in the text: letters, with the punt volat inside («pel·lícula»);
# apostrophes and hyphens split them («D'acord» → «D», «acord»).
_LETTERS = re.compile(r"[^\W\d_]+(?:·[^\W\d_]+)*")


def _same_case(word: str, like: str) -> str:
    if len(like) > 1 and like.isupper():
        return word.upper()
    return word[:1].upper() + word[1:] if like[:1].isupper() else word


def _respell_text(text: str) -> str:
    """The text with words written without their accents corrected.

    The translator leaves «Adeu» as is («D'acord. Adeu.» → «De acuerdo.
    Adeu.»); with «Adéu» it says «Adiós». Only a word that doesn't exist and
    has a single accented entry is changed: «Italia» could be «italià» or
    «itàlia», so it stays as it is."""
    try:
        maybe = wikdict.respellable({m.group(0) for m in _LETTERS.finditer(text)})
    except Exception:                                  # noqa: BLE001
        return text

    def fix(m: re.Match) -> str:
        w = m.group(0)
        entry = _respelled("", w, only_one=True) if w in maybe else ""
        return _same_case(entry, w) if entry else w
    return _LETTERS.sub(fix, text) if maybe else text


def _sentence_es(text: str) -> str:
    """translate.sentence() with words written without their accents already
    corrected (see _respell_text). The original line doesn't change."""
    return translate.sentence(colloquial.plain(_respell_text(text)))


def _card_es(text: str, context: str = "") -> str:
    """The sentence that goes on the card: DeepL if there's a key, and if not
    (or if it fails) the local translator."""
    return deepl.translate(text, context) or _sentence_es(text)


def _around(segs: list, first: int, last: int | None = None) -> str:
    """The two lines before and the one after: context for DeepL."""
    last = first if last is None else last
    near = segs[max(first - 2, 0):first] + segs[last + 1:last + 2]
    return "\n".join(x.get("text", "") for x in near)


def _noun_es(lemma: str, genus: str) -> str:
    """Translation of a noun in dictionary form.

    On its own, the translator makes things up («Imkerei» → «Apionabos»,
    «Hund» → «Perros»); with «der» it reads it as genitive («der Honig» → «de
    la miel»). With the indefinite article it gets it right («ein Schlüssel» →
    «una llave», not «la clave»), and that is turned into the definite one:
    that way it also gives the gender in Spanish."""
    ind = (languages.profile().get("noun_indefinite") or {}).get(genus)
    out = translate.translate(f"{ind} {lemma}" if ind else lemma).strip().rstrip(".:;,")
    if not ind:
        return _lower1(out)
    swaps = ((("un ", "el "), ("una ", "la ")) if languages.base_code() == "es"
             else (("a ", ""), ("an ", "")))
    for a, b in swaps:
        if out.lower().startswith(a):
            return b + out[len(a):]
    return _lower1(out)


def _strip_lead(out: str, leads: tuple[str, ...]) -> str:
    for a in leads:
        if out.lower().startswith(a):
            return out[len(a):]
    return out


def _verb_es(lemma: str, particle: str = "") -> str:
    """Translation of the infinitive. On its own, the translator takes it for
    an imperative or a noun («aufstehen» → «Levántate», «fernsehen» →
    «Televisión»); in «um aufzustehen» / «um zu wissen» the infinitive comes
    out («para levantarse», «para saber») and the «para» is removed."""
    prof = languages.profile()
    if particle and lemma.startswith(particle) and prof.get("separable_purpose"):
        phrase = prof["separable_purpose"].format(p=particle, v=lemma[len(particle):])
    elif prof.get("verb_purpose"):
        phrase = prof["verb_purpose"].format(v=lemma)
    else:
        return _lower1(translate.translate(lemma))
    out = translate.translate(phrase).strip().rstrip(".:;,")
    return _lower1(_strip_lead(out, ("para ", "in order to ", "to ")))


def _lower1(s: str) -> str:
    """«Gente» → «gente»: the translator capitalises what it translates alone."""
    return s[:1].lower() + s[1:] if s[:1].isupper() and s[1:2].islower() else s


def _card_word(info: dict) -> str:
    """Translation for the card: with the dictionary form in front if there is
    one («der Handschuh — el guante»), which is what has to be memorised."""
    if info["headword"]:
        return f"{info['headword']} — {info['word_es']}"
    return info["word_es"]


def _seg_index(segs: list, idx: int, start: float | None) -> int:
    """Index of the line that starts at `start`.

    Lines arrive while the user is watching (Whisper in windows) and get
    inserted before others: the number the browser has may already point to a
    different line. The start doesn't change. Without `start`, idx is used;
    with it, the line that starts there. If none starts there (a new pass
    replaced the transcript) it returns -1: never another line with that
    number. CAREFUL: -1 in a Python list is the LAST line; callers must check
    for it."""
    if start is None:
        return idx
    if 0 <= idx < len(segs) and abs(segs[idx]["start"] - start) <= 0.001:
        return idx
    for i, g in enumerate(segs):
        if abs(g["start"] - start) <= 0.001:
            return i
    return -1


# Version of the translations stored per line: earlier ones (unmarked) were
# made without splitting the sentences and sometimes have only one.
_ES_V = 2


def _es_old(seg: dict) -> bool:
    return (bool(seg.get("text_es")) and seg.get("es_by") != "deepl"
            and seg.get("es_v") != _ES_V)


def _segment_es_at(sid: str, idx: int, start: float | None = None,
                   best: bool = False) -> tuple[int, str, str]:
    """(final index, the segment's text_es, who translated it); creates it if
    missing.

    best: the line of a word being looked up. With a DeepL key, DeepL is asked
    even if there is already a local translation, and the result is saved: next
    time it doesn't use up quota. The double line and the rest of the episode,
    never.

    The index is resolved with `start` against this read, and again against
    the one under the lock: a Whisper window may have moved the lines between
    the endpoint's read and this one, or during the translation.

    The (slow) translation runs outside the lock; the write re-reads the
    transcript inside it so as not to overwrite concurrent translations or
    revive an old transcript if a retranscription got in between."""
    s = db.get_session(CON, sid)
    if not s:
        return idx, "", ""
    segs = json.loads(s["transcript_json"])
    idx = _seg_index(segs, idx, start)
    if not 0 <= idx < len(segs):
        return idx, "", ""
    base = languages.base_code()
    # the cache records which base language it was translated into ("es" if
    # unmarked, which is what old translations were); another base invalidates it
    text, by = segs[idx]["text"], segs[idx].get("es_by", "")
    have = (segs[idx].get("text_es") or "") if segs[idx].get("es_b", "es") == base else ""
    old = _es_old(segs[idx])
    if have and not old and (by == "deepl" or not best):
        return idx, have, by
    es = deepl.translate(text, _around(segs, idx)) if best else ""
    by = "deepl" if es else ""
    if not es and have and not old:
        return idx, have, ""
    es = es or _sentence_es(text)
    if not es:
        return idx, have, ""
    with db.LOCK:
        s2 = db.get_session(CON, sid)
        if not s2 or s2["language"] != s["language"]:     # made as if it were in the other one
            return idx, es, by
        segs2 = json.loads(s2["transcript_json"])
        idx = _seg_index(segs2, idx, start)
        if not 0 <= idx < len(segs2) or segs2[idx].get("text") != text:
            return idx, es, by             # retranscribed meanwhile: don't overwrite
        if (by or not segs2[idx].get("text_es") or _es_old(segs2[idx])
                or segs2[idx].get("es_b", "es") != base):
            segs2[idx]["text_es"] = es
            segs2[idx]["es_b"] = base
            segs2[idx]["es_v"] = _ES_V
            segs2[idx].pop("es_by", None)
            if by:
                segs2[idx]["es_by"] = by
            db.update_transcript(CON, sid, json.dumps(segs2), s2["model_size"],
                                 s2["srt_source"], s2.get("tok_version") or 0)
    return idx, es, by


DEFAULT_SETTINGS = {
    "deck": "LinguaMiner::Mining", "anki_port": None, "language": "ca",
    # did someone choose it, or is it the default? The guide doesn't allow
    # downloading until one is chosen: Catalan came preselected, and whoever
    # didn't notice downloaded it
    "language_chosen": False,
    # the setup guide: "on" from the first launch until it is finished or closed
    # ("done"), and whether Netflix or own videos are going to be watched
    "guide": "", "guide_where": "",
    # each language's deck: "deck" is the active language's one, and on switching
    # language it is saved here and the new one's is restored
    "deck_by_lang": {},
    "sub_scale": 1.0, "dual_default": False, "autopause_default": False,
    # the translation under the line comes blurred, until it is asked for
    "dual_blur": False,
    "speed_default": 1.0, "ipa_enabled": True, "online_enabled": False,
    # looks on GitHub for a new version, once a day
    "update_notice": True,
    # "the Chrome extension is missing", at the top of the library, until it is closed
    "ext_notice": True,
    "ext_seen": False,        # the extension has already opened the app once
    # "auto" = the browser decides (i18n.js); anyone who already has a saved
    # language keeps it, this only affects new installs
    # "auto" = the browser decides (i18n.js); anyone who already has a saved
    # language keeps it, this only affects new installs
    "audio_trim": False, "ui_lang": "auto", "base_language": "auto",
    # sentences per card: 1 = the word's; 2 = + the previous one; 3 = + the next
    "card_sentences": 1,
    "card_examples": 2,
    # minimum zipf to recommend a word (0-7). Only frequent words that aren't
    # proper nouns are recommended (vocabulary level).
    "rec_min_zipf": 3.5,
    # when turning the page in the reader, do the words left untouched become
    # known? Off: it is turned on by hand and can always be undone.
    "reader_mark_known": False,
    # card template in Anki: "reading" (word and sentence on the front) or
    # "listening" (only image and audio on the front, to train the ear)
    "card_layout": "reading",
    # what the card asks: the word, or the whole sentence
    "card_kind": "word",
    # on its back: "both" (translation and definition) or only the "definition"
    "card_back": "both",
    # how big its picture is, and so what it weighs: media.PICTURES
    "card_picture": "light",
    # making a card also asks the AI model for its explanation (explain.py). Off: until it
    # is turned on, nothing is sent without pressing «Explain it»
    "explain_cards": False,
    # the note types of theirs that were chosen, and where things go in each (anki.py)
    "note_types": {"use": {"word": "", "sentence": ""}, "fields": {"word": {}, "sentence": {}}},
    "keymap": {"prev": "a", "next": "d", "replay": "s", "mine": "q",
               "subs": "w", "browser": "g", "copy": "c", "dual": "e",
               "reveal": "v", "autopause": "p", "dictation": "t", "fullscreen": "f", "recommended": "r"},
}


def _keymap(chosen: dict) -> dict:
    """The default keys with the ones the person chose on top. An action that came in a
    later version may bring a letter they had already put on another one: theirs stays,
    and the new action takes a free one. Two on the same key, and no key could be
    changed again (they can't repeat). K and Y have a fixed use in the player."""
    km = {**DEFAULT_SETTINGS["keymap"], **chosen}
    for act in km:
        if act not in chosen and km[act] in chosen.values():
            taken = {*km.values(), "k", "y"}
            km[act] = next((c for c in string.ascii_lowercase if c not in taken), km[act])
    return km


def _settings() -> dict:
    s = {k: (dict(v) if isinstance(v, dict) else v)
         for k, v in DEFAULT_SETTINGS.items()}
    saved = config.read_settings()
    for k, v in saved.items():
        if k == "keymap" and isinstance(v, dict):
            s["keymap"] = _keymap(v)
        else:
            s[k] = v
    # existing users chose their language before this flag existed
    s["language_chosen"] = saved.get("language_chosen", "language" in saved)
    return s


def _save_settings(s: dict):
    config.write_settings(s)


def _lang() -> str:
    return languages.active_code()


def _fmt_ts(secs: float) -> str:
    m, s = divmod(int(secs), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------- health / setup ----------

@app.get("/api/health")
def health():
    return {"ok": True, "anki": anki.is_up(_settings().get("anki_port")),
            "translator": translate.is_downloaded(),
            # what is degraded right now: the frontend shows it so the user knows
            # it isn't normal and can report it
            "degraded": failures.active(translate.is_downloaded()),
            "degraded_keys": failures.keys(translate.is_downloaded())}


@app.post("/api/window/show")
def window_show():
    """What the app asks when it is opened again (desktop.py)."""
    return {"window": instance.show_window()}


def _setup_checks() -> dict:
    """Readiness status for the first-run wizard."""
    import shutil
    prof = languages.profile()
    dl = config.MODELS_DIR
    # A language with no Apertium dictionary or forms table to download (all
    # except Catalan and French) has them "ready" by definition. Before, it only
    # checked whether the file existed, which never happens: the wizard kept
    # asking for a download that downloaded nothing.
    return {
        "ffmpeg": media.ffmpeg_available(),   # PATH or downloadable static binary
        "espeak": bool(shutil.which("espeak-ng") or shutil.which("espeak")),
        "spacy": spacy_models.available(prof["spacy"]),
        "translator": translate.is_downloaded(),
        "forms": not prof.get("forms_url")
                 or (dl / "forms.sqlite").exists()
                 or (dl / f"forms-{_lang()}.sqlite").exists(),
        "dictionary": not prof.get("bidix_url")
                      or (dl / prof["bidix_file"]).exists(),
        "tts": piper_tts.is_downloaded(),
        "anki": anki.is_up(_settings().get("anki_port")),
    }


def _apps_there() -> dict:
    """Anki and a browser of Chrome's family, for the list of what there is to have. Only
    where they are usually installed: not finding one means offering its page, nothing else."""
    if sys.platform == "darwin":
        def there(*names):
            return any((root / f"{n}.app").exists() for n in names
                       for root in (Path("/Applications"), Path.home() / "Applications"))
        return {"anki": there("Anki"), "chrome": there(*MAC_CHROMES)}
    if sys.platform == "win32":
        found = any((Path(r) / p).is_file()
                    for k, p in (("LOCALAPPDATA", "Programs/Anki/anki.exe"), ("ProgramFiles", "Anki/anki.exe"))
                    if (r := os.environ.get(k)))
    else:
        found = bool(shutil.which("anki"))
    return {"anki": found, "chrome": bool(_chrome_commands())}


@app.get("/api/diagnostics")
def diagnostics_report(request: Request, extra: str = ""):
    """Report for reporting a problem. NOTHING is sent: it returns the text and
    the GitHub URL with the issue drafted, so the user can read it, edit it if
    they like and decide whether to send it."""
    if not _is_local_client(request):
        return _err("err.host_only", "solo desde el equipo anfitrión", 403)
    from . import diagnostics
    return {"report": diagnostics.report(extra),
            "issue_url": diagnostics.issue_url(extra)}


@app.get("/api/setup-status")
def setup_status():
    c = _setup_checks()
    # "ready to mine" = the essentials (media + translation); Anki and espeak
    # are desirable but the app works with a queue / without IPA.
    ready = c["ffmpeg"] and c["translator"] and c["dictionary"]
    return {"checks": c, "ready": ready, "apps": _apps_there(),
            "has_sessions": len(db.list_sessions(CON)) > 0,
            "has_cards": db.has_cards(CON),
            "job": jobs.running_with_label("setup")}


@app.post("/api/setup/download")
def setup_download():
    """Pre-downloads translator + dictionaries (avoids the first-use surprise)."""
    if running := jobs.running_with_label("setup"):    # the page was reloaded
        return {"job_id": running}

    def work(jid):
        prof = languages.profile()
        _forget_failed_dictionaries()
        split = True
        if not spacy_models.available(prof["spacy"]):
            jobs.set_progress(jid, 0.05, f"Modelo lingüístico {prof['name']}…",
                              key="job.spacy", args=(prof["name"],))
            try:
                # Into the data folder, not the venv: `uv sync` and recreating the
                # venv wiped out the ones `spacy download` installed
                spacy_models.install(prof["spacy"])
                nlp.forget_models()
                db.split_again(CON, _lang())
            except Exception as e:
                split = False
                # Without it a simpler one is used. A failed download mustn't take
                # down the whole job (translator and dictionaries included), but it
                # is said at the end.
                _log.warning("modelo spaCy %s no disponible: %s — sigo con el "
                             "tokenizador regex", prof["spacy"], e)
        jobs.set_progress(jid, 0.1, "Descargando el traductor…",
                          key="job.translator")
        if not translate.is_downloaded():
            try:
                translate.download()
            except Exception as e:
                if net.is_offline(e):
                    _log.warning("el traductor no baja, sin conexión: %s", e)
                    raise jobs.JobError("err.no_net", "No se pudo descargar. Comprueba "
                                        "tu conexión y vuelve a intentarlo.") from e
                raise
        if prof.get("bidix_url"):
            jobs.set_progress(jid, 0.6, "Diccionario de acepciones…",
                              key="job.bidix")
            _dict()
        if prof.get("forms_url"):
            jobs.set_progress(jid, 0.75, "Diccionario de formas (~66 MB)…",
                              key="job.forms")
            forms.lookup("hola")      # triggers download+build
        if prof.get("noun_lexicon"):
            jobs.set_progress(jid, 0.85, "Sustantivos: género y plurales…",
                              key="job.nouns")
            nouns.lookup("Hund")      # triggers download+build
        jobs.set_progress(jid, 0.9, "Glosas del Wikcionario…",
                          key="job.gloss")
        wikdict.prepare()
        slang.prepare()
        jobs.set_progress(jid, 0.95, "Voz neural (Piper)…",
                          key="job.voice")
        try:
            if not piper_tts.is_downloaded():
                piper_tts.download()
        except Exception:
            pass                          # degrada a espeak
        translate.forget_failure()
        piper_tts.forget_failure()
        failures.forget_language()
        return {"ok": True, "spacy": split}

    return {"job_id": jobs.start(work, label="setup")}


# ---------- sharing mode (local network / tailnet) ----------

@app.get("/api/share/status")
def share_status():
    return share.status()


@app.post("/api/share/start")
def share_start():
    return share.start()


@app.post("/api/share/stop")
def share_stop():
    return share.stop()


@app.get("/api/share/qr")
def share_qr(url: str):
    return Response(share.qr_svg(url), media_type="image/svg+xml")


# cache of the home page stats: re-reading every transcript on each load made
# the library slower and slower. It is invalidated when the transcript
# (updated_at) or any word status (ws_version) changes.
_META_CACHE: dict = {}


def _ws_version() -> str:
    r = CON.execute(
        "SELECT MAX(updated_at), COUNT(*) FROM word_status").fetchone()
    return f"{r[0] or ''}|{r[1]}"


_THUMBS_NOW: dict = {}            # session -> thread making its thumbnail
_THUMBS_LOCK = threading.Lock()
_THUMBS_SLOTS = threading.Semaphore(2)
_THUMBS_WAIT = 1.0                # seconds the library waits for the new ones


def _make_thumb(full: dict, thumb: Path, failed: Path) -> None:
    part = thumb.with_name(f"part-{thumb.name}")
    try:
        with _THUMBS_SLOTS:
            if full["source_type"] == "asbplayer":
                _card_picture(full, part)
            else:
                media.snapshot(_stream_src(full),
                               max(1.0, (full["duration_secs"] or 10) * 0.12), str(part))
        config.put_in_place(part, thumb)           # whole: the library may be asking right now
    except Exception:
        # dead/slow URL: mark it so it isn't retried on every load
        failed.touch()
    finally:
        part.unlink(missing_ok=True)
        _THUMBS_NOW.pop(full["id"], None)


def _card_picture(full: dict, out: Path) -> None:
    """An episode on a site has no video of ours to take a frame from: its
    thumbnail is the picture of its first card."""
    image = next(x["image_file"] for x in json.loads(full["transcript_json"]) if x.get("image_file"))
    still = out.with_suffix(".img")
    try:
        still.write_bytes(imgsize.first_frame((config.MEDIA_DIR / Path(image).name).read_bytes()))
        media.snapshot(str(still), 0, str(out))
    finally:
        still.unlink(missing_ok=True)


def _thumb_mark(sid: str, source_type: str) -> Path:
    """The "don't retry" mark. That of an episode on a site only says that it has no
    picture yet: it goes away with its first card."""
    return config.MEDIA_DIR / f"thumb-{sid}.{'nopic' if source_type == 'asbplayer' else 'failed'}"


def _missing_thumbs(rows: list[dict]) -> None:
    """Makes the missing thumbnails aside. That of a video of your own takes a
    moment and gets there in time; a link that didn't answer took 45 seconds with
    the whole library waiting, and now its card comes without a picture."""
    new = []
    with _THUMBS_LOCK:
        for r in rows:
            sid = r["id"]
            thumb = config.MEDIA_DIR / f"thumb-{sid}.jpg"
            failed = _thumb_mark(sid, r["source_type"])
            if sid in _THUMBS_NOW or thumb.exists() or failed.exists():
                continue
            if full := db.get_session(CON, sid):
                th = _THUMBS_NOW[sid] = threading.Thread(
                    target=_make_thumb, args=(full, thumb, failed), daemon=True)
                th.start()
                new.append(th)
    limit = time.monotonic() + _THUMBS_WAIT
    for th in new:
        th.join(max(0.0, limit - time.monotonic()))


def _session_meta(row: dict, statuses: dict, wsv: str) -> dict:
    """Thumbnail + comprehension stats for the home cards."""
    sid = row["id"]
    thumb = config.MEDIA_DIR / f"thumb-{sid}.jpg"
    row["thumb"] = f"/media/thumb-{sid}.jpg" if thumb.exists() else None
    key = (id(CON), sid, row.get("updated_at"), wsv)
    cached = _META_CACHE.get(key)
    if cached is None:
        full = db.get_session(CON, sid)
        try:
            segs = json.loads(full["transcript_json"])
        except Exception:
            segs = []
        total = known = 0
        new_lemmas = set()
        for seg in segs:
            for t in seg.get("tokens", []):
                if t.get("is_word") and t.get("lemma"):
                    st = statuses.get(t["lemma"], "unknown")
                    if st == "ignored":
                        continue
                    total += 1
                    if st == "known":
                        known += 1
                    elif st == "unknown":
                        new_lemmas.add(t["lemma"])
        cached = {"comp_pct": round(known / total * 100) if total else None,
                  "new_words": len(new_lemmas) if total else None}
        if len(_META_CACHE) > 500:
            _META_CACHE.clear()
        _META_CACHE[key] = cached
    row.update(cached)
    return row


@app.get("/api/sessions")
def sessions():
    statuses = db.word_statuses(CON, _lang())
    wsv = _ws_version()
    rows = db.list_sessions(CON, languages.active_code())
    _missing_thumbs(rows)
    return [_session_meta(r, statuses, wsv) for r in rows]


@app.get("/api/sessions/{sid}")
def session_detail(sid: str, request: Request):
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    s["transcript"] = json.loads(s.pop("transcript_json"))
    s["kept"] = bool(s.pop("whisper_kept"))       # what was transcribed can come back
    if s["transcript"] and (s.get("tok_version") or 0) < nlp.TOK_VERSION:
        from_subs = s.get("srt_source") in ("youtube_subs", "youtube_auto", "srt", "track")
        for seg in s["transcript"]:
            if from_subs:
                # Sessions opened before the fix: «… gegrillt!" sub9» and «(Handy)».
                # No segment is deleted (cards point to its index): if nothing
                # is left, it stays as it was.
                clean = subs.strip_annotations(subs.BAR.sub(" ", re.sub(r"\s+sub\d+$", "", seg["text"])))
                seg["text"] = clean or seg["text"]
            seg["tokens"] = nlp.tokenize(seg["text"])
            if seg.get("text_es") and _respell_text(seg["text"]) != seg["text"]:
                # translated with «Adeu» as is: the frontend asks for it again
                seg.pop("text_es")
                seg.pop("es_b", None)
        db.update_transcript(CON, sid, json.dumps(s["transcript"]),
                             s["model_size"], s["srt_source"],
                             nlp.TOK_VERSION)
        s["tok_version"] = nlp.TOK_VERSION
    for seg in s["transcript"]:
        if _es_old(seg):
            seg.pop("text_es")             # the page asks for it again on arrival
    # the language its lines are in, if it isn't this one. Only to whom can change it
    s["seems"] = other_language.of_session(s, s["transcript"]) if _is_local_client(request) else ""
    s["word_statuses"] = db.word_statuses(CON, _lang())
    # don't follow a job that was already told to stop (own .srt)
    s["live_job"] = (None if sid in _TR_STOP
                     else jobs.running_with_label(f"transcribe:{sid}"))
    if s["source_type"] == "url":
        s["media_url"] = s["media_path"]
        s["is_hls"] = ".m3u8" in s["media_path"].lower()   # direct HLS link
    elif s["source_type"] == "stream":
        s["media_url"] = ""            # the frontend asks for /stream-url (fresh URL)
    else:
        s["media_url"] = "/media-file/" + sid
    return s


class LanguageReq(BaseModel):
    language: str


@app.post("/api/sessions/{sid}/language")
def session_language(sid: str, req: LanguageReq):
    """The language a video is in, said by the person. The one it has: it is right, and is
    not asked again. Another: the video changes to it, and so does the app, as with the
    language menu; without that, its words would still be looked up in the other one."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    if req.language == s["language"]:
        db.leave_language(CON, sid)
        return {"ok": True}
    # first the app: if the video is opened meanwhile, its words are split in the new one
    saved = post_settings({"language": req.language})
    if isinstance(saved, JSONResponse):
        return saved
    with db.LOCK:                          # a transcription under way sees it before saving
        if jobs.running_with_label(f"transcribe:{sid}"):
            _TR_STOP.add(sid)              # it is listening in the wrong language
        db.change_language(CON, sid, req.language)
    return {"ok": True}


_SUBS_OF = re.compile(r"(\.[A-Za-z][\w-]*)?\.(srt|vtt)", re.I)      # «.srt», «.ca.vtt»


def _own_files(s: dict) -> list[Path]:
    """The copies LinguaMiner keeps of a session's video or book: the one it plays,
    the original it was converted from and its subtitles.

    Only what is in the downloads folder: we never touch external paths. We
    compare resolved paths, to avoid surprises with links. And nothing if another
    session uses them (the same YouTube video imported twice is one file)."""
    kinds = ("local", "youtube", "text")
    if s["source_type"] not in kinds or not s["media_path"]:
        return []
    mp = Path(s["media_path"]).resolve()
    if config.DL_DIR.resolve() not in mp.parents:
        return []
    others = CON.execute("SELECT media_path FROM sessions WHERE id<>? AND source_type IN (?,?,?)",
                         (s["id"], *kinds)).fetchall()
    if any(Path(r[0] or "").stem == mp.stem for r in others):
        return []
    return [f for f in mp.parent.iterdir() if f.is_file() and (
        f.stem == mp.stem
        or f.name.startswith(mp.stem) and _SUBS_OF.fullmatch(f.name[len(mp.stem):]))]


@app.delete("/api/sessions/{sid}")
def delete_session(sid: str):
    """Deletes a library session: row + cards + associated media (thumbnail,
    condensed audio and the copies in the downloads folder). An admin action (see
    guest_gate): guests can't delete."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    db.delete_session(CON, sid)
    _WEB_MEDIA.pop(sid, None)
    # thumbnail + its "don't retry" mark
    names = (f"thumb-{sid}.jpg", f"thumb-{sid}.failed", f"thumb-{sid}.nopic", f"condensed-{sid}.mp3")
    try:
        own = _own_files(s)
    except OSError:
        own = []
    for f in [*(config.MEDIA_DIR / n for n in names), *own]:
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass
    return {"ok": True}


@app.get("/media-file/{sid}")
def media_file(sid: str):
    s = db.get_session(CON, sid)
    if not s or not Path(s["media_path"]).is_file():
        return JSONResponse({"error": "not found"}, status_code=404)
    return FileResponse(s["media_path"])


class PosReq(BaseModel):
    pos: float
    film: bool = False                   # the second of a film on its page, not a line of the reader
    page: str = ""                       # and the address of that page


@app.post("/api/sessions/{sid}/position")
def save_position(sid: str, req: PosReq, request: Request):
    """Guarda dónde se dejó el video para reanudar la próxima vez."""
    # JSON has no infinity: once saved, the library would stop loading
    if not math.isfinite(req.pos):
        return JSONResponse({"error": "bad position"}, status_code=400)
    here = _is_local_client(request)
    if req.film:
        # only from here: it is what this computer's Chrome will be asked to open
        page = req.page if here and len(req.page) <= 4000 and stream.web_host(req.page) else ""
        db.set_film_pos(CON, sid, req.pos, page)
    else:
        db.set_resume_pos(CON, sid, req.pos)
    if here and jobs.running_with_label(f"transcribe:{sid}"):
        _TR_PLAY[sid] = req.pos          # what is coming from there is transcribed first
    return {"ok": True}


class SyncReq(BaseModel):
    offset: float = Field(ge=-36_000, le=36_000)
    rate: float = Field(1.0, ge=0.5, le=2)


def _on_film(t: float, offset: float = 0.0, rate: float = 1.0) -> float:
    """When what a line has at `t` is said in the film (sub_offset, sub_rate)."""
    return max(0.0, t * rate + offset)


@app.post("/api/sessions/{sid}/sync")
def save_sync(sid: str, req: SyncReq):
    """How far this film's subtitles are, for the next time too."""
    with _ASB_LOCK:
        s = db.get_session(CON, sid)
        if not s:
            return JSONResponse({"error": "not found"}, status_code=404)
        db.set_sync(CON, sid, req.offset, req.rate)
        if not _streaming_site(s):
            return {"ok": True}
        # What the extension recorded for a line while it was elsewhere is the voice of
        # another one: it is recorded again when it is needed.
        segs, again = json.loads(s["transcript_json"]), []
        for seg in segs:
            moved = _on_film(seg["start"], req.offset, req.rate) - _on_film(seg["start"], s["sub_offset"], s["sub_rate"])
            if abs(moved) > 0.5 and (seg.get("audio_file") or seg.get("image_file")):
                seg.pop("audio_file", None)
                seg.pop("image_file", None)
                again.append(seg["start"])
        if not again:
            return {"ok": True}
        db.update_transcript(CON, sid, json.dumps(segs), s["model_size"], s["srt_source"], s["tok_version"])
    return {"ok": True, "again": again}


def _sync_follows(sid: str, old: list, new: list):
    """The subtitles were loaded again. If they are other ones, how far the ones before
    were says nothing about them."""
    def lines(segs):
        return {(round(x["start"], 1), x["text"]) for x in segs}
    a, b = lines(old), lines(new)
    if len(a & b) * 2 < min(len(a), len(b)) or not a:
        db.set_sync(CON, sid, 0.0, 1.0)


def _norm(s: str) -> str:
    """lowercase without accents, so searching 'cami' finds 'camí'."""
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", (s or "").lower())
                   if unicodedata.category(c) != "Mn")


@app.get("/api/search")
def search(q: str):
    """Searches for `q` in the subtitles of the whole library of the active
    language. Returns, per session, the matching lines (with index and time)."""
    needle = _norm(q).strip()
    if len(needle) < 2:
        return {"results": []}
    results = []
    for s in db.list_sessions(CON, languages.active_code()):
        full = db.get_session(CON, s["id"])
        try:
            segs = json.loads(full["transcript_json"])
        except Exception:
            continue
        hits = []
        for i, seg in enumerate(segs):
            if needle in _norm(seg.get("text", "")):
                hits.append({"index": i, "start": seg.get("start", 0),
                             "text": seg.get("text", "")})
            if len(hits) >= 6:
                break
        if hits:
            results.append({"session_id": s["id"], "title": s["title"],
                            "source_type": s["source_type"], "hits": hits})
        if len(results) >= 40:
            break
    return {"results": results}


@app.post("/api/sessions/text")
async def upload_text(file: UploadFile = File(...)):
    """Imports a book or article (.txt, .epub) as a reading session.

    Reuses all the subtitle machinery: sentences go into the same segment
    format, so tokenizing, word statuses, i+1 recommendation and cards work
    without a second path.
    """
    nombre = Path(file.filename or "texto").name or "texto"
    if not nombre.lower().endswith((".txt", ".epub")):
        return _err("err.text_only", "solo .txt o .epub")
    dest = config.DL_DIR / (uuid.uuid4().hex[:6] + "-" + nombre)
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)

    return {"job_id": _read_job(dest, nombre)}


class PasteReq(BaseModel):
    text: str
    title: str = ""


@app.post("/api/sessions/paste")
def paste_text(req: PasteReq):
    """An article copied from somewhere. It is kept as a .txt, and from there on it is one."""
    text = textimport.clean_pasted(req.text[:textimport.MAX_CHARS])
    if not text:
        return _err("err.paste_empty", "no hay texto que leer")
    title = " ".join(textimport.clean_pasted(req.title[:500]).split())[:120]
    dest = config.DL_DIR / (uuid.uuid4().hex[:6] + "-pasted.txt")
    dest.write_bytes(text.encode())
    return {"job_id": _read_job(dest, dest.name, title or textimport.title_of(text))}


def _read_job(dest: Path, nombre: str, title: str = "") -> str:
    """Makes the reading session of a file already in the downloads folder."""
    def work(jid):
        from .transcribe import tokens_for_existing
        jobs.set_progress(jid, 0.2, "Leyendo el texto…", key="job.reading")
        crudo = textimport.read_text(dest)
        jobs.set_progress(jid, 0.45, "Partiendo en frases…",
                          key="job.splitting")
        segs = textimport.to_segments(crudo)
        if not segs:
            raise jobs.JobError("err.no_readable_text",
                                "el archivo no tiene texto legible")
        jobs.set_progress(jid, 0.7, f"Analizando {len(segs)} frases…",
                          key="job.sentences", args=(len(segs),))
        sid = db.create_session(
            CON, language=languages.active_code(),
            # the real name, not the temporary file's: dest has a random prefix so
            # as not to overwrite files, and it showed up in the library
            title=title or textimport.title_from(dest, crudo, nombre),
            source_type="text", media_path=str(dest), srt_source="text",
            model_size="-", duration_secs=float(len(segs)),
            transcript_json=json.dumps(tokens_for_existing(segs)),
            tok_version=nlp.TOK_VERSION)
        return {"session_id": sid, "sentences": len(segs)}

    return jobs.start(work, label="text")


@app.post("/api/sessions/upload")
def upload(file: UploadFile = File(...)):
    """Saves the file and hands remux+analysis to a job with progress (large
    .mkv files take minutes: without a job it looked hung).

    Not `async`: that way it runs in its own thread, and copying a big video
    doesn't stop everything else."""
    safe_name = Path(file.filename or "video").name or "video"
    if safe_name.lower().endswith(subs.FILES):
        return _err("err.only_subs", "eso son solo los subtítulos: abre primero el vídeo y adjúntalos después")
    dest = config.DL_DIR / (uuid.uuid4().hex[:6] + "-" + safe_name)
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    fname = safe_name

    def work(jid):
        def told(p: float):
            jobs.set_progress(jid, 0.05 + 0.75 * p, "Convirtiendo el video si hace falta…", key="job.converting")
        told(0)
        lang = languages.active_code()
        tags = languages.sub_tags(lang)
        tracks, secs = media.inside(dest)
        files = media.lines_files(media.lines_in(tracks, tags), config.DL_DIR / f"lines-{jid}")
        try:
            sound = media.sound_in(tracks, tags)
            playable = media.ensure_browser_playable(dest, config.DL_DIR, sound, files, secs, told,
                                                     silent=media.unheard(tracks, sound))
            jobs.set_progress(jid, 0.8, "Analizando el video…", key="job.analysing")
            track, segs = _best_lines(files, lang)
        finally:
            for f in files:
                f.unlink(missing_ok=True)
        # lines of a track have in model_size its number, to know which one is on
        sid = db.create_session(
            CON, language=lang, title=fname, source_type="local",
            media_path=str(playable), srt_source="track" if segs else "none",
            model_size=str(track["index"]) if segs else "-",
            duration_secs=media.duration(str(playable)),
            transcript_json=json.dumps(segs), tok_version=nlp.TOK_VERSION if segs else 0)
        sidecar = _find_sidecar_subs(dest)
        return {"session_id": sid, "has_sidecar_subs": bool(sidecar)}

    return {"job_id": jobs.start(work, label="upload")}


def _best_lines(files: dict[Path, dict], lang: str) -> tuple[dict | None, list]:
    """The first of these tracks with the whole film in it, and its lines. Many files carry
    the signs apart without saying so, and next to the dialogue it shows: they are few."""
    from .transcribe import tokens_for_existing
    read = []
    for path, track in files.items():
        try:
            read.append((track, subs.read_file(path.read_bytes(), path.name, lang)))
        except Exception as e:                          # noqa: BLE001 - the video opens without them
            _log.warning("los subtítulos %s del vídeo no se pudieron leer: %s", track["index"], e)
    most = max((len(segs) for _, segs in read), default=0)
    for track, segs in read:
        if segs and len(segs) * 3 >= most:
            return track, tokens_for_existing(segs)
    return None, []


def _original(s: dict) -> Path | None:
    """The file a person opened, which stays in the downloads folder next to the one it was
    converted to. None: it isn't there, or the session has none."""
    mp = Path(s["media_path"])
    if s["source_type"] != "local" or mp.parent.resolve() != config.DL_DIR.resolve():
        return None
    return next((f for f in mp.parent.iterdir()
                 if f.stem == mp.stem and f.suffix.lower() not in (*media.BROWSER_OK, ".srt", ".vtt")),
                mp if mp.is_file() else None)


@app.get("/api/sessions/{sid}/tracks")
def session_tracks(sid: str):
    """The subtitles the video carries inside, those in the language studied first."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    src = _original(s)
    tracks = media.inside(src)[0] if src else []
    tags = languages.sub_tags(s["language"])
    return {"tracks": [{k: t[k] for k in ("index", "lang", "title", "forced", "deaf")}
                       for t in sorted(media.readable(tracks), key=lambda t: not media.in_language(t, tags))],
            "pictures": media.only_pictures(tracks)}


class TrackReq(BaseModel):
    index: int


@app.post("/api/sessions/{sid}/track")
def choose_track(sid: str, req: TrackReq):
    """Puts on another of them. In a job: the whole film has to be read to find its lines."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    src = _original(s)
    tracks, secs = media.inside(src) if src else ([], 0.0)
    track = next((t for t in media.readable(tracks) if t["index"] == req.index), None)
    if not track:
        return _err("err.track_gone", "el archivo original ya no está, o no trae esos subtítulos", 404)

    def work(jid):
        from .transcribe import tokens_for_existing

        def told(p: float):
            pct = round(p * 100)
            jobs.set_progress(jid, p, f"Leyendo los subtítulos… {pct} %", key="job.track", args=(pct,))
        told(0)
        files = media.lines_files([track], config.DL_DIR / f"lines-{jid}")
        try:
            media.read_lines(src, files, secs, told)
            segs = [x for f in files if f.exists() for x in subs.read_file(f.read_bytes(), f.name, s["language"])]
        finally:
            for f in files:
                f.unlink(missing_ok=True)
        if not segs:
            raise jobs.JobError("err.track_empty", "Esos subtítulos están vacíos o no se pueden leer.")
        _replace_lines(sid, tokens_for_existing(segs), "track", str(req.index))
        return {"segments": len(segs)}

    label = f"track:{sid}:{req.index}"
    return {"job_id": jobs.running_with_label(label) or jobs.start(work, label=label)}


class UrlReq(BaseModel):
    url: str


@app.post("/api/sessions/url")
def url_session(req: UrlReq):
    """Online video by direct link (.mp4/.m3u8): streaming without download.
    ffmpeg cuts the cards' audio/frame by reading the same URL."""
    url = req.url.strip()
    if not url.startswith(("http://", "https://")):
        return _err("err.bad_url", "la URL debe empezar por http(s)://")

    def work(jid):
        jobs.set_progress(jid, 0.3, "Comprobando el enlace…",
                          key="job.checking")
        dur = media.duration(url)
        if dur <= 0:
            raise jobs.JobError(
                "err.not_direct_video",
                "Ese enlace no es un video directo (parece una página web). "
                "«Ver online» solo sirve para enlaces .mp4/.m3u8. Para sitios "
                "como YouTube o 3cat, usa el botón Importar.")
        title = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1] or url
        sid = db.create_session(
            CON, language=languages.active_code(),
            title=title, source_type="url", media_path=url,
            srt_source="none", model_size="-", duration_secs=dur,
            transcript_json="[]")
        return {"session_id": sid}

    return {"job_id": jobs.start(work, label="url")}


def _stream_subs_transcript(r: dict) -> tuple[str, str]:
    """Downloads and tokenizes the subtitles (study language) of a resolved
    stream. Returns (transcript_json, srt_source). '' if there are none."""
    if not r.get("subs_url"):
        return "[]", "none"
    try:
        from .transcribe import tokens_for_existing
        segs = stream.subtitle_segments(r["subs_url"])
        if r.get("subs_auto"):
            segs = subs.clean_auto(segs)
        if not segs:
            return "[]", "none"
        kind = "youtube_auto" if r.get("subs_auto") else "youtube_subs"
        return json.dumps(tokens_for_existing(segs)), kind
    except Exception as e:
        failures.warn_once("stream-subs",
                           "no pude traer los subtítulos del propio vídeo; "
                           "habrá que transcribir con Whisper", e)
        return "[]", "none"


@app.post("/api/sessions/stream")
def stream_session(req: UrlReq):
    """Smart "watch online": YouTube/3cat/direct → streaming without download.
    Resolves the playable URL with yt-dlp and creates the session."""
    url = req.url.strip()
    if not url.startswith(("http://", "https://")):
        return _err("err.bad_url", "la URL debe empezar por http(s)://")

    def work(jid):
        jobs.set_progress(jid, 0.3, "Resolviendo el enlace…",
                          key="job.resolving")
        # direct link to a file → normal url session (direct streaming)
        if stream.is_direct(url):
            dur = media.duration(url)
            if dur <= 0:
                raise jobs.JobError(
                    "err.bad_direct_link",
                    "no se pudo leer ese enlace directo de video")
            title = url.split("?")[0].rstrip("/").rsplit("/", 1)[-1] or url
            sid = db.create_session(
                CON, language=languages.active_code(),
                title=title, source_type="url", media_path=url,
                srt_source="none", model_size="-", duration_secs=dur,
                transcript_json="[]")
            return {"session_id": sid}
        # supported site (YouTube, 3cat…) → resolve a progressive stream
        r = stream.resolve(url)
        if r.get("blocked"):
            raise jobs.JobError("err.geo_blocked", ytdlp.BLOCKED_MSG)
        if r.get("offline"):
            raise jobs.JobError("err.link_offline", "No se pudo abrir el enlace. "
                                "Comprueba tu conexión.")
        if r.get("needs_download"):
            raise jobs.JobError(
                "err.no_direct_format",
                "Ese vídeo no tiene un formato reproducible directo. "
                "Descárgalo con «Importar»: además te traerá sus subtítulos.")
        if not r:
            raise jobs.JobError(
                "err.no_video_in_page",
                "No pude extraer un vídeo de esa página. yt-dlp no soporta ese "
                "sitio (o el vídeo está protegido). Prueba con YouTube/3cat, o "
                "pega el enlace directo al archivo (.mp4) o al manifiesto (.m3u8).")
        jobs.set_progress(jid, 0.7, "Cargando subtítulos…", key="job.subs")
        transcript, srt_source = _stream_subs_transcript(r)
        sid = db.create_session(
            CON, language=languages.active_code(), title=r["title"], source_type="stream",
            media_path=r["best_url"], srt_source=srt_source, model_size="-",
            duration_secs=r["duration"], transcript_json=transcript,
            page_url=url, stream_height=r["best_height"],
            tok_version=nlp.TOK_VERSION)
        return {"session_id": sid}

    return {"job_id": jobs.start(work, label="stream")}


@app.get("/api/sessions/{sid}/stream-url")
def session_stream_url(sid: str, height: int = 0):
    """Fresh stream URL (yt-dlp ones expire) + available heights."""
    s = db.get_session(CON, sid)
    if not s or s["source_type"] != "stream":
        return _err("err.not_stream", "no es una sesión de streaming")
    h = height or s["stream_height"]
    url, heights, is_hls = stream.stream_url(s["page_url"], h)
    if not url:
        return _err("err.link_gone",
                    "el enlace ya no está disponible o cambió", 502)
    if stream.resolve(s["page_url"]).get("proxy"):
        url = f"/api/sessions/{sid}/media?height={h}"   # see session_media
    if height and height != s["stream_height"]:
        db.set_stream_height(CON, sid, height)
    return {"url": url, "height": h, "heights": heights, "is_hls": is_hls}


# From the source file only the headers that describe the file are passed on:
# no cookies and no security headers from another site.
_MEDIA_HEADERS = ("Content-Type", "Content-Length", "Content-Range",
                  "Accept-Ranges", "Last-Modified", "ETag")


_HTTP = None


def _http():
    """A single HTTP session for requesting those files: it reuses connections.
    ok.ru is far away and the player asks for the video in dozens of chunks;
    with a new connection per chunk, each took ~1.7 s to start (with the same
    one, ~0.4 s) and the video, 16 s to start playing."""
    global _HTTP
    if _HTTP is None:
        import requests
        _HTTP = requests.Session()
    return _HTTP


@app.get("/api/sessions/{sid}/media")
def session_media(sid: str, request: Request, height: int = 0):
    """The file of a stream served by the app, for sites that only give it to the
    browser it was extracted with (see stream._agent_bound). Forwards the
    player's Range so it can seek through the video."""
    import requests
    s = db.get_session(CON, sid)
    if not s or s["source_type"] != "stream" or not s.get("page_url"):
        return _err("err.not_stream", "no es una sesión de streaming", 404)
    h = height or s["stream_height"] or 0
    extra = {"Accept-Encoding": "identity"}
    if request.headers.get("range"):
        extra["Range"] = request.headers["range"]
    up = None
    for fresh in (False, True):            # the saved URL may have expired
        url, headers = stream.upstream(s["page_url"], h, fresh=fresh)
        if not url:
            break
        try:
            up = _http().get(url, headers={**headers, **extra},
                             stream=True, timeout=(8, 30))
        except requests.RequestException:
            up = None
            continue
        if up.status_code < 400 or up.status_code == 416:
            break
        up.close()
        up = None
    if up is None:
        return _err("err.link_gone",
                    "el enlace ya no está disponible o cambió", 502)

    def body(r=up):
        try:
            yield from r.iter_content(256 * 1024)
        finally:
            r.close()
    return StreamingResponse(
        body(), status_code=up.status_code,
        headers={k: up.headers[k] for k in _MEDIA_HEADERS if k in up.headers})


def _find_sidecar_subs(path: Path) -> Path | None:
    for ext in (".srt", ".vtt", ".ca.srt", ".ca.vtt"):
        p = path.with_suffix(ext)
        if p.exists():
            return p
    return None


class YoutubeReq(BaseModel):
    url: str


@app.post("/api/sessions/youtube")
def youtube_import(req: YoutubeReq):
    from . import youtube

    def work(jid):
        info = youtube.download(jid, req.url)
        playable = media.ensure_browser_playable(
            Path(info["media_path"]), config.DL_DIR)
        sid = db.create_session(
            CON, language=languages.active_code(), title=info["title"], source_type="youtube",
            media_path=str(playable), srt_source="none", model_size="-",
            duration_secs=info["duration"], transcript_json="[]")
        if info["subtitles"]:
            from .transcribe import tokens_for_existing
            segs = subs.parse_subtitles(
                Path(info["subtitles"]).read_text(encoding="utf-8",
                                                  errors="replace"))
            kind = info.get("subs_kind", "youtube_subs")
            if kind == "youtube_auto":
                segs = subs.clean_auto(segs)
            db.update_transcript(CON, sid,
                                 json.dumps(tokens_for_existing(segs)),
                                 "-", kind, nlp.TOK_VERSION)
        return {"session_id": sid}

    return {"job_id": jobs.start(work, label="youtube")}


class TranscribeReq(BaseModel):
    model: str = config.DEFAULT_WHISPER
    use_sidecar: bool = False
    start: float | None = None   # video second to start from (without it, 0)
    kept: bool = False           # what was already transcribed will do, whatever its model
    again: bool = False          # what was already transcribed won't do: from scratch


class FocusReq(BaseModel):
    t: float


# seek notice per session: the second the user has moved the video to; the
# running transcription picks it up before the next window
_TR_FOCUS: dict[str, float] = {}
# where the video is as it plays, for the same: what is coming goes first
_TR_PLAY: dict[str, float] = {}
# sessions whose Whisper job must stop before its next save: the user loaded
# their own subtitles, which win (set under db.LOCK)
_TR_STOP: set[str] = set()


@app.post("/api/sessions/{sid}/transcribe/focus")
def transcribe_focus(sid: str, req: FocusReq):
    running = jobs.running_with_label(f"transcribe:{sid}") is not None
    if running:
        _TR_FOCUS[sid] = _TR_PLAY[sid] = req.t
    return {"running": running}


@app.post("/api/sessions/{sid}/transcribe")
def do_transcribe(sid: str, req: TranscribeReq):
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    if not req.use_sidecar and req.model not in languages.profile()["whisper_models"]:
        return _err("err.model_lang",
                    f"modelo «{req.model}» no disponible para este idioma",
                    args=(req.model,))

    if _streaming_site(s) not in ("", "web"):
        # Netflix, Disney+: their films are protected, and their lines come from the site
        return _err("err.web_protected", "ese vídeo está protegido: LinguaMiner no puede escucharlo", 409)

    # there is already a transcription running for this session: return that one
    # instead of starting another Whisper (two models at once fight over the CPU
    # and everything looks hung; this happened when pressing the button several
    # times). If the user has moved the video, that one carries on from where it
    # is now.
    label = f"transcribe:{sid}"
    running = jobs.running_with_label(label)
    if running and sid in _TR_STOP:
        # it is stopping (the user loaded their subtitles): neither attach to it nor
        # start another on top; let it wait for the window to finish
        return _err("err.transcribe_stopping",
                    "La transcripción anterior se está parando. Prueba en "
                    "un momento.", 409)
    if running:
        if req.start is not None:     # without `start`, don't move it to the beginning
            _TR_FOCUS[sid] = _TR_PLAY[sid] = req.start
        return {"job_id": running, "already_running": True}
    if req.kept and s["srt_source"] != "whisper" and db.whisper_back(CON, sid):
        s = db.get_session(CON, sid)
        if not _unfinished(s):
            return {"job_id": None, "ready": True}
        req.model = s["model_size"]
    _TR_FOCUS.pop(sid, None)          # an old notice is no good for a new job
    _TR_PLAY.pop(sid, None)
    with db.LOCK:
        _TR_STOP.discard(sid)         # same for an old job's stop order

    def work(jid):
        from . import transcribe as T
        try:
            with T.in_use():
                return _transcribe_work(jid, s, req, sid)
        finally:
            with db.LOCK:
                _TR_STOP.discard(sid)

    return {"job_id": jobs.start(work, label=label)}


def _stop_if_replaced(sid: str):
    """Stops the job if the user loaded their own subtitles in the meantime."""
    if sid in _TR_STOP:
        raise jobs.JobError(
            "err.transcribe_replaced",
            "Paré la transcripción: cargaste tus propios subtítulos.")


def _transcribe_work(jid: str, s: dict, req: TranscribeReq, sid: str):
    from . import transcribe as T
    sidecar = _find_sidecar_subs(Path(s["media_path"]))
    if req.use_sidecar and sidecar:
        segs = T.tokens_for_existing(
            subs.parse_subtitles(
                sidecar.read_text(encoding="utf-8", errors="replace")))
        db.update_transcript(CON, sid, json.dumps(segs), "-", "srt",
                             nlp.TOK_VERSION)
        _sync_follows(sid, json.loads(s["transcript_json"] or "[]"), segs)
        return {"segments": len(segs)}
    dur = s["duration_secs"] or 0
    if not dur:
        # without a duration there are no windows to plan: all at once
        src, tmp = _whisper_source(jid, s)
        try:
            segs = T.transcribe(jid, src, req.model, 0)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)
        with db.LOCK:
            _stop_if_replaced(sid)
            db.save_whisper(CON, sid, json.dumps(segs), req.model, "[]",
                            nlp.TOK_VERSION)
            db.set_sync(CON, sid, 0.0, 1.0)
        return {"segments": len(segs)}
    return _transcribe_windows(jid, s, req, dur)


_TR_SAYS = {
    "job.asking": "Pidiendo el sonido a {0}…",
    "job.asking_slow": "{0} tarda en dar el sonido. Puedes pausar el vídeo mientras.",
    "job.first_sound": "Primeras líneas: bajando el sonido, {0} %",
    "job.first_listen": "Primeras líneas: pasándolo a texto, {0} %",
    "job.live": "Transcrito el {0} % del vídeo. Puedes ir mirando.",
    "job.live_end": "Transcrito el {0} % de lo que te queda. Puedes ir mirando.",
    "job.live_before": "Lo que te queda ya está. Ahora va lo de antes: {0} % del vídeo.",
}


def _transcribe_windows(jid: str, s: dict, req: TranscribeReq, dur: float) -> dict:
    """Whisper in windows from where the video is, saving each one."""
    from . import transcribe as T
    sid = s["id"]
    cov = [list(c) for c in json.loads(s.get("whisper_done") or "[]")]
    # carries on if it's the same model and there is work left; if not, it starts
    # from scratch and the first save replaces the transcript instead of mixing
    # with it
    follows = (not req.again and s["srt_source"] == "whisper" and s["model_size"] == req.model
               and bool(cov) and progressive.gap_at(cov, 0.0, dur) is not None)
    if not follows:
        cov = []
    fresh = [not follows]
    ears = _Ears(s)
    remote = _heard_remotely(s)
    lang = s.get("language") or None     # the session's, not the active one
    # the first time the model gets downloaded: let the message say so
    # on resuming, the bar starts where it left off
    had = progressive.done(cov, dur) if cov else 0.0
    jobs.set_progress(jid, min(1.0, had / dur) if had else -1, "Cargando modelo… (la primera vez se descarga)",
                      key="job.model")
    T._model(req.model, lang)

    def tell(key: str, p: float, args: list):
        jobs.set_progress(jid, p, _TR_SAYS[key].format(*args), key=key, args=args)
    start = max(0.0, min(req.start or 0.0, dur))
    bar = progressive.Bar(tell, dur, cov, stream.web_host(s["page_url"]).removeprefix("www.") if remote else "", start)

    def cut(src, a: float, w: float, out: Path, told, stop):
        for again in (True, False):
            try:
                # short timeout: a hung window doesn't freeze the job
                return media.extract_audio(src, str(out), w - a, told, timeout=1200 if sound.slow else 600,
                                           start=a, length=w - a, stop=stop)
            except media.Gap:
                # a piece didn't come: once more, and if it doesn't come either, without
                # it. The rest of the film is worth more than a few seconds. Nor again if it
                # comes slowly: it has been listened to already.
                if not again or sound.slow:
                    _log.info("%s: something is missing in the sound between %d and %d s", stream.web_host(s["page_url"]), a, w)
                    return None

    def fetch(a: float, w: float, out: Path, told, stop):
        """Downloads [a, w] to the wav `out` from the first source that responds."""
        ears.hear(lambda src: cut(src, a, w, out, told, stop), out, stop)

    sound = feed.Feed(fetch, config.DL_DIR / f"whisper-{sid}")

    def reach(a: float, w: float) -> float:
        def waiting(have, waited):
            _stop_if_replaced(sid)
            if sid in _TR_FOCUS and not sound.near(_TR_FOCUS[sid]):
                raise progressive.Moved
            bar.sound(a, w, have, waited)
        _stop_if_replaced(sid)
        return sound.reach(a, w, min(dur, a + progressive.CHUNK + progressive.PAD), waiting)

    def listen(a: float, w: float):
        with bar.listening(a, w) as heard:
            return T.transcribe_window(req.model, str(sound.file), a, language=lang, on_seg=heard)

    def focus() -> float | None:
        t = _TR_FOCUS.pop(sid, None)
        return None if t is None or sound.near(t) else t

    def save(kept, cov_now):
        with db.LOCK:                       # re-read: a translation may have slipped in
            _stop_if_replaced(sid)          # and an uploaded .srt beats Whisper
            cur = db.get_session(CON, sid)
            if not cur:               # deleted while being transcribed: stop
                raise jobs.JobError(
                    "err.session_gone",
                    "La sesión se borró mientras se transcribía.")
            base = [] if fresh[0] else json.loads(cur["transcript_json"] or "[]")
            if fresh[0]:          # what they were moved by was for the lines of before
                db.set_sync(CON, sid, 0.0, 1.0)
            fresh[0] = False
            segs = sorted(base + kept, key=lambda g: g["start"])
            db.save_whisper(CON, sid, json.dumps(segs), req.model,
                            json.dumps(cov_now), nlp.TOK_VERSION)
        jobs.bump(jid)

    try:
        final = progressive.run(
            dur=dur, start=start, cov=cov, listen=listen,
            save=save, focus=focus, where=lambda: _TR_PLAY.get(sid), progress=bar.saved, reach=reach,
            # over a web page they are watching it already: the first lines, as soon as possible
            first=30.0 if _streaming_site(s) == "web" else progressive.CHUNK)
    finally:
        sound.close()
    _TR_FOCUS.pop(sid, None)
    _TR_PLAY.pop(sid, None)
    last = db.get_session(CON, sid)
    return {"segments": len(json.loads(last["transcript_json"])) if last else 0,
            "done": final}


class _Ears:
    """Where a session's film is heard from, for one job."""

    def __init__(self, s: dict):
        self.s, self.sources, self.good, self.refetched = s, None, 0, False

    def hear(self, cut, out: Path, stop=None):
        """cut(source) writes a stretch of it to `out`: from the first source that
        responds, beginning with the last one that did."""
        s, failure = self.s, None
        while True:
            if self.sources is None:
                own = [] if self.refetched else _page_sources(s)
                self.sources = own or _whisper_sources(s)
                if not own and _streaming_site(s) == "web":
                    self.refetched = True            # a page is extracted a single time
            for i in [*range(self.good, len(self.sources)), *range(self.good)]:
                try:
                    cut(self.sources[i])
                    self.good = i
                    return
                except (subprocess.CalledProcessError, OSError) as e:
                    out.unlink(missing_ok=True)
                    if stop and stop.is_set():
                        return
                    failure = e
                    _log_unheard(s, self.sources[i], e)
            # ok.ru stops answering if extracted often: once more per job, for
            # expired URLs, and no further attempts
            if not _heard_remotely(s) or self.refetched:
                raise _unheard(s) from failure
            self.refetched = True
            stream.forget(s["page_url"])
            self.sources, self.good = None, 0


_CLIP_MAX = 60.0                    # seconds: the extension cuts itself off before


class AutosyncReq(BaseModel):
    t: float = Field(0.0, ge=0, le=1_000_000)      # where the film is: that part has to be right
    frames: float | None = Field(None, ge=.9, le=1.1)      # the speed the frames say (static/sync.js)


def _to_sync(sid: str, tab: bool = False):
    """(session, lines) of the one whose subtitles are going to be put on time, or the
    answer that says why not. tab: it is what the tab plays that is going to be heard."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    segs = json.loads(s["transcript_json"] or "[]")
    if s["source_type"] == "text" or not segs:
        return _err("err.no_subs", "esta sesión no tiene subtítulos", 409)
    if s["source_type"] == "asbplayer" and _streaming_site(s) != "web":
        return _err("err.web_protected", "ese vídeo está protegido: LinguaMiner no puede escucharlo", 409)
    # they came from the sound the site gives: hearing it again would say that all is well.
    # What the tab plays is another matter, and it is what the person is watching
    if s["srt_source"] == "whisper" and not (tab and _streaming_site(s) == "web"):
        return _err("err.sync_heard", "Estas líneas ya salieron de escuchar el vídeo", 409)
    return s, segs


@app.post("/api/sessions/{sid}/autosync")
def autosync_session(sid: str, req: AutosyncReq):
    """Whisper hears two stretches of the film and says how far its subtitles are
    (app/autosync.py). It changes nothing: the browser, with the answer, does."""
    found = _to_sync(sid)
    if not isinstance(found, tuple):
        return found
    label = f"autosync:{sid}"
    running = jobs.running_with_label(label)
    return {"job_id": running or jobs.start(_autosync_work, *found, req.t, req.frames, label=label)}


@app.post("/api/sessions/{sid}/autosync/heard")
def autosync_heard(sid: str, at: float = Form(ge=0, le=1_000_000), start: float = Form(0.0, ge=0),
                   end: float = Form(le=_CLIP_MAX), frames: float | None = Form(None, ge=.9, le=1.1),
                   audio: UploadFile = File()):
    """The same, with what the extension heard in the tab: on a page that doesn't say
    where its sound is, that is all there is. The good part of `audio` goes from `start`
    to `end`, and begins at the second `at` of the film."""
    found = _to_sync(sid, tab=True)
    if not isinstance(found, tuple):
        return found
    if end <= start:
        return _err("err.hear_failed", "No se pudo escuchar lo que suena en la pestaña.", 400)
    label = f"autosync:{sid}"
    if running := jobs.running_with_label(label):
        return {"job_id": running}
    raw = config.DL_DIR / f"sync-{sid}-{uuid.uuid4().hex[:8]}.webm"
    with raw.open("wb") as f:
        shutil.copyfileobj(audio.file, f)
    return {"job_id": jobs.start(_autosync_heard, *found, raw, at, start, end, frames, label=label)}


# What was found in each bit heard: (which lines, [(second of the lines, how late)]). Two
# of them say whether the subtitles drift.
_SYNC_HEARD: dict[str, tuple[tuple, list]] = {}


def _sync_says(s: dict, segs: list, found: list, pace: float | None, frames: float | None) -> dict:
    """The answer, with what was found now in one bit or two (the last one is where the film
    is) and in the ones of before."""
    from . import autosync
    which = (len(segs), segs[0]["start"], segs[-1]["end"])
    known, before = _SYNC_HEARD.pop(s["id"], (which, []))
    before = before if known == which else []
    both = autosync.fit(*found) if len(found) > 1 else None
    offset, rate, whole = (*both, True) if both else autosync.again(
        found[-1], before, segs[-1]["end"] - segs[0]["start"], s["sub_rate"] or 1.0, pace, frames)
    while len(_SYNC_HEARD) >= 20:
        del _SYNC_HEARD[next(iter(_SYNC_HEARD))]
    _SYNC_HEARD[s["id"]] = (which, [*before, *found][-10:])
    return {"offset": round(offset, 2), "rate": rate, "whole": whole}


def _autosync_heard(jid: str, s: dict, segs: list, raw: Path, at: float, start: float, end: float,
                    frames: float | None = None) -> dict:
    from . import autosync
    from . import transcribe as T
    lang, wav = s.get("language") or None, raw.with_suffix(".wav")
    try:
        with T.in_use():
            jobs.set_progress(jid, -1, "Cargando modelo… (la primera vez se descarga)", key="job.model")
            T._model(config.DEFAULT_WHISPER, lang)
            jobs.set_progress(jid, .5, "Comparando lo que se ha oído con los subtítulos…", key="job.sync_compare")
            # from the start: it has no index, and it can't be jumped into
            media.extract_audio(str(raw), str(wav), timeout=60, length=end)
            if media.silent(str(wav)):         # Chrome can silence a tab, and its player doesn't know
                raise jobs.JobError("err.hear_muted", "No llega ningún sonido.")
            heard = T.transcribe_window(config.DEFAULT_WHISPER, str(wav), at - start, language=lang)
    except (subprocess.CalledProcessError, OSError) as e:
        _log.warning("lo que sonaba en la pestaña no se pudo leer: %s", str(getattr(e, "stderr", "") or e)[-400:])
        raise jobs.JobError("err.hear_failed", "No se pudo escuchar lo que suena en la pestaña.") from e
    finally:
        raw.unlink(missing_ok=True)
        wav.unlink(missing_ok=True)
    words = [(x, w["start"]) for g in heard for w in g["words"] if w["start"] >= at for x in autosync.words(w["w"])]
    here = autosync.find(words, segs)
    if not here:
        raise jobs.JobError("err.sync_lost", "Lo que se oye no coincide con estos subtítulos.")
    if s["srt_source"] == "whisper":
        # it goes at the film's own speed; and if a part was out of place, the others needn't be
        _log.info("lines transcribed from %s: at second %d, the tab says them %+.1f s from where they are",
                  stream.web_host(s["page_url"]), at, here[1])
        return {"offset": round(here[1], 2), "rate": 1.0, "whole": False}
    return _sync_says(s, segs, [here], autosync.pace(words, segs, here), frames)


def _autosync_work(jid: str, s: dict, segs: list, t: float, frames: float | None = None) -> dict:
    from . import autosync
    from . import transcribe as T
    lang = s.get("language") or None          # the session's, not the active one
    length = s["duration_secs"] or segs[-1]["end"]
    wav, ears, tried = config.DL_DIR / f"sync-{s['id']}-{jid}.wav", _Ears(s), 0

    def found(places: list[float], until: int):
        """The first of these stretches where what is heard is in the subtitles."""
        nonlocal tried
        for a in places:
            if tried >= until:
                return None
            tried += 1
            jobs.set_progress(jid, tried / (until + 2), "Escuchando un trozo del vídeo…", key="job.sync")
            try:
                ears.hear(lambda src, a=a: media.extract_audio(
                    src, str(wav), timeout=240, start=a, length=autosync.LISTEN), wav)
                heard = T.transcribe_window(config.DEFAULT_WHISPER, str(wav), a, language=lang)
            finally:
                wav.unlink(missing_ok=True)
            words = [(x, w["start"]) for g in heard for w in g["words"] for x in autosync.words(w["w"])]
            if got := autosync.find(words, segs):
                return a, got, autosync.pace(words, segs, got)
        return None

    with T.in_use():
        jobs.set_progress(jid, -1, "Cargando modelo… (la primera vez se descarga)", key="job.model")
        T._model(config.DEFAULT_WHISPER, lang)
        here = found(autosync.places(segs, t, length), autosync.TRIES - 2)
        if not here:
            raise jobs.JobError("err.sync_lost", "Lo que se oye no coincide con estos subtítulos.")
        try:
            there = found(autosync.far(segs, here[0], length), tried + 2)
        except jobs.JobError:                # the site stopped answering: what was heard counts
            there = None
    return _sync_says(s, segs, [there[1], here[1]] if there else [here[1]], here[2], frames)


def _heard_remotely(s: dict) -> bool:
    """Whether its sound has to be asked for on the internet: a stream, or the film of
    a web page the extension is on."""
    return bool(s.get("page_url")) and (s.get("source_type") == "stream" or _streaming_site(s) == "web")


def _unheard(s: dict) -> jobs.JobError:
    if _streaming_site(s) == "web":
        site = stream.web_host(s["page_url"]).removeprefix("www.")
        return jobs.JobError("err.web_audio", f"{site} no entrega a LinguaMiner el sonido de este vídeo.", (site,))
    return jobs.JobError(
        "err.audio_fetch",
        "No pude bajar el audio de este vídeo. Ábrelo otra vez y vuelve a probar.")


def _log_unheard(s: dict, src, e: Exception):
    said = str(getattr(e, "stderr", "") or e)
    if _streaming_site(s) == "web":       # its address can carry the person's session there
        said = re.sub(r"https?://\S+", lambda m: stream.web_host(m[0]), said)
        said = re.sub(r"(?<=with url: )\S+", "…", said)
    _log.warning("no se pudo bajar el audio para Whisper (%s): %s", s.get("page_url") or s["media_path"], said)


def _page_sources(s: dict) -> list:
    """For the film of a web page, what its own player had asked for; it goes before
    asking the site again with yt-dlp (_whisper_sources). Nothing for the others."""
    if _streaming_site(s) != "web":
        return []
    from . import webaudio
    try:
        return webaudio.sources(web_media(s["id"]), s["page_url"], _web_agent(s["id"]),
                                s.get("language") or "", public=stream.is_public,
                                duration=s.get("duration_secs") or 0, via=door.url())
    except webaudio.Protected:
        raise jobs.JobError(
            "err.web_protected", "ese vídeo está protegido: LinguaMiner no puede escucharlo") from None


def _whisper_sources(s: dict) -> list:
    """Where Whisper can hear the audio from, in order of preference: for a
    stream, the HLS if the site offers it and then the lightest file that
    sounds good (stream.pick_listen_height); for a local file, the file itself.

    A single extraction (`resolve`) per call: ok.ru stops answering if asked
    in bursts, and a failure isn't cached. No formats, immediate error."""
    if not _heard_remotely(s):
        return [s["media_path"]]
    if _streaming_site(s) == "web":       # a page nobody chose to open in the app
        via = door.url()
        found = stream.heard(s["page_url"], s.get("language") or "", via) if stream.is_public(s["page_url"]) else []
        found = [media.Remote(u, headers, via) for u, headers in found if stream.is_public(u)]
        if not found:
            raise _unheard(s)
        return found
    r = stream.resolve(s["page_url"])
    fmts = (r or {}).get("formats") or []
    if not fmts:
        raise _unheard(s)
    listen = r.get("listen")
    sources = [media.Remote(listen["url"], listen["headers"])] if listen else []
    h = stream.pick_listen_height(fmts)
    exact = [f for f in fmts if f["height"] == h] if h else []
    url = exact[0]["url"] if exact else r["best_url"]
    sources.append(media.Remote(url, r.get("headers") or {}) if r.get("proxy") else url)
    return sources


def _whisper_source(jid: str, s: dict) -> tuple[str, Path | None]:
    """What Whisper hears when there is no duration to plan, and the temporary
    file to delete afterwards: a local file, as is; for a stream, its whole
    audio downloaded to a wav first (Whisper opened the saved URL, which
    expires and doesn't carry the headers ok.ru asks for)."""
    if not _heard_remotely(s):
        return s["media_path"], None
    sources = _page_sources(s) or _whisper_sources(s)
    tmp = config.DL_DIR / f"whisper-{s['id']}.wav"

    def report(p: float):
        pct = round(p * 100)
        jobs.set_progress(jid, 0.0, f"Bajando el audio… {pct} %",
                          key="job.fetch_audio", args=(pct,))
    failure = None
    for src in sources:
        report(0.0)
        try:
            media.extract_audio(src, str(tmp), s.get("duration_secs") or 0,
                                progress=report)
            return str(tmp), tmp
        except (subprocess.CalledProcessError, OSError) as e:
            tmp.unlink(missing_ok=True)
            failure = e
            _log_unheard(s, src, e)
    raise _unheard(s) from failure


def _stream_src(s: dict, height: int | None = None) -> str:
    """Where ffmpeg reads a session's video from. Streams have an expiring URL: a
    fresh one is re-resolved (of the session's height, or the requested one).
    If the site only serves it to the browser it was extracted with (ok.ru), it
    goes with its headers."""
    src = s["media_path"]
    if s.get("source_type") == "stream" and s.get("page_url"):
        h = (s.get("stream_height") or 0) if height is None else height
        fresh, _, _ = stream.stream_url(s["page_url"], h)
        if fresh:
            r = stream.resolve(s["page_url"])
            src = media.Remote(fresh, r["headers"]) if r.get("proxy") else fresh
    return src


@app.post("/api/sessions/{sid}/condensed")
def do_condensed(sid: str):
    """Condensed audio (dialogue only) for passive listening — the mp3 stays in
    the media library and is downloaded from the browser."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    segs = json.loads(s["transcript_json"] or "[]")
    if not segs:
        return _err("err.transcribe_first", "transcribe primero esta sesión")

    def work(jid):
        jobs.set_progress(jid, 0.05, "Preparando audio condensado…",
                          key="job.condensing")
        src = _stream_src(s)
        ranges = [tuple(_on_film(g[k], s["sub_offset"], s["sub_rate"]) for k in ("start", "end"))
                  for g in segs if g.get("end", 0) > g.get("start", 0)]
        name = f"condensed-{sid}.mp3"
        jobs.set_progress(jid, 0.15, "Extrayendo el diálogo (puede tardar)…",
                          key="job.extracting")
        dur = media.condensed_audio(src, ranges,
                                    str(config.MEDIA_DIR / name))
        jobs.set_progress(jid, 1.0, "Listo", key="job.done")
        return {"file": f"/media/{name}", "name": name,
                "seconds": round(dur), "total": round(s["duration_secs"] or 0)}

    return {"job_id": jobs.start(work, label="condensed")}


@app.get("/api/jobs/{jid}")
def job_status(jid: str):
    j = jobs.get(jid)
    if j is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    return j


@app.post("/api/sessions/{sid}/subtitles")
def attach_subtitles(sid: str, file: UploadFile = File(...)):
    """User-provided file (subs.FILES) — replaces the transcript, no Whisper needed.

    Not `async`: analysing the text takes seconds, and in the server's loop
    nothing else answered meanwhile, not even the video."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    from .transcribe import tokens_for_existing
    segs = tokens_for_existing(subs.read_file(file.file.read(), file.filename or "", s["language"]))
    if not segs:
        return _err("err.no_subs", "no se han encontrado subtítulos en el archivo")
    _replace_lines(sid, segs, "srt")
    return {"segments": len(segs)}


class OsSearchReq(BaseModel):
    query: str = Field(min_length=1, max_length=300, pattern=r"\S")
    season: int | None = Field(None, ge=0, le=999)
    episode: int | None = Field(None, ge=0, le=9999)
    imdb: str = Field("", max_length=20)
    session: str = ""                            # the video open in the app's own window


@app.post("/api/opensubtitles/search")
def opensubs_search(req: OsSearchReq):
    """Subtitles other people uploaded (opensubs.py). Only when the person asks for them."""
    s = db.get_session(CON, req.session) if req.session else None
    src = _original(s) if s else None
    try:
        return {"results": opensubs.search(
            req.query, s["language"] if s else _lang(), req.season, req.episode, req.imdb,
            opensubs.fingerprint(src) if src else "")}
    except opensubs.Trouble as e:
        return _opensubs_err(e)


class OsGetReq(BaseModel):
    file_id: int


@app.post("/api/opensubtitles/get")
def opensubs_get(req: OsGetReq):
    """One of them, as a file: the page puts it on like any other of the person's."""
    import base64
    try:
        raw, left = opensubs.fetch(req.file_id)
    except opensubs.Trouble as e:
        return _opensubs_err(e)
    return {"file": base64.b64encode(raw).decode(), "left": left}


def _opensubs_err(e: opensubs.Trouble):
    _log.warning("OpenSubtitles: %s", e.key)     # not what was being looked for
    return _err(e.key, "OpenSubtitles no ha podido", e.code, e.args_)


def _replace_lines(sid: str, segs: list, source: str, which: str = "-"):
    """Other subtitles instead of the ones there. What was transcribed is kept."""
    with db.LOCK:                 # the Whisper job sees it before saving
        s = db.get_session(CON, sid)
        if not s:                 # deleted while they were being read
            return
        if jobs.running_with_label(f"transcribe:{sid}"):
            _TR_STOP.add(sid)
        db.keep_whisper(CON, sid)
        db.update_transcript(CON, sid, json.dumps(segs), which, source,
                             nlp.TOK_VERSION)
        _sync_follows(sid, json.loads(s["transcript_json"] or "[]"), segs)


# ---------- word statuses (Migaku-style) ----------

class WordStatusReq(BaseModel):
    lemma: str
    status: str


@app.post("/api/words/status")
def set_word_status(req: WordStatusReq):
    if req.status not in db.WORD_STATUSES:
        return JSONResponse({"error": "bad status"}, status_code=400)
    db.set_word_status(CON, req.lemma, req.status, _lang(), by_hand=True)
    return {"ok": True, "lemma": req.lemma.strip().lower(),
            "status": req.status}


@app.post("/api/anki/sync-statuses")
def sync_statuses():
    """Migaku-style: Anki interval >= 21 days -> known, else learning.

    What you mark by hand stays as you left it. It follows Anki again if you
    make another card, or if you marked "learning" and Anki says the same.
    """
    if not anki.is_up(_settings().get("anki_port")):
        return {"synced": 0}
    try:
        anki.sync_note_types(_settings()["card_layout"], _settings()["note_types"])  # keeps card template in sync
    except Exception:
        pass
    pairs = db.cards_with_notes(CON, _lang())
    try:
        intervals = anki.note_intervals([p["anki_note_id"] for p in pairs])
    except Exception:
        return {"synced": 0}             # closed meanwhile, or busy: next time
    statuses = db.word_statuses(CON, _lang())
    # a word with several cards counts by the one you know best: looking at them
    # one by one flipped its status back and forth on every sync
    best: dict[str, int] = {}
    for p in pairs:
        iv = intervals.get(p["anki_note_id"])
        lema = (p["lema"] or "").strip().lower()      # the way set_word_status stores it
        if iv is not None and lema:
            best[lema] = max(iv, best.get(lema, 0))
    by_hand = db.words_by_hand(CON, _lang())
    n = 0
    for lema, iv in best.items():
        target = "known" if iv >= 21 else "learning"
        current = statuses.get(lema)
        if current in ("ignored",):
            continue
        if lema in by_hand:
            if current == target == "learning":
                db.follow_anki(CON, lema, _lang())
            continue
        if current != target:
            db.set_word_status(CON, lema, target, _lang())
            n += 1
    return {"synced": n}


# ---------- dictionary popup ----------

class LookupReq(BaseModel):
    selection: str
    sentence: str = ""
    session_id: str = ""
    segment_index: int = -1
    seg_start: float | None = None    # start of that line: see _seg_index


# spaCy (UD) category → the gloss ones (kaikki and WikDict use the same ones)
_GLOSS_POS = {
    "NOUN": {"noun"}, "PROPN": {"name", "noun"}, "VERB": {"verb"},
    "AUX": {"verb"}, "ADJ": {"adj", "participle"}, "ADV": {"adv"},
    "ADP": {"prep", "postp", "contraction"}, "CCONJ": {"conj"},
    "SCONJ": {"conj"}, "PRON": {"pron"}, "DET": {"det", "article"},
    "NUM": {"num"}, "INTJ": {"intj"}, "PART": {"particle"},
}
# Grammatical words: a gloss of another category belongs to a homograph
# («pero» the conjunction vs «pero», a kind of apple).
_CLOSED_POS = {"ADP", "CCONJ", "SCONJ", "PRON", "DET", "AUX", "PART"}


def _rank_glosses(glosses: list[tuple[str, str]], pos: str,
                  words: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """Sorts the glosses by the category spaCy gives the word.

    Wiktionary mixes homographs and the order doesn't tell them apart: «pero»
    came out as «apple» before anything else, and «como» as «Como» (the city).
    Those of the same category go first; for grammatical words, those of
    another known category are removed (the word's translation is already on
    top), and a capitalised gloss equal to the lowercase word is a proper
    noun."""
    low = {w.strip().lower() for w in words
           if w and w.strip() and w.strip() == w.strip().lower()}
    glosses = [(g, p) for g, p in glosses
               if not (g[:1].isupper() and g.strip().lower() in low)]
    want = _GLOSS_POS.get(pos or "")
    # the verb «été» only has «Participio pasado de être»: «Verano» doesn't replace it
    real = wikdict.meanings(glosses) or glosses
    if not want or any(p in want for _, p in real):
        glosses = real
    if not want:
        return glosses
    match = [x for x in glosses if x[1] in want]
    if pos in _CLOSED_POS:
        rest = [x for x in glosses if not x[1]]          # no category: may be valid
    else:
        rest = [x for x in glosses if x[1] not in want]
    return match + rest


def _definition(selection: str, lemma: str, pos: str) -> str:
    """All the Wiktionary glosses, for the back of the card.

    The popup showed them («clipping of Trabant (East German make of car)»)
    but they didn't reach Anki, and the translator doesn't know words like
    that: «Trabi» came out as «Trabi»."""
    return _html_lines(_definition_text(selection, lemma, pos))


def _definition_text(selection: str, lemma: str, pos: str) -> str:
    """The glosses, one per line: what is seen (and can be edited) in the editor."""
    try:
        # In German spaCy's lemma fails with plurals («handschuhe»);
        # the noun table gives the dictionary entry («Handschuh»).
        hit = nouns.lookup(selection) or nouns.lookup(lemma)
        glosses = ((wikdict.lookup(hit[0], limit=12) if hit else [])
                   or wikdict.lookup(lemma, limit=12)
                   or wikdict.lookup(selection, limit=12))
        if not glosses:                                # «Adeu» → those of «adéu»
            entry = _respelled(pos, hit[0] if hit else "", lemma, selection)
            glosses = wikdict.lookup(entry, limit=12) if entry else []
    except Exception:                                  # noqa: BLE001
        return ""
    lines, said = [], set()
    for g, _ in _rank_glosses(glosses, pos, (lemma, selection)):
        items = {x.strip(" .\n").lower() for x in re.split("[,;]", g)}
        if not items <= said:                          # «Corona.» and, below, «corona»
            lines.append(g.replace("\n", " "))
        said |= items
    return "\n".join(lines)


_MOST_DEFINITIONS = 3
_LONGEST_DEFINITION = 500      # some dictionaries have a whole page of each word


# «I'm gonna leave», «I used to smoke»: grammar, and the dictionary has the other ones,
# «be present at» and «in the habit of»
_NOT_THE_EXPRESSION = {"go to", "used to"}


def _in_english(selection: str, info: dict, terms: list[str]) -> list[str]:
    """What English says of its own word, in Open English WordNet. [] if it doesn't have it."""
    word, lemma, pos = selection.strip(), info["lemma"], info["pos"]
    # Of its small words it only knows the homographs: «at» is the astatine, and «in» the
    # inch. «Gotta» is not «get to» either.
    if pos in _CLOSED_POS or lemma in _NOT_THE_EXPRESSION or (" " in lemma and " " not in word):
        return []
    # a name is only what is written with a capital: «China» isn't the porcelain
    name = pos == "PROPN" and word[:1].isupper()
    want = {"name"} if name else {"verb"} if pos == "EXPR" else _GLOSS_POS.get(pos, ())
    if pos in ("ADJ", "ADV"):
        terms = [word, *terms]            # spaCy takes «better» to «well», and it has its own
    found = [wikdict.definitions(t) for t in terms]
    right = [said for rows in found if (said := [g for g, p in rows if p in want])]
    if pos == "NOUN" and len(right) > 1:
        # «glasses» are more than several of one: theirs goes second, because «eyes» also
        # has its own («opinion or judgment»)
        one, own = right[0], right[-1]
        return list(dict.fromkeys([one[0], own[0], *one[1:]]))
    if right or name:
        return right[0] if right else []
    return next(([g for g, _ in rows] for rows in found if rows), [])


def _only_definition(selection: str, info: dict) -> str:
    """What the word means, for a card without translations: from the person's own
    dictionaries or, if none has it, from the app's. "" if there is no definition."""
    terms = list(dict.fromkeys(t for t in (info["gloss_key"], info["lemma"], selection) if t))
    for term in terms:
        found = userdict.lookup(term)
        if found:
            lines = [d for d, name in found if name == found[0][1]]
            return "\n".join(d if len(d) <= _LONGEST_DEFINITION else d[:_LONGEST_DEFINITION].rstrip() + "…"
                             for d in lines)
    if info["own_form"]:                  # vénérer's one is not «vénère»'s
        return ""
    if not wikdict.has_definitions():
        return _definition_text(selection, info["gloss_key"], info["pos"])
    # what English has in the other dictionary are translations
    return "\n".join(_in_english(selection, info, terms)[:_MOST_DEFINITIONS])


def _get_definitions():
    """The dictionary of those definitions, if they were asked for and it isn't here yet:
    in the background, so that the first card already finds it."""
    if _settings()["card_back"] != "definition":
        wikdict.forget_definitions()
    elif wikdict.has_definitions():
        threading.Thread(target=_guarded, args=(wikdict.definitions, "a"), daemon=True).start()


def _back(selection: str, info: dict, frase_es: str) -> dict:
    """What the back of the card says, by the card_back setting."""
    if _settings()["card_back"] == "definition":
        definition = _guarded(_only_definition, selection, info)
        if definition:
            # the dictionary form («der Handschuh») isn't a translation
            return {"paraula_es": info["headword"], "frase_es": "", "definicio": definition, "translated": False}
    return {"paraula_es": _card_word(info), "frase_es": frase_es, "translated": True,
            # vénérer's one is not «vénère»'s
            "definicio": "" if info["own_form"] else _definition_text(selection, info["gloss_key"], info["pos"])}


def _ipa(selection: str, sentence: str, lemma: str) -> str:
    if not languages.profile().get("readings"):
        return ipa.ipa(selection)
    if readings.ambiguous(lemma):
        return ""
    # espeak reads a kanji as «Chinese letter»: it is given its kana
    return ipa.ipa(_guarded(readings.kana, selection, sentence) or selection)


@app.post("/api/lookup")
def lookup(req: LookupReq, request: Request):
    """Instant word info for the Migaku-style popup (no media generated)."""
    info = _word_info(req.selection, req.sentence)
    lemma, pos = info["lemma"], info["pos"]
    z = nlp.zipf(req.selection)
    sentence_es = by = ""
    if req.session_id and req.segment_index >= 0:
        _, sentence_es, by = _segment_es_at(req.session_id, req.segment_index,
                                            req.seg_start, best=True)
    if not sentence_es and req.sentence:
        sentence_es = _sentence_es(req.sentence)
    senses, word_es, from_wd = _word_senses(req.selection, info, sentence_es)
    pos = info["pos"]
    # glosses no longer depend on Spanish: wikdict picks the Wiktionary extract
    # that matches the active base (es or en)
    glosses = (wikdict.lookup(info["gloss_key"], limit=12)
               or wikdict.lookup(lemma, limit=12)
               or wikdict.lookup(req.selection, limit=12))
    if from_wd:
        # WikDict's groups are already above, one by one
        have = {es.lower() for es, _ in senses}
        glosses = [(g, p) for g, p in glosses
                   if not {x.strip().lower() for x in g.split(", ")} <= have]
    glosses = [] if info["own_form"] else _rank_glosses(glosses, pos, (lemma, req.selection))
    userdefs = userdict.lookup(lemma) or userdict.lookup(req.selection)
    active = _active(senses, info, sentence_es, word_es)
    return {
        "selection": req.selection,
        "lemma": lemma, "pos": pos, "headword": info["headword"],
        "zipf": z, "freq_rank": nlp.freq_badge(z),
        "grammar": nlp.grammar(req.selection, req.sentence),
        # the verb that has a table to show: «parler», «se lever», or ""
        "verb": _guarded(_verb_with_table, req.selection, req.sentence, info) or "",
        "senses": _sense_rows(senses, info),
        "active": active,
        "expression": _expression(req.selection, req.sentence, senses, sentence_es, info.get("by_line", ""),
                                  shown=senses[active][0] if active >= 0 else ""),
        "glosses": [{"es": g, "pos": p} for g, p in glosses[:4]],
        "userdefs": [{"text": d, "source": s} for d, s in userdefs[:4]],
        "word_es": word_es,
        "sentence_es": sentence_es, "sentence_by": by,
        "ipa": _ipa(req.selection, req.sentence, lemma),
        "tts": piper_tts.available(),
        # verlan spelled like a form of another word
        "own_form": info["own_form"],
        # what's missing may arrive in a minute: the page doesn't take it as final
        "pending": wikdict.pending() or slang.pending(),
        # is there an AI model to ask? Not for guests: the host's key pays
        "explain": _is_local_client(request) and explain.enabled(),
    }


class ExplainReq(BaseModel):
    selection: str
    session_id: str
    segment_index: int
    seg_start: float | None = None    # start of that line: see _seg_index


def _explain_err(e: explain.Trouble):
    return _err(f"err.explain_{e.why}", f"no se pudo explicar: {e.why}",
                502 if e.why in ("credit", "limit", "busy", "net", "off", "slow", "refused") else 400, e.about)


@app.post("/api/explain/word")
def explain_word(req: ExplainReq):
    """What the AI model of the person's own says of a word in its line. Asked once: the
    answer is kept."""
    s, word = db.get_session(CON, req.session_id), req.selection.strip()
    segs = json.loads(s["transcript_json"]) if s else []
    i = _seg_index(segs, req.segment_index, req.seg_start)
    if not word or not 0 <= i < len(segs):
        return _err("err.line_gone", "Esa línea ya no está en la transcripción.", 404)
    before, line, after = (segs[k]["text"] if 0 <= k < len(segs) else "" for k in (i - 1, i, i + 1))
    try:
        key = explain.memo(word, line)
        text = db.explanation(CON, key)
        if not text:
            text = explain.explain(word, line, before, after)
            db.keep_explanation(CON, key, req.session_id, text)
    except explain.Trouble as e:
        return _explain_err(e)
    if _explain_cards(req.session_id, i, word, text):
        return {"text": text}
    return {"text": text, "kept": False}


def _explained(line: str, word: str) -> str:
    """What the AI has already said of that word in that line, or nothing. It never asks."""
    try:
        return db.explanation(CON, explain.memo(word.strip(), line)) or ""
    except explain.Trouble:
        return ""


def _to_explain(request: Request, kind: str, line: str, word: str) -> bool:
    """Whether the page has to ask for the explanation of a card: it is wanted in all of
    them (explain_cards), nothing was said yet of that word, and the card has a place for it."""
    if not _settings()["explain_cards"] or not _is_local_client(request) or not explain.enabled():
        return False
    theirs = _settings()["note_types"]
    model = theirs["use"].get(kind) or ""
    if model and not (anki.places_of(model, theirs, kind) or {}).get("notes"):
        return False
    return not _explained(line, word)


def _explain_cards(sid: str, i: int, word: str, text: str) -> bool:
    """The explanation into the cards of that word already made without notes. Those made
    later take it by themselves (_mine). False if one of them was left without it."""
    kept, notes = True, _html_lines(text)
    if not db.cards_without_notes(CON, sid, i, word):
        return True
    with _FLUSH_LOCK:                 # one on its way to Anki would arrive without it
        for c in db.cards_without_notes(CON, sid, i, word):
            try:
                if c["anki_note_id"] and not anki.add_notes(
                        c["anki_note_id"], notes, _settings()["note_types"], c["kind"]):
                    kept = False
                    continue
            except Exception as e:                      # noqa: BLE001
                _log.warning("explanation for the card already made: %s", e)
                kept = False
                continue
            db.set_card_notes(CON, c["id"], notes)
    return kept


class UserDictReq(BaseModel):
    path: str = ""
    slug: str = ""


@app.get("/api/userdict/list")
def userdict_list():
    return {"dicts": userdict.list_dicts()}


def _as_path(raw: str) -> Path:
    """A path typed by hand, and therefore pasted from anywhere.

    Linux file managers (Nautilus, Zorin's Files) copy `file:///home/…`
    instead of the path; macOS and some terminals copy the path in quotes.
    Both reached Path() as they were and failed with "no encuentro ese
    archivo" with the file right there."""
    t = (raw or "").strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1].strip()                       # quotes from copy-paste
    if t.startswith("file://"):
        t = url_unquote(urlparse(t).path)         # URI → path, and %20 → space
    return Path(t).expanduser()


@app.post("/api/userdict/import")
def userdict_import(req: UserDictReq):
    p = _as_path(req.path)
    if not p.exists():
        return _err("err.no_file", "no encuentro ese archivo")
    try:
        info = userdict.import_file(str(p))
    except Exception as e:
        _log.exception("userdict import failed")
        return _err("err.import_failed", f"no se pudo importar: {e}",
                    args=(str(e),))
    return {"ok": True, **info, "dicts": userdict.list_dicts()}


@app.post("/api/userdict/upload")
async def userdict_upload(files: list[UploadFile] = File(...)):
    """Import without typing paths: the browser sends the file.

    StarDict isn't one file but a set (.ifo + .dict + .idx), so several are
    accepted and saved together in a temporary folder; pyglossary reads the
    .ifo and finds its siblings next to it. Yomitan comes in a .zip and one is
    enough. The temporary folder is always deleted: what remains is the
    already indexed sqlite."""
    tmp = Path(tempfile.mkdtemp(prefix="userdict-"))
    try:
        saved = []
        for f in files:
            dest = tmp / (Path(f.filename or "dic").name or "dic")
            with dest.open("wb") as out:
                shutil.copyfileobj(f.file, out)
            saved.append(dest)
        if not saved:
            return _err("err.no_file", "no llegó ningún archivo")
        main = (next((q for q in saved if q.suffix.lower() == ".ifo"), None)
                or next((q for q in saved if q.suffix.lower() == ".zip"), None)
                or max(saved, key=lambda q: q.stat().st_size))
        try:
            info = userdict.import_file(str(main))
        except Exception as e:
            _log.exception("userdict upload failed")
            return _err("err.import_failed", f"no se pudo importar: {e}",
                        args=(str(e),))
        return {"ok": True, **info, "dicts": userdict.list_dicts()}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@app.post("/api/userdict/remove")
def userdict_remove(req: UserDictReq):
    userdict.remove(req.slug)
    return {"ok": True, "dicts": userdict.list_dicts()}


@app.get("/api/conjugation")
def conjugation_table(lemma: str):
    """Conjugation table of a verb, offline: «parler», «se lever», «levantarse».
    {} if there is none (another language, or a verb that isn't known)."""
    return conjugation.table(lemma)


def _verb_with_table(selection: str, sentence: str, info: dict) -> str:
    """The verb of the word that was clicked, if it has a conjugation table, or ""."""
    headword = info.get("headword") or ""
    lemma = headword if headword.endswith("rse") else info["gloss_key"] if info.get("as_verb") else info["lemma"]
    itself = languages.active_code() == "fr" and info["pos"] == "VERB" and slang.reflexive(selection, sentence)
    return conjugation.verb_of(re.sub(r"\d+$", "", lemma), info["pos"], itself)


@app.post("/api/sessions/{sid}/segments/{idx}/translate")
def translate_segment(sid: str, idx: int, start: float | None = None):
    """Dual-subtitle line (Language Reactor style), cached in the transcript."""
    s = db.get_session(CON, sid)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    segs = json.loads(s["transcript_json"])
    idx = _seg_index(segs, idx, start)
    if not 0 <= idx < len(segs):
        return JSONResponse({"error": "bad index"}, status_code=400)
    idx, es, _ = _segment_es_at(sid, idx, start)
    return {"index": idx, "text_es": es}


# ---------- cards ----------

# End of sentence: the final mark, with quotes or brackets after it if any.
# «...» doesn't count: in subtitles it means the sentence goes on in the next line.
_SENT_END = re.compile(r'[.!?。！？]["»”’)\]]*\s*$')
_MAX_LINES_PER_SENTENCE = 4     # automatic subtitles: no punctuation
_MAX_PAUSE = 2.0                # a pause like that is another sentence, whatever the full stop says
_MAX_CONTEXT_SECS = 30.0


def _ends_sentence(text: str) -> bool:
    t = (text or "").rstrip()
    return bool(_SENT_END.search(t)) and not t.endswith(("...", "…"))


def _sentence_bounds(segs: list, idx: int) -> tuple[int, int]:
    """(first, last) line of the sentence that contains line idx.

    A subtitle line is not a sentence: ZDF splits «Die Imkerei ist eine Kunst,
    die meist von Generation zu» / «Generation weitergegeben wird.», and the
    card was left with half a sentence. If the end doesn't show up within a
    few lines (automatic subtitles, no punctuation), it keeps the line
    alone."""
    def joined(a, b):        # does b follow a without a pause?
        return segs[b]["start"] - segs[a]["end"] <= _MAX_PAUSE
    lo = idx
    while (lo > 0 and idx - lo < _MAX_LINES_PER_SENTENCE - 1 and joined(lo - 1, lo)
           and not _ends_sentence(segs[lo - 1]["text"])):
        lo -= 1
    if lo > 0 and joined(lo - 1, lo) and not _ends_sentence(segs[lo - 1]["text"]):
        lo = idx                                   # the start wasn't found
    hi = idx
    while (hi < len(segs) - 1 and hi - lo < _MAX_LINES_PER_SENTENCE - 1
           and joined(hi, hi + 1) and not _ends_sentence(segs[hi]["text"])):
        hi += 1
    if hi < len(segs) - 1 and joined(hi, hi + 1) and not _ends_sentence(segs[hi]["text"]):
        hi = idx                                   # the end wasn't found
    return lo, hi


def _context_range(segs: list, idx: int, sentences: int = 1,
                   pad_before: int = 0, pad_after: int = 0) -> tuple[int, int]:
    """Lines that go on the card: the word's sentence and, depending on the
    "card_sentences" setting, the previous one (2) and the next one (3). The
    editor's ⏪+ / +⏩ add one more line per press.

    Some people study with two sentences per card to understand the context
    (it was requested on Reddit, that's how they did it in Yomitan)."""
    lo, hi = _sentence_bounds(segs, idx)
    if sentences >= 2 and lo > 0:
        lo = _sentence_bounds(segs, lo - 1)[0]
    if sentences >= 3 and hi < len(segs) - 1:
        hi = _sentence_bounds(segs, hi + 1)[1]
    # so the automatic context doesn't eat half an episode
    while segs[hi]["end"] - segs[lo]["start"] > _MAX_CONTEXT_SECS and (lo < idx or hi > idx):
        if hi > idx and (hi - idx >= idx - lo):
            hi -= 1
        else:
            lo += 1
    return max(0, lo - pad_before), min(len(segs) - 1, hi + pad_after)


def _card_sentences() -> int:
    return int(_settings().get("card_sentences") or 1)


def _html_lines(text: str) -> str:
    """Editor text (one item per line) to HTML for Anki, escaped: what the user
    writes can't break the template."""
    import html
    return "<br>".join(html.escape(x.strip()) for x in (text or "").splitlines()
                       if x.strip())


def _examples_for(lemma: str, session_id: str, frase: str) -> list[str]:
    """Other sentences from your videos and books with the same word
    ("card_examples" at most). Those already on the card don't count."""
    n = _settings().get("card_examples")
    n = 2 if n is None else int(n)
    if n <= 0 or not lemma:
        return []
    try:
        found = examples.find(CON, lemma, limit=n + 4, language=_lang())
    except Exception as e:                              # noqa: BLE001
        _log.warning("ejemplos para la tarjeta: %s", e)
        return []
    return [e["text"] for e in found if e["text"] not in frase][:n]


class PreviewReq(BaseModel):
    session_id: str
    segment_index: int
    selection: str
    pad_before: int = 0   # extra lines before the context (⏪+)
    pad_after: int = 0
    offset: float = 0.0   # subtitle↔media offset in seconds (out-of-sync srt)
    rate: float = Field(1.0, ge=0.5, le=2)      # and how much longer the film lasts
    seg_start: float | None = None


def _picture_width() -> int:
    return media.PICTURES.get(_settings()["card_picture"], media.PICTURES["light"])


def _cut_media(s: dict, segs: list, segment_index: int, desde: int, hasta: int,
               offset: float = 0.0, rate: float = 1.0) -> tuple[str, str, str]:
    """The audio, the screenshot and the clip of a card, cut from the video: the
    name of each file, or "" for whatever didn't come out."""
    seg = segs[segment_index]
    # the audio covers the whole context; the image and the clip, the word's line: if
    # not, with the previous sentence in front the screenshot showed another
    # scene
    start = _on_film(segs[desde]["start"], offset, rate)
    end = _on_film(segs[hasta]["end"], offset, rate)
    vstart = _on_film(seg["start"], offset, rate)
    vend = max(vstart + 0.1, _on_film(seg["end"], offset, rate))
    mid = _on_film((seg["start"] + seg["end"]) / 2, offset, rate)

    src = _stream_src(s)

    base = uuid.uuid4().hex[:10]
    audio_name, image_name = f"cm-{base}.mp3", f"cm-{base}.jpg"
    clip_name = f"cm-{base}.webp"
    width = _picture_width()
    MAX_CLIP = 6.0

    # Streams: download ONE local window and take screenshot + clip from it.
    # Without this the clip decoded several seconds of HD from the stream
    # (minutes) and used up the timeout → the card fell back to image only "at
    # some moments".
    win_path = None
    if s.get("source_type") == "stream":
        win_dur = min(max(0.1, vend - vstart), MAX_CLIP) + 0.5
        wp = config.MEDIA_DIR / f"cm-{base}-win.mp4"
        try:
            media.download_window(src, vstart, win_dur, str(wp))
            win_path = str(wp)
        except Exception as e:
            _log.warning("ventana de stream falló (%s); intento directo", e)

    video_src = win_path or src
    # inside the window times are relative (starts at 0); direct uses the originals
    win_content = min(max(0.1, vend - vstart), MAX_CLIP)
    snap_ts = min(max(0.0, mid - vstart), win_content - 0.1) if win_path else mid
    clip_start, clip_end = (0.0, win_content) if win_path else (vstart, vstart + win_content)

    audio_ok = image_ok = clip_ok = True
    try:
        media.cut_audio(src, start, end,
                        str(config.MEDIA_DIR / audio_name),
                        trim=bool(_settings().get("audio_trim")))
    except Exception as e:
        _log.warning("audio de tarjeta falló: %s", e)
        audio_ok = False
    try:
        media.snapshot(video_src, snap_ts, str(config.MEDIA_DIR / image_name),
                       width=max(width, media.STILL))
    except Exception as e:
        _log.warning("captura de tarjeta falló: %s", e)
        image_ok = False
    try:
        # animated clip only makes sense for video sources
        if image_ok:
            media.animated_clip(video_src, clip_start, clip_end,
                                str(config.MEDIA_DIR / clip_name),
                                timeout=(60 if win_path else 90), width=width)
        else:
            clip_ok = False
    except Exception as e:
        _log.warning("clip de tarjeta falló: %s", e)
        clip_ok = False
    finally:
        if win_path:
            try:
                Path(win_path).unlink(missing_ok=True)
            except OSError:
                pass
    return (audio_name if audio_ok else "", image_name if image_ok else "",
            clip_name if clip_ok else "")


def _build_preview(s: dict, segment_index: int, selection: str,
                   pad_before: int = 0, pad_after: int = 0,
                   offset: float = 0.0, rate: float = 1.0) -> dict:
    segs = json.loads(s["transcript_json"])
    seg = segs[segment_index]

    # A book has nowhere to cut audio from or grab a frame: without this branch
    # three ffmpeg runs were launched against a .txt, all three failed and the
    # card came out mute. Piper, already there for pronunciation, does the voice.
    if s.get("source_type") == "text":
        return _text_preview(s, segs, segment_index, selection, pad_before, pad_after)
    # Netflix: asbplayer supplies the audio and image (on the key, or on sending)
    if s.get("source_type") == "asbplayer":
        return _text_preview(s, segs, segment_index, selection, pad_before, pad_after,
                             netflix=True)

    desde, hasta = _context_range(segs, segment_index, _card_sentences(),
                                  pad_before, pad_after)
    frase = " ".join(x["text"] for x in segs[desde:hasta + 1])
    audio_name, image_name, clip_name = _cut_media(s, segs, segment_index, desde, hasta, offset, rate)

    info = _word_info(selection, seg["text"])
    info["sentence"] = frase             # the one frase_es translates: it can be several lines
    lemma, pos = info["lemma"], info["pos"]
    z = nlp.zipf(selection)
    frase_es = _card_es(frase, _around(segs, desde, hasta))
    senses, info["word_es"], _ = _word_senses(selection, info, frase_es)
    pos = info["pos"]
    word_es = info["word_es"]
    return {
        "paraula": selection,
        "lema": lemma, "pos": pos, "headword": info["headword"],
        "senses": _sense_rows(senses, info),
        "active": _active(senses, info, frase_es, word_es),
        "frase": frase,
        **_back(selection, info, frase_es),
        "exemples": "\n".join(_examples_for(lemma, s["id"], frase)),
        "freq_zipf": z, "freq_rank": nlp.freq_badge(z),
        "audio_file": audio_name,
        "image_file": image_name,
        "clip_file": clip_name,
        "font": f"{s['title']} @ {_fmt_ts(seg['start'])}",
    }


def _text_preview(s: dict, segs: list, idx: int, selection: str,
                  pad_before: int = 0, pad_after: int = 0,
                  netflix: bool = False) -> dict:
    """Card from a book: sentence, translation and neural voice. No image.

    The context sentences ("card_sentences") and the editor's ⏪+ / +⏩ work
    the same as with video.

    netflix: asbplayer session. No synthetic voice: if the line was captured
    with the key it brings its audio and image; if not, asbplayer records them
    when the card is sent (_asb_after_card).
    """
    desde, hasta = _context_range(segs, idx, _card_sentences(), pad_before, pad_after)
    frase = " ".join(x["text"] for x in segs[desde:hasta + 1])

    audio_name = image_name = ""
    if netflix:
        audio_name = segs[idx].get("audio_file", "")
        image_name = segs[idx].get("image_file", "")
    else:
        try:
            audio_name = piper_tts.speak(frase)
        except Exception as e:                          # noqa: BLE001
            failures.warn_once("text-tts", "sin voz para las tarjetas de texto", e)

    info = _word_info(selection, frase)
    lemma, pos = info["lemma"], info["pos"]
    z = nlp.zipf(selection)
    frase_es = _card_es(frase, _around(segs, desde, hasta))
    senses, info["word_es"], _ = _word_senses(selection, info, frase_es)
    pos = info["pos"]
    word_es = info["word_es"]
    return {
        "paraula": selection,
        "lema": lemma, "pos": pos, "headword": info["headword"],
        "senses": _sense_rows(senses, info),
        "active": _active(senses, info, frase_es, word_es),
        "frase": frase,
        **_back(selection, info, frase_es),
        "exemples": "\n".join(_examples_for(lemma, s["id"], frase)),
        "freq_zipf": z, "freq_rank": nlp.freq_badge(z),
        "audio_file": audio_name,
        "image_file": image_name,
        "clip_file": "",
        # in a book "@ 07:16" means nothing: the sentence number goes there
        "font": (f"{s['title']} @ {_fmt_ts(segs[idx]['start'])}" if netflix
                 else f"{s['title']} · {idx + 1}/{len(segs)}"),
    }


def _resolve_index(s: dict, idx: int, start: float | None) -> int:
    """The browser's segment_index → the current one (see _seg_index)."""
    return _seg_index(json.loads(s["transcript_json"]), idx, start)


def _bad_index(s: dict, idx: int, start: float | None = None):
    n = len(json.loads(s["transcript_json"]))
    if idx == -1 and start is not None:
        # _seg_index: with a start and no line starting there, the transcript was
        # replaced meanwhile; no other line is served in its place
        return _err("err.line_gone",
                    "Esa línea ya no está en la transcripción.")
    if not 0 <= idx < n:
        return _err("err.bad_segment",
                    f"segment_index fuera de rango (0-{n - 1})",
                    args=(n - 1,))
    return None


@app.post("/api/cards/preview")
def card_preview(req: PreviewReq, request: Request):
    s = db.get_session(CON, req.session_id)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    idx = _resolve_index(s, req.segment_index, req.seg_start)
    bad = _bad_index(s, idx, req.seg_start)
    if bad:
        return bad
    p = _build_preview(s, idx, req.selection, req.pad_before, req.pad_after, req.offset, req.rate)
    line = json.loads(s["transcript_json"])[idx]["text"]
    return {**p, "notes": _explained(line, req.selection) if _is_local_client(request) else "",
            "explain": _to_explain(request, _settings()["card_kind"], line, req.selection)}


class MineReq(BaseModel):
    session_id: str
    segment_index: int
    selection: str
    paraula_es: str = ""
    offset: float = 0.0
    rate: float = Field(1.0, ge=0.5, le=2)
    seg_start: float | None = None
    replay: bool = True           # see _mine
    kind: Literal["word", "sentence"] | None = None      # None: as in Settings


@app.post("/api/cards/mine")
def card_mine(req: MineReq, request: Request):
    """One-shot mining: preview + create + send to Anki, without a panel."""
    s = db.get_session(CON, req.session_id)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    idx = _resolve_index(s, req.segment_index, req.seg_start)
    bad = _bad_index(s, idx, req.seg_start)
    if bad:
        return bad
    r = _mine(s, idx, req.selection, req.paraula_es, req.offset, req.rate, req.replay, req.kind)
    # the card doesn't wait for it: the page asks now, and it goes to the card made
    return {**r, "explain": not r["duplicate"] and not r["voiced"] and _to_explain(
        request, req.kind or _settings()["card_kind"], json.loads(s["transcript_json"])[idx]["text"], req.selection)}


def _mine(s: dict, idx: int, selection: str, paraula_es: str = "", offset: float = 0.0,
          rate: float = 1.0, replay: bool = True, kind: str | None = None) -> dict:
    """The card of a word in line idx, made and on its way to Anki. replay: over a page and
    still without voice, asbplayer may play the line again to record it."""
    p = _build_preview(s, idx, selection, offset=offset, rate=rate)
    active_es = (p["senses"][p["active"]]["es"]
                 if p["translated"] and p["senses"] and p["active"] >= 0 else "")
    paraula_es = paraula_es or p["paraula_es"] or active_es
    cid = db.create_card(
        CON, session_id=s["id"], segment_index=idx,
        paraula=p["paraula"], lema=p["lema"], pos=p["pos"],
        paraula_es=paraula_es, frase=p["frase"], frase_es=p["frase_es"],
        freq_rank=p["freq_rank"], audio_file=p["audio_file"],
        image_file=p["clip_file"] or p["image_file"], font=p["font"],
        language=_lang(),
        definicio=_html_lines(p["definicio"]),
        exemples=_html_lines(p["exemples"]), kind=kind or _settings()["card_kind"],
        # looked up now and not before: the audio takes a while, and it may have come meanwhile
        notes=_html_lines(_explained(json.loads(s["transcript_json"])[idx]["text"], selection)))
    if p["lema"]:
        db.mark_learning_if_new(CON, p["lema"], _lang())
    _flush()
    st = db.card_status(CON, cid)
    netflix = _asb_after_card(s["id"], idx, cid, bool(p["audio_file"]), p["frase"]) if replay else ""
    return {"card_id": cid, "sent_now": st == "sent", "duplicate": st == "duplicate",
            "voiced": not st,             # see _voice_to_twin
            "voice": bool(p["audio_file"]),
            "pending": len(db.pending_cards(CON)),
            "word_status": db.word_statuses(CON, _lang()).get(p["lema"]),
            "lema": p["lema"], "paraula": p["paraula"], "netflix": netflix}


# ---------- the cards of several words in one go ----------

class BatchWord(BaseModel):
    segment_index: int
    selection: str
    lemma: str = ""
    seg_start: float | None = None


class BriefReq(BaseModel):
    session_id: str
    words: list[BatchWord] = Field(max_length=50)


class BatchReq(BaseModel):
    session_id: str
    words: list[BatchWord] = Field(min_length=1, max_length=50)
    offset: float = 0.0
    rate: float = Field(1.0, ge=0.5, le=2)


@app.post("/api/words/brief")
def words_brief(req: BriefReq):
    """What each word of the list is called and means, as its card will say it: [{word (its
    dictionary form, if it's another), es}]. DeepL isn't asked: its quota is for the lines
    somebody looks at, and this list may be thirty nobody does."""
    s = db.get_session(CON, req.session_id)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    segs, out = json.loads(s["transcript_json"]), []
    for w in req.words:
        idx = _seg_index(segs, w.segment_index, w.seg_start)
        if not 0 <= idx < len(segs):
            out.append({"word": "", "es": ""})
            continue
        _, line_es, _ = _segment_es_at(s["id"], idx, segs[idx]["start"])
        info = _word_info(w.selection, segs[idx]["text"])
        senses, word_es, _ = _word_senses(w.selection, info, line_es)
        at = _active(senses, info, line_es, word_es)
        word, said, lemma = info["headword"], w.selection.strip().lower(), info["lemma"]
        if not word and lemma != said and not _known_word(lemma):
            word = said                  # «personne»: for spaCy its lemma is «personn»
        out.append({"word": word, "es": word_es or (senses[at][0] if at >= 0 else "")})
    return {"words": out}


_BATCH_LOCK = threading.Lock()      # looking whether there is one and starting it, in one go
# One card at a time, whoever asks for them: each one is several runs of ffmpeg, and the
# film goes on playing meanwhile.
_BATCH_TURN = threading.Lock()


def _batch_label(request) -> str:
    """One of these jobs at a time for each person: the owner and each guest."""
    return "cards:" + ("" if _is_local_client(request) else request.client.host)


@app.get("/api/cards/batch")
def cards_batch_now(request: Request):
    """The words that have a card already, and the job of whoever asks if it is running."""
    return {"job_id": jobs.running_with_label(_batch_label(request)),
            "words": sorted(db.carded_words(CON, _lang()))}


@app.post("/api/cards/batch")
def cards_batch(req: BatchReq, request: Request):
    """The cards of several words, in the background."""
    if not db.get_session(CON, req.session_id):
        return JSONResponse({"error": "not found"}, status_code=404)
    label = _batch_label(request)
    with _BATCH_LOCK:
        running = jobs.running_with_label(label)
        if running:
            return {"job_id": running, "already_running": True}
        return {"job_id": jobs.start(_batch_work, req, label=label)}


@app.post("/api/cards/batch/{jid}/stop")
def cards_batch_stop(jid: str, request: Request):
    """The one being made is finished; the rest aren't."""
    if (jobs.get(jid) or {}).get("label") != _batch_label(request):
        return JSONResponse({"error": "not found"}, status_code=404)
    jobs.stop(jid)
    return {"ok": True}


def _batch_work(jid: str, req: BatchReq) -> dict:
    """One card after another, each as /api/cards/mine makes it. If one fails, on to the
    next. What is done so far is always in the job: the page takes those words off."""
    lang, total = _lang(), len(req.words)
    out: dict = {"total": total, "made": [], "missed": [], "stopped": False}
    for n, w in enumerate(req.words):
        with _BATCH_TURN:
            # in another language, the rest would be looked up there and go to its deck
            if jobs.stopping(jid) or _lang() != lang:
                return {**out, "stopped": True}
            jobs.set_progress(jid, n / total, f"Creando tarjetas: {n + 1} de {total}",
                              key="job.cards", args=[n + 1, total])
            where, more = _batch_card(req, w)
        out = {**out, where: [*out[where], {"lemma": w.lemma, "word": w.selection, **more}]}
        jobs.so_far(jid, out)
    return out


def _batch_card(req: BatchReq, w: BatchWord) -> tuple[str, dict]:
    """("made", what the page wants to know of it) or ("missed", {why})."""
    s = db.get_session(CON, req.session_id)
    idx = _resolve_index(s, w.segment_index, w.seg_start) if s else -1
    if not s or _bad_index(s, idx, w.seg_start):
        return "missed", {"why": "gone"}
    if {w.lemma.strip().lower(), w.selection.strip().lower()} & db.carded_words(CON, _lang()):
        return "missed", {"why": "dup"}
    try:
        r = _mine(s, idx, w.selection, offset=req.offset, rate=req.rate, replay=False)
    except Exception as e:                              # noqa: BLE001
        _log.warning("una tarjeta de varias (%s): %s", w.selection, e)
        return "missed", {"why": "failed"}
    if r["duplicate"]:
        return "missed", {"why": "dup"}
    return "made", {"voice": r["voice"], "queued": not (r["sent_now"] or r["voiced"]),
                    "lema": r["lema"], "status": r["word_status"]}


# ---------- the cards made by earlier versions ----------
# They are looked up again as they would be made today (old_cards.py); the person sees what
# changes and chooses. Only one of these jobs at a time: they read and write the same cards.

_OLD_CARDS = ("look", "change", "undo")
_OLD_CARDS_LOCK = threading.Lock()


def _old_cards_job() -> tuple[str | None, str]:
    """(the job that is running, what it does)."""
    return next(((jid, what) for what in _OLD_CARDS if (jid := jobs.running_with_label(f"old-cards:{what}"))),
                (None, ""))


def _old_cards_start(what: str, work, *args) -> dict:
    with _OLD_CARDS_LOCK:
        running, doing = _old_cards_job()
        if running:
            return {"job_id": running, "doing": doing, "already_running": True}
        return {"job_id": jobs.start(work, *args, label=f"old-cards:{what}"), "doing": what}


def _card_now(card: dict) -> dict:
    """What a card already made would say today, by the same way as a new one; but neither
    DeepL nor an AI is asked: there may be thousands of them. For old_cards.compare*()."""
    word, text = card["paraula"], card["frase"]
    info = _word_info(word, text)
    info["sentence"] = text
    line = card["frase_es"] or _sentence_es(text)
    senses, info["word_es"], _ = _word_senses(word, info, line)
    if old_cards.is_definition(card):
        return {"definition": _only_definition(word, info), "key": info["gloss_key"], "pos": info["pos"]}
    at = _active(senses, info, line, info["word_es"])
    shown = senses[at][0] if at >= 0 else ""
    alone = info["word_es"] or shown
    x = _expression(word, text, senses, line, info.get("by_line", ""), shown=shown) or {}
    first = bool(x.get("first") and x["es"])
    key = info["gloss_key"]
    return {"says": f"{x['entry']} — {x['es']}" if first else _card_word({**info, "word_es": alone}) if alone else "",
            "word": alone, "expression": first, "line": line,
            # the other parts of speech too: «tort» can be «error» as well
            "senses": [es for es, _ in [*senses, *_dict().lookup(key), *wikdict.translations(key)]]}


def _old_card(card: dict, known: dict) -> dict | None:
    today = _card_now(card)
    found = old_cards.compare_definition(card, today) if "definition" in today else old_cards.compare(card, today, known)
    return found and {"id": card["id"], "word": card["paraula"], "sentence": card["frase"], "was": found["old"], **found}


def _look_at_old_cards(jid: str) -> dict:
    """One card after another. What is found is always in the job: it can be stopped."""
    lang = _lang()
    wikdict.prepare()
    lacking = next((k for k in failures.keys() if k and k[0] in ("deg.dict_some", "deg.dict_none")), None)
    if lacking:                            # with fewer senses, what was right would look wrong
        raise jobs.JobError(lacking[0], "Falta un diccionario de tu idioma.", lacking[1:])
    cards = [c for c in db.cards_in_anki(CON, lang) if old_cards.in_spanish(c)]
    known = counterpart._vocabulary(_dict())
    out: dict = {"total": len(cards), "seen": 0, "missed": 0, "stopped": False, "cards": []}
    for n, card in enumerate(cards):
        if jobs.stopping(jid) or _lang() != lang or not languages.spanish_sources_active():
            return {**out, "stopped": True}
        jobs.set_progress(jid, n / len(cards), f"Revisando tarjetas: {n + 1} de {len(cards)}",
                          key="job.old_cards", args=[n + 1, len(cards)])
        out = {**out, "seen": n + 1}
        try:
            with languages.held(lang):
                found = _old_card(card, known)
        except Exception as e:                          # noqa: BLE001
            _log.warning("looking up an old card again: %s", e)
            out["missed"] += 1
            continue
        if found:
            out["cards"] = [*out["cards"], found]
        jobs.so_far(jid, out)
    return out


def _write_old_cards(jid: str, todo: list, write) -> dict:
    """write(one of todo) → (the card's id, what happened). If Anki is closed halfway, the
    rest is left as it was."""
    out: dict = {"total": len(todo), "changed": [], "edited": [], "gone": [], "shared": [], "failed": [],
                 "closed": False, "stopped": False}
    for n, one in enumerate(todo):
        if jobs.stopping(jid):
            out["stopped"] = True
            break
        jobs.set_progress(jid, n / len(todo), f"Cambiando tarjetas: {n + 1} de {len(todo)}",
                          key="job.old_cards_write", args=[n + 1, len(todo)])
        try:
            with _FLUSH_LOCK:              # nobody else writes in that note meanwhile
                card_id, how = write(one)
        except (OSError, ValueError) as e:
            _log.warning("Anki stopped answering while changing old cards: %s", e)
            out["closed"] = True
            break
        out[how].append(card_id)
    _flush()                               # the ones made in the meantime found the lock taken
    return out


def _change_old_cards(jid: str, cards: list) -> dict:
    theirs, batch = _settings()["note_types"], uuid.uuid4().hex[:12]
    return _write_old_cards(jid, cards, lambda c: (c.id, old_cards.change(
        CON, c.id, c.what, c.old, _html_lines(c.new) if c.what == "definicio" else c.new.strip(), batch, theirs)))


def _undo_old_cards(jid: str, changes: list[dict]) -> dict:
    theirs = _settings()["note_types"]
    return _write_old_cards(jid, changes, lambda c: (c["card_id"], old_cards.undo(CON, c, theirs)))


class OldCard(BaseModel):
    """What the page was told of a card. It is only changed if it still says `old`."""
    id: str
    what: Literal["paraula_es", "definicio"]
    old: str
    new: str = Field(pattern=r"\S")


class OldCardsReq(BaseModel):
    cards: list[OldCard] = Field(min_length=1, max_length=20_000)


@app.get("/api/old-cards")
def old_cards_now(request: Request):
    """Whether there is anything to look at, the job that is running and how many changes
    can be taken back."""
    if not _is_local_client(request) or not languages.spanish_sources_active():
        return {"available": False, "cards": 0, "undo": 0, "job_id": None, "doing": ""}
    jid, doing = _old_cards_job()
    return {"available": True, "cards": len(db.cards_in_anki(CON, _lang())),
            "undo": len(db.last_card_changes(CON, _lang())), "job_id": jid, "doing": doing}


@app.post("/api/old-cards/look")
def old_cards_look():
    """The cards in Anki whose word has another meaning today, in the background."""
    # telling a meaning from a change of form needs Spanish (spanish.py)
    checks = _setup_checks()
    if not (languages.spanish_sources_active() and all(checks[k] for k in ("spacy", "translator", "forms", "dictionary"))):
        return _err("onb.lang_missing", "Falta descargar el traductor y los diccionarios de tu idioma.", 409)
    return _old_cards_start("look", _look_at_old_cards)


@app.post("/api/old-cards/change")
def old_cards_change(req: OldCardsReq):
    if not anki.is_up(_settings().get("anki_port")):
        return _err("err.anki_closed", "Anki no está abierto", 409)
    return _old_cards_start("change", _change_old_cards, req.cards)


@app.post("/api/old-cards/undo")
def old_cards_undo():
    """Puts back the last ones that were changed in one go."""
    if not anki.is_up(_settings().get("anki_port")):
        return _err("err.anki_closed", "Anki no está abierto", 409)
    return _old_cards_start("undo", _undo_old_cards, db.last_card_changes(CON, _lang()))


@app.post("/api/old-cards/stop")
def old_cards_stop():
    jid, _ = _old_cards_job()
    if jid:
        jobs.stop(jid)
    return {"ok": True}


class CardReq(BaseModel):
    session_id: str
    segment_index: int
    paraula: str
    lema: str
    pos: str = ""
    paraula_es: str = ""
    frase: str
    frase_es: str = ""
    freq_rank: str = ""
    audio_file: str = ""
    image_file: str = ""
    font: str = ""
    # From the editor, one item per line. definicio=None: the usual one, taken
    # from the dictionary (clients that don't send it).
    definicio: str | None = None
    exemples: str = ""
    notes: str = ""
    seg_start: float | None = None
    kind: Literal["word", "sentence"] | None = None


@app.post("/api/cards")
def create_card(req: CardReq):
    s = db.get_session(CON, req.session_id)
    idx = (_resolve_index(s, req.segment_index, req.seg_start) if s
           else req.segment_index)
    resolved = idx
    if idx < 0:         # the line is gone: the content is the client's,
        idx = req.segment_index     # it isn't resolved to another line (or -1)
    cid = db.create_card(CON, session_id=req.session_id,
                         segment_index=idx, paraula=req.paraula,
                         lema=req.lema, pos=req.pos, paraula_es=req.paraula_es,
                         frase=req.frase, frase_es=req.frase_es,
                         freq_rank=req.freq_rank,
                         audio_file=req.audio_file if anki.media_path(req.audio_file) else "",
                         image_file=req.image_file if anki.media_path(req.image_file) else "",
                         font=req.font, language=_lang(),
                         definicio=(_definition(req.paraula, req.lema, req.pos)
                                    if req.definicio is None
                                    else _html_lines(req.definicio)),
                         exemples=_html_lines(req.exemples),
                         notes=_html_lines(req.notes),
                         kind=req.kind or _settings()["card_kind"])
    if req.lema:
        db.mark_learning_if_new(CON, req.lema, _lang())
    _flush()
    # THIS card is checked: the send count mixes in the queued ones, and a
    # duplicate (the word is already in Anki) is discarded. Before, it was
    # announced as "queued", as if it would arrive when Anki opened, and it
    # never did.
    st = db.card_status(CON, cid)
    netflix = _asb_after_card(req.session_id, resolved, cid,
                              bool(req.audio_file), req.frase)
    return {"card_id": cid, "sent_now": st == "sent", "duplicate": st == "duplicate",
            "voiced": not st,             # see _voice_to_twin
            "pending": len(db.pending_cards(CON)),
            "word_status": db.word_statuses(CON, _lang()).get(req.lema.strip().lower()),
            "netflix": netflix}


_FLUSH_LOCK = threading.Lock()


def _flush() -> int:
    if not _FLUSH_LOCK.acquire(blocking=False):
        return 0                          # a flush is already running
    try:
        return _flush_locked()
    finally:
        _FLUSH_LOCK.release()


def _flush_locked() -> int:
    if not anki.is_up(_settings().get("anki_port")):
        return 0
    layout, theirs = _settings()["card_layout"], _settings()["note_types"]
    n, gone = 0, None
    for card in db.pending_cards(CON):
        try:
            note_id = anki.send_card(card, _deck_for(card.get("language")), layout, theirs)
            db.mark_card_sent(CON, card["id"], note_id)
            n += 1
        except anki.AnkiError as e:
            if "duplicate" in str(e).lower():
                if not _voice_to_twin(card):
                    db.mark_card_duplicate(CON, card["id"])
                continue
            # Anki answered, but doesn't want THIS card. Before, it stopped here and
            # all the ones behind were never sent ("sending 2…", PR #16). It is
            # skipped, reported, and on we go.
            failures.warn_once(
                "anki-card",
                f"Anki rechazó la tarjeta «{card.get('paraula') or card.get('frase', '')[:40]}»; "
                "se queda en la cola y las demás se envían igual.", e)
            continue
        except (anki.NoteTypeGone, anki.FieldGone) as e:
            # a note type of theirs that isn't as they chose it: its cards wait
            gone = (theirs["use"][card["kind"]], e)
            continue
        except Exception:
            break                         # Anki stopped answering: don't insist
    failures.forget("anki-note-type")
    if gone:
        name, e = gone
        failures.warn_once(
            "anki-note-type", f"El tipo de nota «{name}» ya no está en Anki como lo elegiste: esas "
            "tarjetas esperan. Vuelve a elegirlo en Ajustes → Anki.", e, say=["deg.note_type", name])
    return n


# ---------- cards that came out without voice ----------

def _mute(cards: list[dict]) -> set[str]:
    """The ids of the cards that should have a voice and don't.

    An empty audio_file isn't enough to know. A text has none by nature, a card
    Anki refused isn't anywhere, and the ones asbplayer sends by itself (no
    session) carry their audio in the note. asbplayer also records straight into
    the note of a card made here (_asb_record), so the note has the last word; with
    Anki closed, nothing is said of those."""
    cards = [c for c in cards if not c["audio_file"] and c["status"] != "duplicate"
             and c["source_type"] not in ("", "text")]
    sent = [c["anki_note_id"] for c in cards if c["anki_note_id"]]
    empty = None
    if sent and anki.is_up(_settings().get("anki_port")):
        empty = _guarded(anki.notes_without_audio, sent, _settings()["note_types"], default=None)
    return {c["id"] for c in cards if not c["anki_note_id"] or (
        c["source_type"] != "asbplayer" if empty is None else c["anki_note_id"] in empty)}


def _give_voice(card: dict, audio: str, image: str):
    """The voice, and the image if there is one, into a card already made: its note
    in Anki first, so that a failure there leaves it still marked. Whoever calls
    holds _FLUSH_LOCK: a card on its way to Anki would arrive without them."""
    old_image = card["image_file"] or ""
    card = {**card, "audio_file": audio, "image_file": image or old_image}
    if card["anki_note_id"]:
        anki.update_media(card, _settings()["note_types"], old_image)
    db.set_card_media(CON, card["id"], card["audio_file"], card["image_file"])


def _voice_to_twin(card: dict) -> bool:
    """Anki refused this card because it has that word. If what it has is this same
    card, made before without voice, the voice goes there and this one is dropped."""
    twins = db.twin_cards(CON, card) if card["audio_file"] else []
    mute = _mute(twins)
    for old in twins:
        if old["id"] in mute:
            try:
                _give_voice(old, card["audio_file"], card["image_file"])
            except Exception as e:                      # noqa: BLE001
                _log.warning("voice for the card already made: %s", e)
                return False
            db.delete_card(CON, card["id"])
            return True
    return False


def _card_lines(card: dict, segs: list) -> tuple[int, int, int]:
    """Where the card's line is now, and from which line to which its sentence goes.
    The ones that arrived later (Whisper) may have moved it. -1: it's gone, and no
    other one is taken in its place."""
    here, frase = card["segment_index"], card["frase"]
    idx = next((i for i in sorted(range(len(segs)), key=lambda i: abs(i - here))
                if f" {segs[i]['text']} " in f" {frase} "), -1)
    if idx < 0:           # the sentence was edited: its line still shares words with it
        same = 0 <= here < len(segs) and _asb_words(segs[here]["text"]) & _asb_words(frase)
        return (here, here, here) if same else (-1, -1, -1)
    lo = hi = idx
    while lo > 0 and " ".join(x["text"] for x in segs[lo - 1:hi + 1]) in frase:
        lo -= 1
    while hi + 1 < len(segs) and " ".join(x["text"] for x in segs[lo:hi + 2]) in frase:
        hi += 1
    return idx, lo, hi


@app.post("/api/cards/{card_id}/record-again")
def card_record_again(card_id: str):
    """The voice and the image of a card that came out without voice. On a site, what
    was just recorded of its line (/api/streaming/clip, /api/asbplayer/capture); from
    a video, cut again. It only fills in what is missing, so guests can use it too."""
    c = db.get_card(CON, card_id)
    s = db.get_session(CON, c["session_id"]) if c else None
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    closed = _err("err.anki_closed", "Anki no está abierto", 409)
    if c["anki_note_id"] and not anki.is_up(_settings().get("anki_port")):
        return closed
    if not _mute([c]):
        return {"ok": True}
    segs = json.loads(s["transcript_json"])
    idx, desde, hasta = _card_lines(c, segs)
    if idx < 0:
        return _err("err.line_gone", "Esa línea ya no está en la transcripción.", 404)
    if s["source_type"] == "asbplayer":
        audio, image = segs[idx].get("audio_file", ""), segs[idx].get("image_file", "")
    else:
        audio, still, clip = _cut_media(s, segs, idx, desde, hasta, s["sub_offset"], s["sub_rate"])
        image = clip or still
    if not audio:
        return _err("err.no_voice", "no se pudo sacar la voz de esa frase", 502)
    with _FLUSH_LOCK:
        try:
            _give_voice(db.get_card(CON, card_id), audio, image)    # it may be in Anki by now
        except (anki.AnkiError, OSError) as e:
            _log.warning("voice for the card already made: %s", e)
            return closed
    _flush()
    return {"ok": True}


def _said_at(s: dict, segs: list[dict], idx: int | None) -> float | None:
    """The second of the film when line `idx` is said; None if there is no such line."""
    if idx is None or not 0 <= idx < len(segs):
        return None
    return _on_film(segs[idx]["start"], s["sub_offset"], s["sub_rate"])


def _line_start(card: dict) -> float | None:
    """The second of its episode where the card's line is; None if it isn't known
    which episode it was (asbplayer only gives the name of the subtitle file)."""
    s = db.get_session(CON, card["session_id"])
    if not s or not _episode_url(s, 0):
        return None
    segs = json.loads(s["transcript_json"])
    return _said_at(s, segs, _card_lines(card, segs)[0])


@app.post("/api/anki/flush")
def anki_flush():
    return {"sent": _flush(), "pending": len(db.pending_cards(CON))}


@app.get("/api/anki/status")
def anki_status():
    port, diag = anki.find_port(_settings().get("anki_port"))
    up = port is not None
    if up:
        reason = "ok"
    elif any(v == "squatted" for v in diag.values()):
        reason = "squatted"
    else:
        reason = "down"
    decks = anki.invoke("deckNames") if up else []
    # The note type to choose in asbplayer. Whoever installed before the rename
    # has it as "CatalaMiner", and was looking for "LinguaMiner".
    model = _guarded(anki.model_in_use, default=config.NOTE_TYPE) if up else config.NOTE_TYPE
    return {"up": up, "port": port, "reason": reason, "diag": diag,
            "decks": decks, "deck": _settings()["deck"], "model": model,
            "pending": len(db.pending_cards(CON)),
            # has any card reached it? Until then it isn't "not responding": it just
            # hasn't connected yet
            "used": db.has_cards(CON, sent=True)}


# ---------- bridge with asbplayer (Netflix and other sites) ----------
# asbplayer points here instead of at AnkiConnect. See app/ankiproxy.py.

_ASB_SESSION = "asbplayer"      # the cards don't come from one of your sessions
_ANKI_DOWN = ("LinguaMiner no encuentra Anki: ábrelo (con AnkiConnect) y "
              "vuelve a probar · LinguaMiner can't find Anki: open it "
              "(with AnkiConnect) and try again")


def _guarded(fn, *args, default=""):
    """A piece of data that doesn't come out (translator, dictionary) can't bring
    down the card: asbplayer already recorded the audio and the clip, and they
    would be lost."""
    try:
        return fn(*args)
    except Exception as e:                              # noqa: BLE001
        _log.warning("puente asbplayer, %s: %s", getattr(fn, "__name__", fn), e)
        return default


def _enrich_note(note: dict) -> dict | None:
    """Completes a LinguaMiner note from asbplayer with what LinguaMiner knows.

    Only fills in what arrives empty: what you wrote in asbplayer's dialog
    wins. The audio and image aren't touched (they go separately, in
    note.audio / note.picture). Returns what has to be recorded in the
    database, or None if the note isn't a LinguaMiner one."""
    if note.get("modelName") not in (config.NOTE_TYPE, config.NOTE_TYPE_LEGACY):
        return None
    f = note.get("fields")
    if not isinstance(f, dict):
        return None
    # to the deck of the language you're studying, like the cards LinguaMiner
    # makes: the one in asbplayer's settings is a single deck for all languages
    note["deckName"] = _deck_for(_lang())
    plain, esc = ankiproxy.plain, ankiproxy.esc

    def empty(k):
        return not plain(f.get(k))

    untranslated = [k for k in ("ParaulaES", "FraseES") if empty(k)]

    frase_raw = f.get("Frase") or ""
    frase = plain(frase_raw)
    typed = plain(f.get("Paraula"))
    word = typed or ankiproxy.highlighted(frase_raw)
    if not word and not frase:
        return None                   # nothing to complete: passes through as is

    frase_es = plain(f.get("FraseES"))
    if frase and not frase_es:
        frase_es = _guarded(_card_es, frase)
        if frase_es:
            f["FraseES"] = esc(frase_es)

    lemma = pos = freq = ""
    if word:
        if not typed:
            f["Paraula"] = esc(word)
        info = _guarded(_word_info, word, frase, default=None) or {
            "lemma": word.lower(), "pos": "", "headword": "", "word_es": ""}
        if info.get("mt"):
            info["word_es"] = _guarded(
                lambda: _word_senses(word, info, frase_es or "")[1],
                default=info["word_es"])
        lemma, pos = info["lemma"], info["pos"]
        if empty("ParaulaES"):
            f["ParaulaES"] = esc(_card_word(info))
        if empty("Definicio"):
            back = _guarded(_back, word, {**info, "gloss_key": info.get("gloss_key") or lemma,
                                          "own_form": info.get("own_form", False)}, "", default=None)
            f["Definicio"] = _html_lines(back["definicio"]) if back else ""
            if back and not back["translated"]:
                f.update(dict.fromkeys(untranslated, ""))
                if "ParaulaES" in untranslated:
                    f["ParaulaES"] = esc(back["paraula_es"])
        if empty("Exemples"):
            ex = _guarded(_examples_for, lemma, _ASB_SESSION, frase, default=[])
            f["Exemples"] = _html_lines("\n".join(ex))
        freq = _guarded(lambda w: nlp.freq_badge(nlp.zipf(w)), word)
        if empty("Freq"):
            f["Freq"] = esc(freq)
    else:
        # Sentence card. Paraula is the first field and can't be empty (Anki
        # rejects the note); the sentence goes on the front and isn't repeated.
        f["Paraula"] = esc(frase)
        f["Frase"] = ""

    tags = [t for t in (note.get("tags") or []) if isinstance(t, str)]
    if "lingua-miner" not in tags:
        tags.append("lingua-miner")
    note["tags"] = tags
    return {"paraula": plain(f.get("Paraula")), "lema": lemma, "pos": pos,
            "paraula_es": plain(f.get("ParaulaES")), "frase": frase,
            "frase_es": plain(f.get("FraseES")), "freq_rank": plain(f.get("Freq")) or freq,
            "font": plain(f.get("Font")) or "asbplayer",
            "definicio": f.get("Definicio") or "",
            "exemples": f.get("Exemples") or "", "notes": f.get("Notes") or ""}


def _record_card(card: dict, note_id: int):
    """The asbplayer card also counts in LinguaMiner: the word becomes
    "learning" and, when it matures in Anki, known (sync-statuses)."""
    try:
        db.create_card(CON, session_id=_ASB_SESSION, segment_index=-1,
                       audio_file="", image_file="", language=_lang(),
                       anki_note_id=note_id, **card)
        if card["lema"]:
            db.mark_learning_if_new(CON, card["lema"], _lang())
    except Exception as e:                              # noqa: BLE001
        _log.warning("puente asbplayer, guardar la tarjeta: %s", e)


def _into_its_fields(note: dict):
    """asbplayer brings the voice and the picture for a card made here (_asb_record), and it
    only knows the fields of our note type for words. If the card is in another one, they go
    to theirs; and its sentence, which has its word marked, stays."""
    card = db.card_of_note(CON, note.get("id"))
    theirs = _settings()["note_types"]
    if not card or not isinstance(note.get("fields"), dict):
        return
    model, now = anki.note_now(note["id"])
    places = anki.places_of(model, theirs, card["kind"])
    if places is None:
        if model == config.NOTE_TYPE_SENTENCE:
            note["fields"].pop("Frase", None)
        return
    note["fields"] = notetypes.add({k: v for k, v in note["fields"].items() if k in ("Audio", "Imatge")},
                                   places, now)
    for key, what in (("audio", "audio"), ("picture", "picture")):
        media = note.get(key)
        for m in media if isinstance(media, list) else [media]:
            if isinstance(m, dict):
                m["fields"] = [f for f in [places.get(what)] if f]


def _ankiconnect(payload) -> dict:
    if not (isinstance(payload, dict) and isinstance(payload.get("action"), str)):
        return {"result": None, "error": "LinguaMiner: petición AnkiConnect no válida"}
    action = payload["action"]
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    note = params.get("note")
    if isinstance(note, dict) and note.get("modelName") in (config.NOTE_TYPE,
                                                             config.NOTE_TYPE_LEGACY):
        _NF_STATE["note_seen"] = time.time()   # the guide: asbplayer now reaches here
    if action == "addNote" and _asb_is_capture(note):
        # Ctrl+Shift+Z on Netflix: the line goes to LinguaMiner, not to Anki (Anki
        # doesn't even need to be open); the word is chosen there
        return _asb_capture(note)
    pref = _settings().get("anki_port")
    if anki.find_port(pref)[0] is None:
        return {"result": None, "error": _ANKI_DOWN}
    if action == "modelNames":
        # So that "LinguaMiner" shows up in asbplayer's list of note types even if
        # you've never sent a card from the app
        _guarded(anki.ensure_note_type, _settings()["card_layout"])
    card = None
    if (action in ("addNote", "guiAddCards") and isinstance(note, dict)
            and note.get("modelName") in (config.NOTE_TYPE, config.NOTE_TYPE_LEGACY)):
        # to the note type this Anki has: the settings file made with Anki closed
        # says "LinguaMiner", and an install from before the rename only has
        # "CatalaMiner" (Anki would reject the note)
        note["modelName"] = _guarded(anki.model_in_use, default=note["modelName"])
    if action in ("addNote", "guiAddCards") and isinstance(note, dict):
        card = _enrich_note(note)
        if card is not None:
            _nf_image_seen(_note_picture(note), quiet=False)
        if (note.get("modelName") in (config.NOTE_TYPE, config.NOTE_TYPE_LEGACY)
                and note.get("deckName")):
            _guarded(anki.ensure_deck, note["deckName"], default=None)
    if action == "updateNoteFields" and isinstance(note, dict):
        _guarded(_into_its_fields, note, default=None)
    try:
        resp = anki.forward(payload, pref)
    except Exception as e:                              # noqa: BLE001
        _log.warning("puente asbplayer, %s: %s", action, e)
        return {"result": None, "error": _ANKI_DOWN}
    if (action == "addNote" and card and isinstance(resp, dict)
            and not resp.get("error") and isinstance(resp.get("result"), int)):
        _record_card(card, resp["result"])
    return resp


@app.options("/ankiconnect")
def ankiconnect_preflight(request: Request):
    origin = request.headers.get("origin")
    if not ankiproxy.origin_allowed(origin):
        return Response(status_code=403)
    return Response(status_code=204, headers=ankiproxy.cors_headers(origin))


@app.post("/ankiconnect")
async def ankiconnect(request: Request):
    """AnkiConnect for asbplayer: same requests, same responses, and LinguaMiner
    notes reach Anki complete. asbplayer sends the JSON as text/plain, so the
    body is read by hand."""
    origin = request.headers.get("origin")
    if not ankiproxy.origin_allowed(origin):
        return JSONResponse({"result": None,
                             "error": "LinguaMiner: origen no permitido"},
                            status_code=403)
    try:
        payload = json.loads(await request.body() or b"null")
    except ValueError:
        payload = None
    out = await run_in_threadpool(_ankiconnect, payload)
    return JSONResponse(out, headers=ankiproxy.cors_headers(origin))


# ---------- Netflix from LinguaMiner (asbplayer over WebSocket) ----------
# asbplayer connects to /ws and acts as the recorder: LinguaMiner brings the
# episode's subtitles, seeks the video and asks it for the audio and image of
# the mined line. Its API doesn't give the playback position, so the line you
# just heard arrives with a key: Ctrl+Shift+Z on Netflix exports without a
# word, the bridge captures it (audio and image included) and the interface
# jumps to it.

_ASB_LOCK = threading.Lock()            # create/update the episode's session
_ASB_EVENTS: list[dict] = []            # captured lines, for the UI to jump to
_ASB_N = 0
# Captures the overlay on Netflix asked for (/api/asbplayer/capture): the
# LinguaMiner window must not jump to them, and the request waits for the
# recording to arrive.
_ASB_QUIET: set[str] = set()
# {session: line} it stopped waiting for: the extension records it instead, and
# asbplayer's recording may still arrive
_ASB_LATE: dict[str, str] = {}
_ASB_COND = threading.Condition()

# What the Netflix guide needs to know, and the large image warning. Without
# «Anchura máxima de captura», asbplayer records the whole window (3420×2148 on a
# retina Mac) and the card plays at ~2 fps: warned once per run.
BIG_IMAGE_WIDTH = 800
_NF_LOCK = threading.Lock()


def _nf_fresh() -> dict:
    return {"ext_seen": 0.0, "note_seen": 0.0, "image": None,
            "image_warned": False, "pending_warning": None,
            "layer": set(),              # the sites where the overlay already asked
            "sites": set()}              # and where the extension has already opened the app


_NF_STATE = _nf_fresh()


def _nf_ext_seen(site: str = "") -> None:
    """site: the one it has opened the app over, "" if it only says it is installed."""
    with _NF_LOCK:
        first = not _NF_STATE["ext_seen"]
        _NF_STATE["ext_seen"] = time.time()
        if site:
            _NF_STATE["sites"].add(site)
    if first:
        _note_ext(True)


def _note_ext(seen: bool) -> None:
    """Kept for the next time the app is opened: Chrome doesn't tell which extensions
    it has, and the Streaming page asked again for one that was already there."""
    with config.SETTINGS_LOCK:
        saved = config.read_settings()
        if bool(saved.get("ext_seen")) == seen:
            return
        try:
            config.write_settings({**saved, "ext_seen": seen})
        except OSError:                  # the video matters more: it is known until closing
            _log.warning("could not note down that the extension works", exc_info=True)


def _ext_known() -> bool:
    """Whether the extension has worked here, today or another day. The episodes whose
    subtitles it brought prove it too: they are from before it was noted down."""
    with _NF_LOCK:
        if _NF_STATE["ext_seen"]:
            return True
    return bool(_settings()["ext_seen"]) or db.has_media(CON, [*_EMBED_SITES, "web"])


def _nf_reset():
    """For the tests: the state of a freshly installed app."""
    with _NF_LOCK:
        _NF_STATE.clear()
        _NF_STATE.update(_nf_fresh())
    _note_ext(False)


def _nf_image_seen(data: bytes, quiet: bool) -> int | None:
    """Records the size of an asbplayer image. The first time it exceeds
    BIG_IMAGE_WIDTH it returns its width, to warn. If the overlay didn't ask
    for it (`quiet`), the warning is also kept for the LinguaMiner window."""
    dims = imgsize.dimensions(data or b"")
    if not dims:
        return None
    with _NF_LOCK:
        _NF_STATE["image"] = {"width": dims[0], "height": dims[1]}
        if dims[0] <= BIG_IMAGE_WIDTH or _NF_STATE["image_warned"]:
            return None
        _NF_STATE["image_warned"] = True
        if not quiet:
            _NF_STATE["pending_warning"] = dims[0]
        return dims[0]


def _nf_take_warning() -> int | None:
    """The pending warning for the LinguaMiner window, only once."""
    with _NF_LOCK:
        w, _NF_STATE["pending_warning"] = _NF_STATE["pending_warning"], None
        return w


def _note_picture(note: dict) -> bytes:
    """The bytes of the image an asbplayer note carries (base64)."""
    import base64
    item = note.get("picture")
    if isinstance(item, list):
        item = item[0] if item else None
    if not isinstance(item, dict) or not item.get("data"):
        return b""
    try:
        return base64.b64decode(item["data"])
    except ValueError:
        return b""


_WORDS = re.compile(r"\w+")
_SOURCE_RE = re.compile(
    r"^(?P<name>.*?)\s*\((?P<h>\d+)h(?P<m>\d+)m(?P<s>[\d.]+)s\)\s*$")
_TRACK_TAIL = re.compile(r"\s+-\s+[a-z]{2,3}(?:-[A-Za-z]{2,4})?\s+-\s+.*$")
# on Disney+ the name ends in the language: «Te Amo, Beth Cooper - English · [CC].vtt»
_DISNEY_TAIL = re.compile(r"\s+-\s+[^-]+$")
_TRACK_LANG = re.compile(r"\s-\s([a-z]{2,3})(?:-[A-Za-z]{2,4})?\s-\s")


def _asb_source(font: str) -> tuple[str, float | None]:
    """asbplayer source → (subtitle file, video second).
    «Génesis S01E01 … [CC].nfimsc (00h09m05.4s)» → («Génesis … .nfimsc», 545.4)."""
    m = _SOURCE_RE.match(font or "")
    if not m:
        return (font or "").strip(), None
    return (m["name"].strip(),
            int(m["h"]) * 3600 + int(m["m"]) * 60 + float(m["s"]))


def _asb_title(name: str, site: str = "") -> str:
    """«Génesis S01E01 Episodio 1 - ca - Catalán [CC].nfimsc»
    → «Génesis S01E01 Episodio 1»."""
    base = re.sub(r"\.[A-Za-z0-9]{2,6}$", "", name or "")
    if site == "disney":
        base = _DISNEY_TAIL.sub("", base)
    return (_TRACK_TAIL.sub("", base).strip() or base.strip()
            or ("Disney+" if site == "disney" else "Netflix"))


def _asb_track_lang(name: str) -> str:
    m = _TRACK_LANG.search(name or "")
    return m.group(1) if m else ""


def _asb_key(name: str) -> str:
    return "asbplayer:" + (name or "Netflix")


def _asb_find(name: str) -> dict | None:
    return db.find_session_by_media(CON, _asb_key(name), "asbplayer", _lang())


def _asb_words(text: str | None) -> set[str]:
    return {w.casefold() for w in _WORDS.findall(text or "")}


def _asb_site(m: dict | None) -> str:
    """Which site an asbplayer tab is from: "netflix", "disney" or ""."""
    title = ((m or {}).get("title") or "").casefold()
    if "netflix" in title or any(
            Path(t.get("fileName") or "").suffix.lower().startswith(".nf")
            for t in (m or {}).get("loadedSubtitles") or []):
        return "netflix"
    # only at the end of the title: «Loki | Official Trailer | Disney+ - YouTube» is not Disney+
    return "disney" if title.rstrip().endswith("disney+") else ""


def _asb_media(name: str | None = None, site: str | None = None,
               title: str | None = None) -> dict | None:
    """asbplayer's video with those subtitles (or, without a name, the active
    tab's). The ids change if you reload the tab: they are asked for each time.

    site (the overlay: "netflix" or "disney"): only tabs of that site, never
    asbplayer's tutorial or another. title: the episode being watched; the
    track that shares the most words with it wins."""
    res = asbws.HUB.call("get-bound-media", timeout=4) or {}
    media = [m for m in (res.get("media") or []) if m.get("loadedSubtitles")]
    if name:
        for m in media:
            if any(t.get("fileName") == name for t in m["loadedSubtitles"]):
                return m
        return None
    if site:
        media = [m for m in media if _asb_site(m) == site]
    want = _asb_words(title)

    def rank(m):
        shared = max((len(want & _asb_words(t.get("fileName")))
                      for t in m["loadedSubtitles"]), default=0)
        # «Frozen» shares its words with «Frozen 2»: the one with the same name wins
        other = _asb_words(re.sub(r"\|\s*disney\+\s*$", "", m.get("title") or "", flags=re.I)) != want
        return (-shared, other, not m.get("active"), m.get("type") != "streaming")

    media.sort(key=rank)
    return media[0] if media else None


def _asb_cues_to_segs(cues: list) -> list[dict]:
    from .transcribe import tokens_for_existing
    segs = []
    for c in sorted((c for c in cues if isinstance(c, dict)),
                    key=lambda c: c.get("start") or 0):
        # Netflix's [CC]: «[Lola]», «[música inquietant]» aren't dialogue
        text = subs.strip_annotations(ankiproxy.plain(str(c.get("text") or "")))
        if not text:
            continue
        segs.append({"start": (c.get("start") or 0) / 1000,
                     "end": (c.get("end") or 0) / 1000, "text": text})
    segs = tokens_for_existing(subs.one_by_one(segs))
    for i, seg in enumerate(segs):
        seg["para"] = i                  # one line, one paragraph: they're subtitles
    return segs


def _asb_locate(segs: list, ts: float | None, frase: str) -> int | None:
    """The captured line in the session: the one playing at that second (if there
    are several, the one matching the text); without a second, by the text."""
    if ts is not None:
        near = [i for i, x in enumerate(segs)
                if x["start"] - 0.5 <= ts <= x["end"] + 0.5]
        for i in near:
            if segs[i]["text"] and (segs[i]["text"] in frase or frase in segs[i]["text"]):
                return i
        if near:
            return min(near, key=lambda i: abs(segs[i]["start"] - ts))
    for i, x in enumerate(segs):
        if x["text"] == frase:
            return i
    return None


def _asb_save_media(item, default_ext: str) -> str:
    """Audio or image sent by asbplayer (base64) to MEDIA_DIR. Named asb-*: the
    _gc_media cleanup only touches the previews' cm-* files."""
    import base64
    if isinstance(item, list):
        item = item[0] if item else None
    if not isinstance(item, dict) or not item.get("data"):
        return ""
    ext = Path(str(item.get("filename") or "")).suffix.lstrip(".").lower()
    if not re.fullmatch(r"[a-z0-9]{2,5}", ext):
        ext = default_ext
    name = f"asb-{uuid.uuid4().hex[:12]}.{ext}"
    try:
        (config.MEDIA_DIR / name).write_bytes(base64.b64decode(item["data"]))
    except (ValueError, OSError) as e:
        _log.warning("asbplayer: no pude guardar %s: %s", name, e)
        return ""
    return name


def _asb_merge_media(old: list, new: list):
    """On reloading the subtitles, already captured lines keep their audio and
    image, and those that say the same, their translation."""
    recorded, es = ("audio_file", "image_file"), ("text_es", "es_b", "es_v", "es_by")
    for x in old:
        if any(x.get(k) for k in (*recorded, "text_es")):
            i = _asb_locate(new, (x["start"] + x["end"]) / 2, x["text"])
            # two films with the same title share the file name: without a single
            # word in common, that line isn't the one that was recorded
            if i is None:
                continue
            same = new[i]["text"] == x["text"]
            if same or _asb_words(new[i]["text"]) & _asb_words(x["text"]):
                for k in (*recorded, *es) if same else recorded:
                    if x.get(k):
                        new[i][k] = x[k]


def _asb_open(name: str | None = None, site: str | None = None,
              title: str | None = None) -> str:
    """Brings asbplayer's episode in as a LinguaMiner session (or updates it) and
    returns its id."""
    m = _asb_media(name, site, title)
    if m is None:
        raise asbws.AsbError("no-media")
    track = next((t for t in m["loadedSubtitles"]
                  if not name or t.get("fileName") == name), m["loadedSubtitles"][0])
    fname = track.get("fileName") or m.get("title") or "Netflix"
    web = _asb_site(m)
    source = "asbplayer-disney" if web == "disney" else "asbplayer"
    res = asbws.HUB.call("get-subtitles", {"mediaId": m["id"],
                                           "trackNumbers": [track.get("trackNumber", 0)]},
                         timeout=15) or {}
    segs = _asb_cues_to_segs(res.get("subtitles") or [])
    if not segs:
        raise asbws.AsbError("no-subtitles")
    with _ASB_LOCK:
        s = _asb_find(fname)
        if s:
            old = json.loads(s["transcript_json"])
            _asb_merge_media(old, segs)
            db.update_transcript(CON, s["id"], json.dumps(segs), "-", source,
                                 nlp.TOK_VERSION)
            _sync_follows(s["id"], old, segs)
            return s["id"]
        return db.create_session(
            CON, title=_asb_title(fname, web), source_type="asbplayer",
            media_path=_asb_key(fname), srt_source=source, model_size="-",
            duration_secs=segs[-1]["end"], transcript_json=json.dumps(segs),
            language=_lang(), tok_version=nlp.TOK_VERSION)


def _asb_is_capture(note) -> bool:
    """A LinguaMiner note from asbplayer with no word chosen: it's the "this
    line" key, not a card."""
    if not (isinstance(note, dict)
            and note.get("modelName") in (config.NOTE_TYPE, config.NOTE_TYPE_LEGACY)
            and isinstance(note.get("fields"), dict)):
        return False
    f = note["fields"]
    return bool(ankiproxy.plain(f.get("Frase"))
                and not ankiproxy.plain(f.get("Paraula"))
                and not ankiproxy.highlighted(f.get("Frase")))


def _asb_asker(frase: str) -> dict | None:
    """The session waiting for this line, if the extension read its subtitles
    itself: asbplayer knows that episode by another name (its file's)."""
    for sid in list(_ASB_QUIET):
        s = db.get_session(CON, sid)
        if s and _streaming_site(s) and any(
                x["text"] and (x["text"] in frase or frase in x["text"])
                for x in json.loads(s["transcript_json"])):
            return s
    return None


def _asb_late(frase: str) -> dict | None:
    """The session that asked for this line and stopped waiting for it."""
    for sid, text in list(_ASB_LATE.items()):
        if frase and _asb_words(text) == _asb_words(frase):
            _ASB_LATE.pop(sid, None)
            return db.get_session(CON, sid)
    return None


def _asb_capture(note: dict) -> dict:
    """The line playing on Netflix, with its audio and image, into the episode's
    session; the interface jumps to it to choose the word."""
    global _ASB_N
    f = note["fields"]
    frase = ankiproxy.plain(f.get("Frase"))
    frase = subs.strip_annotations(frase) or frase      # as in _asb_cues_to_segs
    name, ts = _asb_source(ankiproxy.plain(f.get("Font")))
    late = _asb_late(frase)
    if late:
        segs = json.loads(late["transcript_json"])
        idx = _asb_locate(segs, ts, frase)
        if idx is not None and segs[idx].get("audio_file"):     # recorded meanwhile
            return {"result": "→ LinguaMiner", "error": None}
    audio = _asb_save_media(note.get("audio"), "mp3")
    image = _asb_save_media(note.get("picture"), "jpeg")
    picture = _note_picture(note) if image else b""
    asker = late or (_asb_asker(frase) if frase else None)
    if asker is None and _asb_find(name) is None and asbws.HUB.connected:
        try:
            _asb_open(name)              # the whole episode, if asbplayer is connected
        except Exception as e:                          # noqa: BLE001
            _log.info("asbplayer: sin el episodio entero (%s); solo la línea", e)
    from .transcribe import tokens_for_existing
    with _ASB_LOCK:
        s = db.get_session(CON, asker["id"]) if asker else _asb_find(name)
        if s is None:
            sid = db.create_session(
                CON, title=_asb_title(name), source_type="asbplayer",
                media_path=_asb_key(name), srt_source="asbplayer-lines",
                model_size="-", duration_secs=0.0, transcript_json="[]",
                language=_lang())
            s = db.get_session(CON, sid)
        segs = json.loads(s["transcript_json"])
        idx = _asb_locate(segs, ts, frase)
        if idx is None:
            start = ts if ts is not None else (segs[-1]["end"] + 1 if segs else 0.0)
            seg = tokens_for_existing([{"start": start, "end": start + 2.0,
                                        "text": frase}])[0]
            segs.append(seg)
            segs.sort(key=lambda x: x["start"])
            for i, x in enumerate(segs):
                x["para"] = i
            idx = segs.index(seg)
        if audio:
            segs[idx]["audio_file"] = audio
        if image:
            segs[idx]["image_file"] = image
        db.update_transcript(CON, s["id"], json.dumps(segs), "-", s["srt_source"],
                             nlp.TOK_VERSION)
        _thumb_mark(s["id"], "asbplayer").unlink(missing_ok=True)
        quiet = late is not None or s["id"] in _ASB_QUIET
        warn = _nf_image_seen(picture, quiet) if picture else None
        _ASB_N += 1
        lang = _asb_track_lang(name)
        _ASB_EVENTS.append({"n": _ASB_N, "session_id": s["id"], "segment_index": idx,
                            "title": s["title"],
                            "track_lang": lang if lang and lang != _lang() else "",
                            "quiet": quiet, "image_warning": warn})
        del _ASB_EVENTS[:-50]
    with _ASB_COND:
        _ASB_COND.notify_all()           # /api/asbplayer/capture waits for this
    # asbplayer shows this as the exported card's name
    return {"result": "→ LinguaMiner", "error": None}


def _asb_capture_timeout(seg: dict) -> float:
    """How long asbplayer may take to record a line: the whole line (it plays it
    to record it) plus margin for the image and sending."""
    return min(30.0, max(0.0, seg["end"] - seg["start"]) + 12.0)


def _asb_tab(s: dict) -> dict | None:
    """The tab where that session is being watched. None: none has those
    subtitles and the command goes without a target, to whichever asbplayer
    chooses. Not so with Disney+ involved: it would move or record the other
    site."""
    if _streaming_site(s):                            # the extension read them itself
        m = _asb_media(None, _streaming_site(s), s["title"])
        if m is None:
            raise asbws.AsbError("no-media")
        return m
    m = _asb_media(s["media_path"].split(":", 1)[1] if ":" in s["media_path"] else None)
    if m is None and (s.get("srt_source") == "asbplayer-disney" or _asb_media(None, "disney")):
        raise asbws.AsbError("no-media")
    return m


def _asb_wait_seek(m: dict | None, target: dict, seg: dict) -> bool:
    """Get the video to the line. Netflix seeks right away; Disney+ can take up
    to 10 s, so the clock is checked (asbplayer 1.25+). False: it didn't
    arrive, and recording would give another sentence's audio."""
    import time
    if _asb_site(m) != "disney":
        time.sleep(0.6)
        return True
    start = seg["start"]
    last = min(start + 2, max(seg["end"], start + 0.5))     # further than that is the next one
    deadline, at, silent = time.monotonic() + 10, None, 0
    while time.monotonic() < deadline:
        try:
            now = (asbws.HUB.call("get-playback-state", target, timeout=2) or {}).get("playbackState")
        except asbws.NotConnected:
            raise
        except asbws.NoAnswer:
            silent += 1
            if at is None and silent == 2:   # never answers: it's one without a clock
                return True
            continue
        except asbws.AsbError:               # an older one: doesn't know the question
            time.sleep(2.0)
            return True
        ms = (now or {}).get("currentTimeMs")
        if isinstance(ms, (int, float)):
            at = ms / 1000
            if start - 0.02 <= at <= last:
                time.sleep(max(0.0, min(0.3, (seg["end"] - at) / 2)))
                return True
        time.sleep(0.2)
    return at is not None and start - 0.3 <= at < start     # fell short by next to nothing


def _asb_goto(m: dict | None, seg: dict) -> dict:
    """The video, on that line and ready to record it. Returns the target of the
    following commands."""
    target = {"mediaId": m["id"]} if m else {}
    asbws.HUB.call("seek-timestamp", {"timestamp": seg["start"] + 0.05, **target})
    if not _asb_wait_seek(m, target, seg):
        raise asbws.AsbError("no-arrival")
    return target


def _asb_err(e: Exception):
    if str(e) in ("no-media", "no-subtitles"):
        return _err("err.asb_no_media", "asbplayer no tiene un vídeo con subtítulos", 404)
    if str(e) == "no-arrival":
        return _err("err.asb_slow", "el vídeo no llegó a la frase a tiempo", 504)
    return _err("err.asb_offline", f"asbplayer: {e}", 502)


def _asb_wait_capture(sid: str, n0: int, timeout: float) -> dict | None:
    """The first capture event of that session after n0, or None."""
    import time
    deadline = time.monotonic() + timeout
    with _ASB_COND:
        while True:
            ev = next((e for e in _ASB_EVENTS
                       if e["n"] > n0 and e["session_id"] == sid), None)
            left = deadline - time.monotonic()
            if ev is not None or left <= 0:
                return ev
            _ASB_COND.wait(left)


def _asb_record(s: dict, idx: int, note_id: int, frase: str):
    """The line on Netflix → asbplayer records audio and image and adds them to
    the note LinguaMiner already created (postMineAction 2 = update that
    note)."""
    # let the video arrive before mining "the current one"
    target = _asb_goto(_asb_tab(s), json.loads(s["transcript_json"])[idx])
    r = asbws.HUB.call("mine-subtitle", {"postMineAction": 2, "noteId": note_id,
                                         "fields": {"Frase": ankiproxy.esc(frase)},
                                         **target}, timeout=8) or {}
    if not r.get("published"):
        raise asbws.AsbError("not-published")


def _asb_after_card(session_id: str, idx: int, cid: str, has_audio: bool,
                    frase: str) -> str:
    """After creating the card of a Netflix session: "captured" (it already has
    the key's audio), "requested" (asbplayer is recording it), "pending" (Anki
    closed: there is no note to add it to) or "offline"."""
    s = db.get_session(CON, session_id)
    if not s or s.get("source_type") != "asbplayer":
        return ""
    if has_audio:
        return "captured"
    if idx < 0:
        return "gone"             # the line is gone: card without audio or image
    if not 0 <= idx < len(json.loads(s["transcript_json"] or "[]")):
        return "offline"          # the line is gone: nothing to record
    note_id = db.card_note_id(CON, cid)
    if not note_id:
        return "pending"
    if not asbws.HUB.connected:
        return "offline"
    try:
        _asb_record(s, idx, note_id, frase)
        return "requested"
    except Exception as e:                              # noqa: BLE001
        _log.warning("asbplayer: grabar la línea %s: %s", idx, e)
        return "offline"


@app.websocket("/ws")
async def asbplayer_ws(ws: WebSocket):
    """asbplayer connects here ("Enable WebSocket client"). Only from this
    computer and from an extension: an ordinary website can't pass itself off
    as asbplayer."""
    host = ws.client.host if ws.client else ""
    if (not ankiproxy.origin_allowed(ws.headers.get("origin"))
            or not (config.TRUST_ALL_CLIENTS or host in ("127.0.0.1", "::1", "testclient"))
            or not _host_allowed(ws)):
        await ws.close(code=1008)
        return
    await asbws.HUB.serve(ws)


def _asb_note_type() -> str:
    """The note type to choose in asbplayer: the one your Anki already uses
    (CatalaMiner on old installs), or LinguaMiner if Anki is closed."""
    up = anki.find_port(_settings().get("anki_port"))[0] is not None
    return _guarded(anki.model_in_use, default=config.NOTE_TYPE) if up else config.NOTE_TYPE


@app.get("/api/asbplayer/settings-file")
def asb_settings_file(request: Request):
    """Gives "Settings for asbplayer": a file to import into asbplayer
    (Ajustes → Otros → «Importar Ajustes») with everything it needs."""
    from . import asbsettings
    body = asbsettings.settings(request.url.port or 8977, _asb_note_type(), _picture_width())
    return JSONResponse(body, headers={
        "Content-Disposition": "attachment; filename=linguaminer-asbplayer.json"})


def _asb_bound_media() -> list[dict]:
    """The videos asbplayer has open, with subtitles loaded."""
    try:
        res = asbws.HUB.call("get-bound-media", timeout=3) or {}
    except asbws.AsbError:
        res = {}
    return [{"id": m.get("id"), "title": m.get("title") or "",
             "active": bool(m.get("active")), "site": _asb_site(m),
             "subtitles": [t.get("fileName") or "" for t in m.get("loadedSubtitles") or []]}
            for m in res.get("media") or []]


def _nf_offer(media: list[dict]) -> dict | None:
    """The episode the «Streaming» page offers to open here, or None.

    Only what /api/asbplayer/open opens with that name: a tab with the
    subtitles already loaded, whatever the site. The sites where the extension
    already puts its overlay are excluded, and the tutorial asbplayer opens
    when installed. With several, the tab you are looking at."""
    with _NF_LOCK:
        layer = set(_NF_STATE["layer"])
    ready = [(m, name) for m in media
             if (name := next(filter(None, m["subtitles"]), ""))
             and m["site"] not in layer
             and not m["title"].casefold().startswith("asbplayer - ")]
    if not ready:
        return None
    m, name = min(ready, key=lambda x: not x[0]["active"])
    return {"name": name, "title": _asb_title(name, m["site"])}


@app.get("/api/asbplayer/status")
def asb_status():
    if not asbws.HUB.connected:
        return {"connected": False, "media": []}
    return {"connected": True, "media": _asb_bound_media()}


@app.get("/api/netflix/guide")
def netflix_guide(request: Request):
    """What the «Streaming» guide (🍿) ticks off by itself, step by step, while it
    is open. Except for the extension, "since the app was opened": the rest of the
    state lives in memory."""
    asb = asbws.HUB.connected
    port = request.url.port or 8977
    code = _lang()
    with _NF_LOCK:
        image = dict(_NF_STATE["image"]) if _NF_STATE["image"] else None
        notes = _NF_STATE["note_seen"] > 0
        sites = sorted(_NF_STATE["sites"])
    media = _asb_bound_media() if asb else []
    return {
        "asb": asb,
        "subs": any(m["subtitles"] for m in media),
        "offer": _nf_offer(media),
        "ext": _ext_known(),
        "here": _is_local_client(request),   # from the phone there is nothing to install
        "sites": sites,                  # on which ones the overlay has appeared
        "notes": notes,
        "image": image,
        "big_image": bool(image and image["width"] > BIG_IMAGE_WIDTH),
        "episodes": db.count_sessions(CON, "asbplayer"),
        "language": {"code": code,
                     "name": languages.PROFILES.get(code, {}).get("name", code)},
        "ws_url": f"ws://127.0.0.1:{port}/ws",
        "anki_url": f"http://127.0.0.1:{port}/ankiconnect",
        "note_type": _asb_note_type(),
        "ext_store_url": config.EXTENSION_STORE_URL,     # "" until there is a listing
        "ext_dir": str(config.EXTENSION_DIR) if _is_local_client(request) else "",
    }


@app.post("/api/netflix/reveal-extension")
def netflix_reveal_extension():
    """Opens the extension's folder in Finder / Explorer, to load it in
    chrome://extensions → «Cargar descomprimida». Only from the computer
    itself (_ADMIN_POSTS), and never a path sent by the client."""
    folder = config.EXTENSION_DIR
    if not folder.is_dir():
        return _err("err.no_extension", "no encuentro la carpeta de la extensión", 404)
    # the folder, highlighted: opened from inside, its files were visible, and
    # what has to be chosen in Chrome is the folder itself. On Windows it goes
    # in a single string: explorer doesn't understand «"/select,C:\\…"» in
    # quotes, which is what subprocess would write if the path has spaces.
    cmd = {"darwin": ["open", "-R", str(folder)],
           "win32": f'explorer /select,"{folder}"'}.get(sys.platform, ["xdg-open", str(folder.parent)])
    try:
        subprocess.Popen(cmd)
    except OSError as e:
        return _err("err.open_folder", f"no pude abrir la carpeta: {e}", 500, (str(folder),))
    return {"ok": True, "path": str(folder)}


STREAMING_NAMES = {"netflix": "Netflix", "disney": "Disney+", "web": "Video"}
STREAMING_URLS = {"netflix": "https://www.netflix.com/browse",
                  "disney": "https://www.disneyplus.com/"}


MAC_CHROMES = ("Google Chrome", "Brave Browser", "Microsoft Edge", "Chromium")


def _chrome_commands() -> list[list[str]]:
    """How to open an address in Chrome or, if it isn't there, in another browser
    of its family: the default one may be Safari, and it has no extensions."""
    if sys.platform == "darwin":
        return [["open", "-a", name] for name in MAC_CHROMES]
    if sys.platform == "win32":
        roots = [Path(r) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")
                 if (r := os.environ.get(k))]
        return [[str(root / exe)] for exe in
                ("Google/Chrome/Application/chrome.exe",
                 "BraveSoftware/Brave-Browser/Application/brave.exe",
                 "Microsoft/Edge/Application/msedge.exe")
                for root in roots if (root / exe).is_file()]
    return [[found] for name in
            ("google-chrome", "google-chrome-stable", "brave-browser", "chromium",
             "chromium-browser", "microsoft-edge") if (found := shutil.which(name))]


def _in_chrome(url: str) -> bool:
    for cmd in _chrome_commands():
        try:
            if sys.platform == "darwin":       # `open` fails if the app isn't there
                if subprocess.run([*cmd, url], capture_output=True, timeout=15).returncode:
                    continue
            else:
                subprocess.Popen([*cmd, url])
            return True
        except (OSError, subprocess.TimeoutExpired):
            continue
    return False


def _open_in_chrome(url: str):
    return {"ok": True} if _in_chrome(url) else _err(
        "err.no_chrome", f"no encuentro Chrome; abre {url} en él", 404, (url,))


def _streaming_site(s: dict) -> str:
    """The site of an episode the extension has over its video, "" for any other
    session. By its key: srt_source says where its lines came from."""
    site = (s.get("media_path") or "").partition(":")[0]
    return site if s.get("source_type") == "asbplayer" and site in STREAMING_NAMES else ""


def _episode_url(s: dict, start: float | None = None) -> str:
    """The address of a session's episode, on Netflix at that second (for the others no
    way to say it is known; without one, where the site left it). "" if the session isn't
    an episode the extension read."""
    episode = s["media_path"].partition(":")[2]
    at = "" if start is None else f"?t={int(start)}"
    return {"netflix": f"https://www.netflix.com/watch/{episode}{at}",
            "disney": f"https://www.disneyplus.com/play/{episode}",
            "web": s["film_page"] or s["page_url"]}.get(_streaming_site(s), "")


class StreamingReq(BaseModel):
    site: str = "netflix"
    card: str = ""                       # to the line of this card
    session: str = ""                    # or to the film of this session,
    line: int | None = None              # at this line


@app.post("/api/netflix/open")
def netflix_open(req: StreamingReq | None = None):
    """The "Open Netflix" and "Open Disney+" buttons, in Chrome. Only from the
    computer itself (_ADMIN_POSTS), and the client sends a name from the list, the
    card whose line it wants to go back to, or the session of a film, not an address."""
    url = STREAMING_URLS.get(req.site if req else "netflix")
    if req and req.card:
        c = db.get_card(CON, req.card)
        start = _line_start(c) if c else None
        url = None if start is None else _episode_url(
            db.get_session(CON, c["session_id"]), start)
    elif req and req.session:
        s = db.get_session(CON, req.session)
        at = _said_at(s, json.loads(s["transcript_json"]), req.line) if s else None
        url = _episode_url(s, at) if s else None
    return _open_in_chrome(url) if url else _err("err.no_page", "esa página no existe", 404)


class ChromeReq(BaseModel):
    what: str
    name: str | None = None              # which of the sites to watch


@app.post("/api/chrome/open")
def chrome_open(req: ChromeReq):
    """The Chrome Web Store listings and the sites to watch of the active language: an
    ordinary link opens the default browser, and the extension isn't in Safari. The
    client sends a name from a list, never an address."""
    if req.what == "source":
        url = next((s["url"] for s in languages.profile().get("sources") or []
                    if s["name"] == req.name), None)
    else:
        url = {"asbplayer": config.ASBPLAYER_STORE_URL,
               "extension": config.EXTENSION_STORE_URL}.get(req.what)
    if not url:
        return _err("err.no_page", "esa página no existe", 404)
    return _open_in_chrome(url)


class AsbOpenReq(BaseModel):
    name: str | None = None
    site: str | None = None              # the overlay: "netflix" or "disney", only that site
    title: str | None = None             # the episode being watched, as a hint


@app.post("/api/asbplayer/open")
def asb_open(req: AsbOpenReq):
    if req.site in _EMBED_SITES:         # the overlay is on that site, even if still waiting
        with _NF_LOCK:
            _NF_STATE["layer"].add(req.site)
    if not asbws.HUB.connected:
        return _err("err.asb_offline", "asbplayer no está conectado", 409)
    try:
        sid = _asb_open(req.name, req.site, req.title)
        if req.site in _EMBED_SITES:
            _nf_ext_seen(req.site)               # the guide: the extension works
        return {"session_id": sid}
    except asbws.AsbError as e:
        return _asb_err(e)


class AsbSeekReq(BaseModel):
    session_id: str
    segment_index: int


@app.post("/api/asbplayer/seek")
def asb_seek(req: AsbSeekReq):
    s = db.get_session(CON, req.session_id)
    if not s or s.get("source_type") != "asbplayer":
        return JSONResponse({"error": "not found"}, status_code=404)
    segs = json.loads(s["transcript_json"])
    if not 0 <= req.segment_index < len(segs):
        return _err("err.bad_segment", "línea fuera de rango", 400, (len(segs) - 1,))
    if not asbws.HUB.connected:
        return _err("err.asb_offline", "asbplayer no está conectado", 409)
    try:
        m = _asb_tab(s)
        asbws.HUB.call("seek-timestamp", {"timestamp": segs[req.segment_index]["start"],
                                          **({"mediaId": m["id"]} if m else {})})
    except asbws.AsbError as e:
        return _asb_err(e)
    return {"ok": True}


class AsbCaptureReq(BaseModel):
    session_id: str
    segment_index: int


@app.post("/api/asbplayer/capture")
def asb_capture_line(req: AsbCaptureReq):
    """The overlay on Netflix is about to create a card for this line: have
    asbplayer record it FIRST (export without a word, postMineAction 3). The
    export comes back through /ankiconnect, _asb_capture saves the audio and
    image in the segment, and here they are returned. That way the card comes
    out as in any other player, and the editor shows them before sending."""
    s = db.get_session(CON, req.session_id)
    if not s or s.get("source_type") != "asbplayer":
        return JSONResponse({"error": "not found"}, status_code=404)
    segs = json.loads(s["transcript_json"])
    if not 0 <= req.segment_index < len(segs):
        return _err("err.bad_segment", "línea fuera de rango", 400, (len(segs) - 1,))
    if not asbws.HUB.connected:
        return _err("err.asb_offline", "asbplayer no está conectado", 409)
    seg, sid = segs[req.segment_index], s["id"]
    with _ASB_COND:
        n0 = _ASB_N
        _ASB_QUIET.add(sid)
        _ASB_LATE.pop(sid, None)
    try:
        target = _asb_goto(_asb_tab(s), seg)      # before mining "the current one"
        r = asbws.HUB.call("mine-subtitle", {"postMineAction": 3,
                                             "fields": {"Frase": ankiproxy.esc(seg["text"])},
                                             **target}, timeout=8) or {}
        if not r.get("published"):
            return _err("err.asb_offline", "asbplayer no grabó la línea", 502)
        ev = _asb_wait_capture(sid, n0, _asb_capture_timeout(seg))
    except asbws.AsbError as e:
        return _asb_err(e)
    finally:
        with _ASB_COND:
            _ASB_QUIET.discard(sid)
    if ev is None:
        _ASB_LATE[sid] = seg["text"]
        return _err("err.asb_capture_timeout",
                    "asbplayer no devolvió la grabación a tiempo", 504)
    got = json.loads(db.get_session(CON, sid)["transcript_json"])[ev["segment_index"]]
    return {"segment_index": ev["segment_index"],
            "audio_file": got.get("audio_file", ""),
            "image_file": got.get("image_file", ""),
            "image_warning": ev.get("image_warning")}


@app.get("/api/asbplayer/events")
def asb_events(after: int = -1):
    """Lines captured with the key. after=-1: only the current counter (the
    interface starts listening from there)."""
    n = _ASB_N
    # a large image the overlay didn't ask for (asbplayer dialog, Ctrl+Shift+Z):
    # the LinguaMiner window gives the warning, once
    warn = _nf_take_warning()
    link = _link_waiting()                # from the overlay: "Open it in LinguaMiner"
    if after < 0:
        return {"last": n, "events": [], "connected": asbws.HUB.connected,
                "image_warning": warn, "link": link}
    if after > n:                         # the server was restarted
        after = 0
    return {"last": n, "events": [e for e in list(_ASB_EVENTS) if e["n"] > after],
            "connected": asbws.HUB.connected, "image_warning": warn, "link": link}


# ---------- streaming with the extension alone ----------
# Without asbplayer: the extension reads the episode's subtitles in its page and
# records the line of the card. The session is of the same kind (source_type
# "asbplayer", from when there was no other way): everything that comes after,
# the cards, the library, the statistics, doesn't care who brought it.

_SITE = Literal["netflix", "disney", "web"]      # web: any other page
_EPISODE = r"^[\w-]{1,80}$"


class StreamingOpenReq(BaseModel):
    site: _SITE
    episode: str = Field(pattern=_EPISODE)
    title: str = Field("", max_length=300)
    page: str = Field("", max_length=4000)       # web: the address of the video's page
    lang: str = Field(max_length=20)
    format: Literal["vtt", "ttml", "file"]       # file: a .srt or .vtt as it is, in base64
    text: str = Field(max_length=7_000_000)
    own: bool = False                            # a file of the person's, not the page's
    chosen: bool = False                         # the page's, asked for instead of the ones there
    partial: bool = False                        # only the lines seen so far
    duration: float = Field(0, ge=0, le=1_000_000)


def _streaming_session(site: str, episode: str, title: str, page: str, duration: float) -> str:
    """The session of an episode; without one, a new one without lines yet.
    Call it with _ASB_LOCK."""
    s = db.find_session_by_media(CON, f"{site}:{episode}", "asbplayer", _lang())
    if s:
        return s["id"]
    page = page if site == "web" and stream.web_host(page) else ""
    return db.create_session(
        CON, title=" ".join(title.split()) or stream.web_host(page) or STREAMING_NAMES[site],
        source_type="asbplayer", media_path=f"{site}:{episode}", srt_source="none", model_size="-",
        duration_secs=duration, transcript_json="[]", page_url=page, language=_lang(),
        tok_version=nlp.TOK_VERSION)


# Addresses the page of a film has already asked for: what the app can listen to when
# there are no subtitles. Only here, never in the database or the log: they can carry
# the person's session on that site.
# With them, the browser's own name: some only answer to the one that asked first.
_WEB_MEDIA: dict[str, tuple[list[str], str]] = {}


def web_media(sid: str) -> list[str]:
    return list(_WEB_MEDIA.get(sid, ([], ""))[0])


def _web_agent(sid: str) -> str:
    return _WEB_MEDIA.get(sid, ([], ""))[1] or stream._BROWSER_UA


class StreamingFilmReq(BaseModel):
    episode: str = Field(pattern=_EPISODE)
    title: str = Field("", max_length=300)
    page: str = Field("", max_length=4000)
    duration: float = Field(ge=0, le=1_000_000)
    media: list[Annotated[str, Field(max_length=8000)]] = Field([], max_length=12)


@app.post("/api/streaming/film")
def streaming_film(req: StreamingFilmReq, request: Request):
    """A video of any other page, without subtitles: its session, still without lines.
    Only when the person asks for something with it, not for having looked at it."""
    with _ASB_LOCK:
        sid = _streaming_session("web", req.episode, req.title, req.page, req.duration)
    while len(_WEB_MEDIA) >= 20:
        del _WEB_MEDIA[next(iter(_WEB_MEDIA))]
    _WEB_MEDIA[sid] = ([u for u in req.media if stream.web_host(u)], request.headers.get("user-agent", ""))
    return {"session_id": sid}


def _add_lines(old: list, new: list) -> list:
    """The lines there were and, of the new ones, those that fall where there was none:
    the same line seen again comes a few tenths before or after."""
    def there(x):
        return any(min(x["end"], o["end"]) - max(x["start"], o["start"])
                   > min(x["end"] - x["start"], o["end"] - o["start"]) / 2 for o in old)
    return sorted(old + [x for x in new if not there(x)], key=lambda x: x["start"])


@app.post("/api/streaming/open")
def streaming_open(req: StreamingOpenReq):
    """The episode the overlay is on, with the subtitle file the extension read:
    creates its session, or updates it keeping what was already recorded."""
    if req.lang != _lang():
        return _err("err.subs_lang", "esos subtítulos son de otro idioma", 409)
    text = req.text
    if req.format == "file":
        import base64
        try:
            text = subs.read_text(base64.b64decode(text), req.lang)
        except ValueError:
            text = ""
    cues = (subs.parse_ttml if req.format == "ttml" else subs.parse_subtitles)(text)
    if not cues:
        return _err("err.no_subs", "ese archivo no tiene subtítulos", 422)
    from .transcribe import tokens_for_existing
    segs = tokens_for_existing(cues)
    with _ASB_LOCK:
        sid = _streaming_session(req.site, req.episode, req.title, req.page, req.duration or segs[-1]["end"])
        s = db.get_session(CON, sid)
        old = json.loads(s["transcript_json"])
        if not (req.own or req.chosen) and _own_lines(s):
            return {"session_id": sid}   # the page answered later: the person's stay
        if req.partial:
            segs = _add_lines([] if _own_lines(s) else old, segs)
        else:
            _asb_merge_media(old, segs)
        for i, seg in enumerate(segs):
            seg["para"] = i              # one line, one paragraph: they're subtitles
        with db.LOCK:                    # a transcription under way sees it before saving
            if jobs.running_with_label(f"transcribe:{sid}"):
                _TR_STOP.add(sid)
            db.keep_whisper(CON, sid)
            db.update_transcript(CON, sid, json.dumps(segs), "-", "srt" if req.own else req.site, nlp.TOK_VERSION)
            _sync_follows(sid, old, segs)
    with _NF_LOCK:
        _NF_STATE["layer"].add(req.site)
    _nf_ext_seen(req.site)               # the guide: the extension works
    return {"session_id": sid}


class StreamingTitleReq(BaseModel):
    site: _SITE
    episode: str = Field(pattern=_EPISODE)
    title: str = Field(max_length=300)


@app.post("/api/streaming/title")
def streaming_title(req: StreamingTitleReq):
    """The episode's title, when it arrives after its subtitles."""
    title = " ".join(req.title.split())
    s = db.find_session_by_media(CON, f"{req.site}:{req.episode}", "asbplayer", _lang())
    if s and title and title != STREAMING_NAMES[req.site]:
        db.set_title(CON, s["id"], title)
    return {"ok": True}


def _unfinished(s) -> str:
    cov = json.loads(s["whisper_done"] or "[]") if s["srt_source"] == "whisper" else []
    left = cov and s["duration_secs"] and progressive.gap_at(cov, 0.0, s["duration_secs"])
    return s["model_size"] if left else ""


def _own_lines(s) -> bool:
    return s["srt_source"] in ("srt", "whisper") and s["transcript_json"] != "[]"


@app.get("/api/streaming/session")
def streaming_session(site: _SITE, episode: str = Query(pattern=_EPISODE)):
    """The session an episode already has. own: its lines didn't come from the page
    (a file of the person's, or transcribed), so they are not to be found there.
    unfinished: the model it was being transcribed with, if it was left halfway.
    label: the language the page says its lines are in, if it is wrong."""
    s = db.find_session_by_media(CON, f"{site}:{episode}", "asbplayer", _lang())
    label = s["lang_label"] if s and not _own_lines(s) else ""
    return {"session_id": s["id"] if s else None,
            "own": bool(s and _own_lines(s)),
            "unfinished": _unfinished(s) if s else "", **({"label": label} if label else {})}


@app.post("/api/extension/hello")
def extension_hello(request: Request):
    """The extension is installed (background.js). Until it opened over a video, the app
    said that it was missing."""
    origin = request.headers.get("origin")
    if not tickets.from_extension(origin):
        return _err("err.cross_site", "petición de otra web rechazada", 403)
    _nf_ext_seen()
    return JSONResponse({"ok": True}, headers=ankiproxy.cors_headers(origin))


class TicketReq(BaseModel):
    origins: list[str]


@app.options("/api/streaming/ticket")
def streaming_ticket_preflight(request: Request):
    origin = request.headers.get("origin")
    if not tickets.from_extension(origin):
        return _err("err.cross_site", "petición de otra web rechazada", 403)
    return Response(status_code=204, headers=ankiproxy.cors_headers(origin))


@app.post("/api/streaming/ticket")
def streaming_ticket(req: TicketReq, request: Request):
    """The extension is about to put the overlay on a page (see tickets.py)."""
    origin = request.headers.get("origin")
    if not tickets.from_extension(origin):
        return _err("err.cross_site", "petición de otra web rechazada", 403)
    good = tickets.good_origins(req.origins)
    return JSONResponse({"ticket": tickets.issue(req.origins)} if good else {"error": "bad origin"},
                        status_code=200 if good else 422, headers=ankiproxy.cors_headers(origin))


# «Open it in LinguaMiner», on a video without subtitles: its address waits here for
# the app's own window, which opens it like any pasted link.
_LINKS: dict[str, dict] = {}         # one at most
_LINK_SECS = 60


def _link_waiting() -> str | None:
    """The one the app's window has to take. A new tab brings its own number."""
    return next((k for k, v in list(_LINKS.items())
                 if v["window"] and time.time() - v["at"] < _LINK_SECS), None)


class LinkReq(BaseModel):
    url: str = Field(max_length=4000)


@app.post("/api/streaming/link")
def streaming_link(req: LinkReq):
    url = req.url.strip()
    if not stream.web_host(url):
        return _err("err.bad_url", "la URL debe empezar por http(s)://")
    # it comes from a page, not from the person
    if not stream.is_public(url):
        return _err("err.local_link", "ese enlace es de tu propia red")
    window = instance.show_window()
    lid = uuid.uuid4().hex
    _LINKS.clear()
    _LINKS[lid] = {"url": url, "at": time.time(), "window": window == "shown"}
    return {"id": lid, "window": window}


class LinkTakeReq(BaseModel):
    id: str


@app.post("/api/streaming/link/take")
def streaming_link_take(req: LinkTakeReq):
    """Only once: some sites stop answering if they are asked often."""
    got = _LINKS.pop(req.id, None)
    if not got or time.time() - got["at"] >= _LINK_SECS:
        return JSONResponse({"error": "not found"}, status_code=404)
    return {"url": got["url"]}


@app.post("/api/streaming/clip")
def streaming_clip(session_id: str = Form(), segment_index: int = Form(),
                   seg_start: float = Form(), start: float = Form(0.0, ge=0),
                   end: float = Form(0.0, le=_CLIP_MAX),
                   audio: UploadFile | None = File(None), image: UploadFile | None = File(None)):
    """What the extension recorded of a line: the sound (webm; the line goes from
    `start` to `end`) and the image (animated WebP). They stay in the line, as when
    asbplayer records it, and the card takes them from there."""
    s = db.get_session(CON, session_id)
    if not s or s.get("source_type") != "asbplayer":
        return JSONResponse({"error": "not found"}, status_code=404)
    idx = _resolve_index(s, segment_index, seg_start)
    bad = _bad_index(s, idx, seg_start)
    if bad:
        return bad
    picture = image.file.read() if image else b""
    if (not audio and not picture) or (audio and end <= start) or (
            picture and not (picture[:4] == b"RIFF" and picture[8:12] == b"WEBP")):
        return _err("err.clip", "la grabación no llegó bien", 400)
    audio_name = image_name = ""
    if audio:
        audio_name = f"asb-{uuid.uuid4().hex[:12]}.mp3"
        raw = config.MEDIA_DIR / f"{audio_name}.webm"
        try:
            with raw.open("wb") as f:
                shutil.copyfileobj(audio.file, f)
            media.cut_recording(str(raw), start, end, str(config.MEDIA_DIR / audio_name))
        except (OSError, subprocess.SubprocessError) as e:
            _log.warning("grabación de la línea: %s", e)
            (config.MEDIA_DIR / audio_name).unlink(missing_ok=True)
            return _err("err.clip", "la grabación no llegó bien", 502)
        finally:
            raw.unlink(missing_ok=True)
    if picture:
        image_name = f"asb-{uuid.uuid4().hex[:12]}.webp"
        (config.MEDIA_DIR / image_name).write_bytes(picture)
    with _ASB_LOCK:
        segs = json.loads(db.get_session(CON, session_id)["transcript_json"])
        idx = _seg_index(segs, segment_index, seg_start)
        if idx < 0:
            return _bad_index(s, idx, seg_start)
        for key, name in (("audio_file", audio_name), ("image_file", image_name)):
            if name:
                segs[idx][key] = name
        db.update_transcript(CON, session_id, json.dumps(segs), "-", s["srt_source"],
                             nlp.TOK_VERSION)
    _thumb_mark(session_id, "asbplayer").unlink(missing_ok=True)
    return {"segment_index": idx, "audio_file": segs[idx].get("audio_file", ""),
            "image_file": segs[idx].get("image_file", ""), "image_warning": None}


# ---------- vocabulary (Language Reactor) ----------

@app.get("/api/vocab/ranks")
def vocab_ranks():
    return {"ranks": vocab.ranks()}


@app.get("/api/vocab/words")
def vocab_words():
    """The most frequent words, most to least: [lemma, how it's shown, status]."""
    status = db.word_statuses(CON, _lang())
    return {"language": _lang(), "words": [[w, shown, status.get(w, "")] for w, shown in vocab.words()]}


class BulkKnownReq(BaseModel):
    top_n: int
    skip: list[str] = []          # the ones you've said you don't know


@app.post("/api/words/bulk-known")
def words_bulk_known(req: BulkKnownReq):
    return vocab.bulk_known(CON, max(0, req.top_n), _lang(), req.skip)


class PageKnownReq(BaseModel):
    lemmas: list[str]
    undo: bool = False


@app.post("/api/words/page-known")
def words_page_known(req: PageKnownReq):
    """On turning the page, what was left untouched becomes known.

    It is LingQ's central mechanic, with two differences: it doesn't touch any
    status you set, and it returns the exact list of what changed. Without that
    list there is no undo, and without undo the count stops being trustworthy,
    which is the usual complaint about LingQ's counter.
    """
    actuales = db.word_statuses(CON, _lang())
    pedidas = dict.fromkeys(str(w).strip().lower() for w in req.lemmas[:20_000])
    if req.undo:                  # the one you changed later isn't ours
        hechas = [lm for lm in pedidas if lm and actuales.get(lm) == "known"]
    else:                         # one that already had your status stays as it is
        hechas = [lm for lm in pedidas if lm and lm not in actuales]
    db.set_word_statuses(CON, hechas, "unknown" if req.undo else "known", _lang())
    return {"marked": len(hechas), "lemmas": hechas}


@app.get("/api/anki/decks")
def anki_decks():
    """Available decks, to seed vocabulary from the ones you already study."""
    try:
        return {"decks": anki.deck_names()}
    except Exception:
        return {"decks": [], "error": "Anki no está abierto",
                "error_key": "err.anki_closed", "error_args": []}


class SeedReq(BaseModel):
    deck: str


@app.post("/api/words/seed-anki")
def words_seed_anki(req: SeedReq):
    if not req.deck or req.deck not in (anki.deck_names() or []):
        return _err("err.unknown_deck", "mazo desconocido")

    def work(jid):
        jobs.set_progress(jid, 0.2, "Leyendo el mazo…", key="seed.working")
        try:
            r = vocab.seed_from_anki(CON, req.deck, _lang())
        except Exception as e:          # Anki cerrado a mitad, mazo borrado…
            _log.warning("sembrado desde Anki falló: %s", e)
            raise jobs.JobError(
                "err.anki_stopped",
                "Anki dejó de responder; ábrelo e inténtalo de nuevo") from e
        jobs.set_progress(jid, 1.0, "Listo", key="job.done")
        return r

    return {"job_id": jobs.start(work, label="seed-anki")}


# ---------- progress export / import ----------

@app.get("/api/cards/counts")
def cards_counts():
    """How many cards each option would export, before downloading anything."""
    return {"pending": len(db.cards_for_export(CON, only_pending=True)),
            "all": len(db.cards_for_export(CON, only_pending=False))}


@app.get("/api/cards/export.apkg")
def cards_export_apkg(all: int = 0):
    """The cards in an .apkg: they import without AnkiConnect, also in AnkiDroid
    and AnkiMobile. By default, only those not yet in Anki."""
    import time

    from starlette.background import BackgroundTask

    from . import apkg
    cards = db.cards_for_export(CON, only_pending=not all)
    if not cards:
        return _err("err.no_cards", "no hay tarjetas para exportar", 404)
    tmp = Path(tempfile.mkdtemp())
    dest = tmp / f"linguaminer-{time.strftime('%Y-%m-%d')}.apkg"
    apkg.build(cards, _settings()["deck"], dest, _settings()["card_layout"],
               deck_for=lambda c: _deck_for(c.get("language")))
    return FileResponse(dest, media_type="application/octet-stream", filename=dest.name,
                        background=BackgroundTask(shutil.rmtree, tmp, True))


@app.get("/api/words/export")
def words_export():
    import time
    code = _lang()
    return JSONResponse(
        {"version": 1,
         "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "language": code,
         "statuses": db.word_statuses(CON, code)},
        headers={"Content-Disposition":
                 "attachment; filename=linguaminer-paraules.json"})


class SampleReq(BaseModel):
    title: str = ""               # in the interface language, which isn't known here


@app.post("/api/sessions/sample")
def create_sample(req: SampleReq | None = None):
    """Sample session, generated on the fly and already transcribed.

    A new user has to search for content and wait minutes for Whisper before
    seeing a card. This gives them the full loop in thirty seconds.
    """
    code = _lang()
    if not sample.available(code):
        return _err("err.no_sample", f"todavía no hay ejemplo para «{code}»",
                    args=(code,))
    r = sample.build_safe(code)
    if not r:
        return _err("err.sample_failed",
                    "no pude generar el ejemplo (¿falta la voz neural?)", 500)
    from .transcribe import tokens_for_existing
    sid = db.create_session(
        # without language the session is born tagged "ca" by default and the
        # library, which filters by language, never shows it
        CON, language=code,
        title=(req and req.title.strip()[:120]) or languages.PROFILES[code]["name"],
        source_type="local", media_path=r["path"], srt_source="sample",
        model_size="-", duration_secs=r["duration"],
        transcript_json=json.dumps(tokens_for_existing(r["segments"])),
        tok_version=nlp.TOK_VERSION)
    return {"session_id": sid}


@app.post("/api/words/import-list")
async def words_import_list(file: UploadFile = File(...)):
    """Seed vocabulary from another tool's export.

    Someone coming from Migaku, jpdb or LingQ already knows thousands of words;
    without this their first video comes out all red and the recommendation is
    no use to them. Accepts txt, csv, tsv and json; see app/wordlist.py for why
    it is a tolerant reader and not per-format support.
    """
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        return _err("err.file_too_big", "archivo demasiado grande (máx. 20 MB)")
    try:
        words = wordlist.parse(raw)
    except Exception as e:                            # noqa: BLE001
        return _err("err.read_failed", f"no pude leer el archivo: {e}",
                    args=(str(e),))
    if not words:
        return _err("err.no_words", "no encontré ninguna palabra en el archivo")
    return vocab.seed_words(CON, words, _lang())


class ImportReq(BaseModel):
    statuses: dict
    overwrite: bool = False
    language: str | None = None


@app.post("/api/words/import")
def words_import(req: ImportReq):
    code = _lang()
    if req.language is not None and req.language != code:
        source = languages.PROFILES.get(req.language, {}).get("name", req.language)
        target = languages.PROFILES[code]["name"]
        return _err("err.word_import_language",
                    f"Esta lista de palabras es de {source}, pero estás estudiando {target}. No se importó nada.",
                    args=(source, target))
    current = db.word_statuses(CON, code)
    imported = skipped = 0
    for lemma, st in req.statuses.items():
        lm = str(lemma).strip().lower()
        if not lm or st not in db.WORD_STATUSES:
            skipped += 1
            continue
        if not req.overwrite and lm in current:
            skipped += 1
            continue
        db.set_word_status(CON, lm, st, code)
        imported += 1
    return {"imported": imported, "skipped": skipped}


# ---------- enriched dictionary ----------

@app.get("/api/examples")
def get_examples(lemma: str, session_id: str = "", index: int = -1,
                 start: float | None = None):
    """Sentences from the user's own content where the lemma appears."""
    return {"examples": examples.find(CON, lemma, limit=4,
                                      exclude_sid=session_id,
                                      exclude_idx=index, exclude_start=start,
                                      language=_lang())}


@app.get("/api/tts")
def get_tts(text: str):
    return {"file": tts.speak(text)}


@app.get("/api/define")
def define(word: str):
    """Viccionari extract (online, optional). Best-effort: '' if it fails."""
    word = (word or "").strip()
    if not word or not _settings().get("online_enabled"):
        return {"text": ""}
    try:
        import requests
        r = requests.get(
            "https://ca.wiktionary.org/w/api.php",
            params={"action": "query", "prop": "extracts",
                    "explaintext": 1, "redirects": 1, "format": "json",
                    "titles": word},
            timeout=6, headers={"User-Agent": "LinguaMiner/0.7"})
        pages = r.json()["query"]["pages"]
        extract = next(iter(pages.values())).get("extract", "")
        # keep the Catalan section if it exists
        if "== Català ==" in extract:
            extract = extract.split("== Català ==", 1)[1]
            for stop in ("\n== ", "\n=="):
                if stop in extract:
                    extract = extract.split(stop, 1)[0]
                    break
        return {"text": extract.strip()[:800]}
    except Exception:
        return {"text": ""}


# ---------- update ----------

@app.get("/api/update/check")
def update_check():
    from . import update
    return update.check()


@app.get("/api/update/notice")
def update_notice(request: Request):
    """For the window and the sidebar. A guest on the network can't update, so isn't told."""
    if not _is_local_client(request) or not _settings()["update_notice"]:
        return {}
    from . import update
    return update.notice()


@app.post("/api/update/later")
def update_later():
    from . import update
    try:
        update.later()
    except OSError as e:
        return {"error": str(e)[:200]}
    return {"ok": True}


@app.post("/api/update/apply")
def update_apply():
    from . import update
    r = update.apply()
    if "error" not in r:
        r["installer"] = update.installer_hint()
    return r


# ---------- configuration ----------

def _settings_payload() -> dict:
    s = _settings()
    s["languages"] = [{"code": c, "name": p["name"],
                       "available": languages.available(c),
                       "ready": languages.available(c) and translate.there(c)}
                      for c, p in languages.PROFILES.items()]
    # Whisper models of the active language, so the UI selector doesn't offer
    # options of another language (e.g. the Catalan AINA model in German)
    prof = languages.profile()
    s["whisper_models"] = list(prof["whisper_models"].keys())
    s["default_whisper"] = prof["default_whisper"]
    # base languages available for the active study language
    s["bases"] = [{"code": b, "name": languages.BASE_NAMES.get(b, b)}
                  for b in languages.bases()]
    s["base_language_effective"] = languages.base_code()
    # recommended public sources for the active language (discover content without
    # having to know the URLs by heart)
    s["sources"] = list(prof.get("sources") or [])
    # the "try with an example" button only where there are validated sentences
    s["has_sample"] = sample.available(languages.active_code())
    s["opensubs"] = opensubs.enabled(languages.active_code())
    s["picture_width"] = _picture_width()        # for the extension, which records it
    return s


@app.get("/api/settings")
def get_settings():
    return _settings_payload()


class DeeplReq(BaseModel):
    key: str = ""


@app.get("/api/translator")
def translator_status():
    """Does the Mac translate? 'installed', 'supported' (languages missing) or ''."""
    return {"mac": apple_translate.status()}


@app.get("/api/deepl")
def deepl_status():
    return deepl.status()


@app.post("/api/deepl")
def deepl_save(req: DeeplReq):
    try:
        return deepl.save(req.key)
    except deepl.BadKey:
        return _err("err.deepl_key", "DeepL no reconoce esa clave")
    except deepl.Unreachable:
        return _err("err.deepl_net", "no se pudo hablar con DeepL; prueba en un rato", 502)


@app.post("/api/deepl/remove")
def deepl_remove():
    deepl.remove()
    return deepl.status()


class ExplainSetReq(BaseModel):
    provider: str = ""
    key: str = ""
    model: str = ""
    url: str = ""


@app.get("/api/explain")
def explain_status(request: Request):
    return explain.status() if _is_local_client(request) else {"set": False}


@app.post("/api/explain")
def explain_save(req: ExplainSetReq):
    try:
        return explain.save(req.provider, req.key, req.model, req.url)
    except explain.Trouble as e:
        return _explain_err(e)


@app.post("/api/explain/models")
def explain_models(req: ExplainSetReq):
    """The models an address has, to choose one."""
    try:
        return {"models": explain.models(req.url, req.key)}
    except explain.Trouble as e:
        return _explain_err(e)


@app.post("/api/explain/remove")
def explain_remove():
    explain.remove()
    return explain.status()


# expected type (and numeric range) of each setting; before, anything was
# accepted and ended up interpolated into the Anki query or the CSS
_SETTING_TYPES = {
    "deck": str, "anki_port": (int, type(None)), "language": str,
    "sub_scale": (int, float), "dual_default": bool, "autopause_default": bool,
    "dual_blur": bool,
    "speed_default": (int, float), "ipa_enabled": bool, "online_enabled": bool,
    "audio_trim": bool, "ui_lang": str, "keymap": dict, "card_sentences": int,
    "card_examples": int,
    "base_language": str, "rec_min_zipf": (int, float),
    "reader_mark_known": bool, "card_layout": str, "deck_by_lang": dict,
    "card_kind": str, "card_back": str, "card_picture": str, "explain_cards": bool,
    "language_chosen": bool, "update_notice": bool, "ext_notice": bool, "ext_seen": bool, "guide": str, "guide_where": str,
}
_SETTING_VALUES = {"guide": ("", "on", "done"), "guide_where": ("", "own", "netflix"),
                   "card_kind": anki.CARD_KINDS, "card_back": ("both", "definition"),
                   "card_picture": tuple(media.PICTURES)}
_SETTING_RANGES = {"sub_scale": (0.3, 3.0), "speed_default": (0.25, 3.0),
                   "anki_port": (1, 65535), "rec_min_zipf": (0, 7),
                   "card_sentences": (1, 3), "card_examples": (0, 3)}


@app.post("/api/settings")
def post_settings(body: dict):
    unknown = set(body) - set(_SETTING_TYPES)      # note_types has its own route
    if unknown:
        return JSONResponse({"error": f"claves desconocidas: {sorted(unknown)}"},
                            status_code=400)
    for k, v in body.items():
        want = _SETTING_TYPES[k]
        wants = want if isinstance(want, tuple) else (want,)
        # careful: bool is a subclass of int; a true where a number goes doesn't pass
        if (isinstance(v, bool) and bool not in wants) or not isinstance(v, wants):
            return JSONResponse({"error": f"tipo inválido para {k}"},
                                status_code=400)
        if k in _SETTING_VALUES and v not in _SETTING_VALUES[k]:
            return JSONResponse({"error": f"{k} no soportado"}, status_code=400)
        lo_hi = _SETTING_RANGES.get(k)
        if lo_hi and v is not None and not lo_hi[0] <= v <= lo_hi[1]:
            return JSONResponse({"error": f"{k} fuera de rango {lo_hi}"},
                                status_code=400)
    if "ui_lang" in body and body["ui_lang"] not in ("auto", "es", "ca", "en"):
        return JSONResponse({"error": "ui_lang no soportado"}, status_code=400)
    if "card_layout" in body and body["card_layout"] not in anki.CARD_LAYOUTS:
        return JSONResponse({"error": "card_layout no soportado"}, status_code=400)
    if ("base_language" in body and body["base_language"] != "auto"
            and body["base_language"] not in languages.BASE_NAMES):
        return _err("err.base_lang", "idioma base no soportado")
    if "language" in body and body["language"] not in languages.activable():
        return _err("err.lang_unavailable", "idioma no disponible todavía")
    if "keymap" in body:
        km = {**_settings()["keymap"], **body["keymap"]}
        keys = list(km.values())
        if (set(km) - set(DEFAULT_SETTINGS["keymap"])
                or any(not (isinstance(k, str) and len(k) == 1
                            and k.isalpha()) for k in keys)
                or len(keys) != len(set(keys))):
            return _err("err.bad_keys",
                        "atajos inválidos (letras a-z, sin repetir)")
    if "deck_by_lang" in body and not all(
            isinstance(k, str) and isinstance(v, str) for k, v in body["deck_by_lang"].items()):
        return JSONResponse({"error": "tipo inválido para deck_by_lang"}, status_code=400)
    with config.SETTINGS_LOCK:          # read, change and save, in one go
        before = _settings()
        old_lang = _lang()
        saved = config.read_settings()
        for k, v in body.items():
            if k == "keymap":
                saved["keymap"] = {**saved.get("keymap", {}), **v}
            else:
                saved[k] = v
        if "language" in body:
            saved["language_chosen"] = True
        new_lang = body.get("language", old_lang)
        by_lang = dict(saved.get("deck_by_lang") or before.get("deck_by_lang") or {})
        if new_lang != old_lang:
            # With a single deck for everything, on switching to German the new
            # cards landed in the Catalan deck. The deck of the language being
            # left is saved and the new one gets its own back (or starts one
            # with its name).
            by_lang[old_lang] = before["deck"]
            if "deck" in body:
                by_lang[new_lang] = body["deck"]
            saved["deck"] = by_lang.get(new_lang) or _default_deck(new_lang)
        if "deck" in body:
            by_lang[new_lang] = saved["deck"]
        if by_lang:
            saved["deck_by_lang"] = by_lang
        _save_settings(saved)
    if new_lang != old_lang:
        # What the other language was missing is no longer news; what this one is
        # missing will be said when it is needed.
        nlp.forget_failure()
        translate.forget_failure()
        piper_tts.forget_failure()
        failures.forget_language()
    if "card_layout" in body:
        # the template belongs to the note type: it also changes the cards already
        # in Anki. If Anki is closed, it applies on the next send.
        try:
            if anki.is_up(_settings().get("anki_port")):
                anki.sync_note_types(body["card_layout"], _settings()["note_types"])
        except Exception:  # noqa: BLE001
            pass
    if {"card_back", "language"} & set(body):
        _get_definitions()
    return _settings_payload()


def _default_deck(code: str) -> str:
    return f"LinguaMiner::{languages.PROFILES.get(code, {}).get('name', code)}"


def _deck_for(lang: str | None) -> str:
    """Deck a card goes to according to its language: those pending from before a
    language switch still go to their deck, not the new language's."""
    s = _settings()
    if not lang or lang == _lang():
        return s["deck"]
    return (s.get("deck_by_lang") or {}).get(lang) or s["deck"]


class DeckReq(BaseModel):
    deck: str


@app.post("/api/anki/deck")
def set_deck(req: DeckReq):
    with config.SETTINGS_LOCK:
        s = _settings()
        s["deck"] = req.deck
        s["deck_by_lang"] = {**(s.get("deck_by_lang") or {}), _lang(): req.deck}
        _save_settings(s)
    return {"ok": True}


class PortReq(BaseModel):
    port: int | None = None


@app.post("/api/anki/port")
def set_anki_port(req: PortReq):
    with config.SETTINGS_LOCK:
        s = _settings()
        s["anki_port"] = req.port
        _save_settings(s)
    port, diag = anki.find_port(req.port)
    return {"ok": True, "port": port, "diag": diag}


_DESIGN_OURS = {"cards": False, "css": False, "kept": False}


@app.get("/api/anki/design")
def anki_design(request: Request):
    """What of the cards' design the person changed in Anki, or whether theirs is kept:
    Settings says so and offers the other one. Only at this computer; a guest has
    nothing to choose there."""
    if not _is_local_client(request) or not anki.is_up(_settings().get("anki_port")):
        return _DESIGN_OURS
    kind = _settings()["card_kind"]
    if _settings()["note_types"]["use"].get(kind):
        return _DESIGN_OURS             # those cards go to a note type of theirs
    return _guarded(anki.design, kind, default=_DESIGN_OURS)


def _change_design(change, *args):
    if not anki.is_up(_settings().get("anki_port")):
        return _err("err.anki_closed", "Anki no está abierto", 409)
    try:
        kind = _settings()["card_kind"]
        change(*args, kind)
        return anki.design(kind)
    except anki.DesignNotKept as e:
        _log.warning("la copia del diseño de las tarjetas: %s", e)
        return _err("err.anki_design_keep", "No se ha podido guardar una copia de tu diseño, "
                    "así que sigue como estaba. Mira si queda espacio en el disco.", 500)
    except anki.NoDesignKept:
        return _err("err.anki_design_none", "No hay ningún diseño tuyo guardado.", 404)
    except anki.NoteTypeGone as e:
        return _err("err.anki_design_gone", f"El tipo de nota «{e}» ya no está en Anki. "
                    "Tu diseño sigue guardado aquí.", 409, [str(e)])
    except anki.FieldGone as e:
        return _err("err.anki_design_field", f"Tu diseño usa el campo «{e}», que ya no está en "
                    "Anki. Créalo allí y prueba otra vez.", 409, [str(e)])
    except Exception as e:                              # noqa: BLE001
        _log.warning("el diseño de las tarjetas: %s", e)
        return _err("err.anki_design", "Anki no ha dejado cambiar el diseño. Cierra sus "
                    "ventanas de edición y prueba otra vez.", 502)


@app.post("/api/anki/design")
def anki_design_ours():
    """«Usar el diseño de LinguaMiner»: theirs is kept."""
    return _change_design(anki.use_our_design, _settings()["card_layout"])


@app.post("/api/anki/design/own")
def anki_design_own():
    """«Volver a mi diseño»."""
    return _change_design(anki.use_own_design)


def _note_type(name: str, kind: str) -> dict | JSONResponse:
    """A note type of theirs as it is in Anki now: {name, fields, places}. The places are the
    ones they had set, if they still hold; otherwise, a guess by the names of the fields."""
    if not anki.is_up(_settings().get("anki_port")):
        return _err("err.anki_closed", "Anki no está abierto", 409)
    try:
        if name not in (anki.invoke("modelNames") or []):
            return _err("err.note_type_gone", f"El tipo de nota «{name}» ya no está en Anki.", 409, [name])
        if notetypes.is_cloze(anki.invoke("modelTemplates", modelName=name) or {}):
            return _err("err.note_type_cloze", f"«{name}» es de huecos, y LinguaMiner todavía no "
                        "puede rellenarlos. Elige otro.", 400, [name])
        fields = anki.invoke("modelFieldNames", modelName=name) or []
    except Exception as e:                              # noqa: BLE001
        _log.warning("los tipos de nota: %s", e)
        return _err("err.anki_closed", "Anki no está abierto", 409)
    saved = _settings()["note_types"]["fields"][kind].get(name)
    held = saved is not None and all(f in fields for f in saved.values() if f)
    return {"name": name, "fields": fields, "places": saved if held else notetypes.guess(fields, kind)}


@app.get("/api/anki/note-types")
def anki_note_types(request: Request):
    """The note types of their Anki, except ours: to choose where the cards go."""
    if not _is_local_client(request) or not anki.is_up(_settings().get("anki_port")):
        return {"up": False, "types": []}
    names = _guarded(anki.invoke, "modelNames", default=[]) or []
    return {"up": True, "types": sorted(set(names) - set(anki.OUR_NOTE_TYPES), key=str.casefold)}


@app.get("/api/anki/note-type")
def anki_note_type(name: str, request: Request, kind: Literal["word", "sentence"] = "word"):
    if not _is_local_client(request):
        return _err("err.host_only", "solo disponible desde el equipo anfitrión", 403)
    return _note_type(name, kind)


class NoteTypeReq(BaseModel):
    kind: Literal["word", "sentence"]
    name: str = ""                                # "": the one of LinguaMiner
    places: dict[str, str] | None = None          # None: the ones it had, or guessed


@app.post("/api/anki/note-type")
def anki_choose_note_type(req: NoteTypeReq):
    """From now on, the cards of this kind go to that note type. Nothing is written in Anki."""
    if req.name in ("", *anki.OUR_NOTE_TYPES):
        found = {"name": "", "fields": [], "places": {}}
    else:
        found = _note_type(req.name, req.kind)
        if isinstance(found, JSONResponse):
            return found
        if req.places is not None:
            found["places"] = {what: req.places.get(what, "") for what in notetypes.CONTENT}
        wrong = next((f for f in found["places"].values() if f and f not in found["fields"]), None)
        if wrong:
            return _err("err.note_type_field", f"«{req.name}» no tiene ningún campo «{wrong}».", 400, [req.name, wrong])
        if not (found["places"]["word"] or found["places"]["sentence"]):
            return _err("err.note_type_empty", "Elige al menos el campo de la palabra o el de la frase.")
    with config.SETTINGS_LOCK:
        s = _settings()
        now = s["note_types"]
        kept = {**now["fields"][req.kind], **({found["name"]: found["places"]} if found["name"] else {})}
        s["note_types"] = {"use": {**now["use"], req.kind: found["name"]},
                           "fields": {**now["fields"], req.kind: kept}}
        _save_settings(s)
    _flush()                              # the ones that were waiting for this
    return {**found, "note_types": s["note_types"]}


@app.get("/api/words")
def words_list(status: str = "", q: str = "", sort: str = "recent",
               offset: int = 0, limit: int = 100):
    """The Words page: all those with a status, of the language you're studying."""
    return progress.words(CON, _lang(), status=status, q=q, sort=sort,
                          offset=max(0, offset), limit=max(1, min(500, limit)))


@app.get("/api/cards/day")
def cards_day(date: str):
    """A day's cards: what a bar of "Cards per day" opens."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        return JSONResponse({"error": "bad date"}, status_code=400)
    cards = progress.cards_of_day(CON, _lang(), date)
    mute = _mute(cards)
    out = []
    for c in cards:
        no_voice = c["id"] in mute
        out.append({k: c[k] for k in ("id", "word", "meaning", "sentence", "session_id",
                                      "title", "source_type", "segment_index")} | {
            "no_voice": no_voice,
            "at": _line_start(db.get_card(CON, c["id"])) if no_voice else None})
    return {"cards": out}


def _anki_stats() -> dict | None:
    """What Anki says about the deck. None if it's closed or doesn't answer."""
    if not anki.is_up(_settings().get("anki_port")):
        return None
    try:
        deck = f'deck:"{_settings()["deck"]}"'
        ids = anki.find_cards(deck)
        info = anki.cards_info(ids[:5000])
        reps = sum(c.get("reps", 0) for c in info)
        lapses = sum(c.get("lapses", 0) for c in info)
        # today and the six following days: the bars and "Next 7 days" come from
        # the same numbers
        forecast = [len(anki.find_cards(f"{deck} is:due"))] + [
            len(anki.find_cards(f"{deck} prop:due={d}")) for d in range(1, 7)]
        return {
            "total": len(ids),
            "mature": sum(1 for c in info if (c.get("interval") or 0) >= 21),
            "retention": round((1 - lapses / reps) * 100, 1) if reps else None,
            "forecast": forecast,
            "due_today": forecast[0], "due_7d": sum(forecast),
            "due_30d": len(anki.find_cards(f"{deck} prop:due<30")),
        }
    except Exception:
        return None


@app.get("/api/stats")
def stats():
    """Transparent metrics: local mining + real state in Anki."""
    return {**progress.local_stats(CON, _lang()),
            "language": languages.profile()["name"],
            "anki": _anki_stats()}


# media (card audio previews) + frontend
app.mount("/media", StaticFiles(directory=str(config.MEDIA_DIR)), name="media")
app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")
