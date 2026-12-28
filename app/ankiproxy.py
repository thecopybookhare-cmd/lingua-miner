"""LinguaMiner acting as AnkiConnect, to mine from Netflix with asbplayer.

Netflix can't be downloaded (DRM), but asbplayer, an open extension, reads the
subtitles on the page itself and records the audio and a clip of the sentence.
What it doesn't know is what LinguaMiner knows: the lemma, the translation of
the word, the definition or your other sentences with that word.

So asbplayer points at LinguaMiner instead of Anki
(http://127.0.0.1:8977/ankiconnect). Requests pass through to AnkiConnect as
they are, except notes of the LinguaMiner type, which are completed before
they get there. The stateless pieces are here; the glue is in main.py.

Security: AnkiConnect decides by Origin who may touch your collection (and
asks in Anki the first time). Forwarded from here, the request no longer has an
Origin and AnkiConnect would let it through without asking, so the filtering is
done here: browser extensions, the asbplayer website and localhost. No other
page you open can use this bridge to read or delete your decks.
"""
import html
import re

EXTENSION_SCHEMES = ("chrome-extension://", "moz-extension://",
                     "safari-web-extension://")
# asbplayer also has a web player (for local videos)
WEB_ORIGINS = ("https://app.asbplayer.dev",)
_LOCAL = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")


def origin_allowed(origin: str | None) -> bool:
    """No Origin (curl, desktop programs) is accepted, as AnkiConnect does.
    "null" (local files, sandboxed iframes) is not."""
    if origin is None:
        return True
    o = origin.strip().lower()
    return (o.startswith(EXTENSION_SCHEMES) or o in WEB_ORIGINS
            or bool(_LOCAL.match(o)))


def cors_headers(origin: str | None) -> dict:
    if not origin:
        return {}
    return {"Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Vary": "Origin"}


_BREAK = re.compile(r"(?i)<br\s*/?>|</?(div|p|li)\b[^>]*>")
_TAG = re.compile(r"<[^>]+>")
_SOUND = re.compile(r"\[sound:[^\]]*\]")
_MARK = re.compile(r"(?is)<(b|strong|u|mark|em|i)\b[^>]*>(.*?)</\1\s*>")


def plain(value) -> str:
    """Text of an Anki field: no HTML, no [sound:…], normal spaces.
    Inline tags are removed without leaving a gap ("<b>Kunst</b>." →
    "Kunst."); line breaks become a space."""
    if not isinstance(value, str):
        return ""
    v = _SOUND.sub(" ", _BREAK.sub(" ", value))
    return " ".join(html.unescape(_TAG.sub("", v)).split())


def highlighted(value) -> str:
    """The first word marked in the sentence (bold, underline…): in asbplayer's
    dialog you can highlight the word instead of typing it."""
    if not isinstance(value, str):
        return ""
    m = _MARK.search(value)
    return plain(m.group(2)) if m else ""


def esc(text: str) -> str:
    """What LinguaMiner puts in a field is escaped: a translation containing "<"
    can't break the template."""
    return html.escape(text or "", quote=False)
