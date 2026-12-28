"""Warn once about failures that degrade silently.

The app is full of `except Exception: return ""` on purpose: if there is no
neural voice, or no IPA, better to carry on than blow up. The problem is when
what fails is a CENTRAL piece (translation, dictionary, subtitles), because the
user sees empty fields and has no way of knowing why.

This doesn't change the degradation: it still returns what it returned. It only
leaves one line in the log, once per cause, so that the diagnostics report
carries it. Three times in one week a silent failure cost hours of digging:
spaCy exiting with SystemExit, wordfreq returning 0 without jieba and the
server thread dying without a trace.
"""
import logging
import time

# key -> (message for the user, technical detail). Separate on purpose: dumping
# the raw exception into the interface gives unreadable six-line warnings
# (yt-dlp puts the whole traceback inside the message).
_SEEN: dict[str, tuple[str, str]] = {}
_SAID: dict[str, list[str]] = {}        # key -> [text of i18n.js, language it is about]


def warn_once(key: str, msg: str, exc: BaseException | None = None, say: list[str] | None = None) -> None:
    """Logs `msg` the first time `key` is seen. After that, silent.
    say: how the interface says it, in its own language.

    The key groups by cause, not by call: translating 500 subtitles with a
    broken engine has to leave one line, not five hundred.
    """
    if key in _SEEN:
        return
    detalle = "" if exc is None else f"{type(exc).__name__}: {exc}"
    _SEEN[key] = (msg, detalle)
    if say:
        _SAID[key] = say
    logging.getLogger("degradado").warning(
        "%s", msg if not detalle else f"{msg} ({detalle})")


def forget(key: str) -> None:
    """It works now: the app must stop saying it is missing."""
    _SEEN.pop(key, None)
    _SAID.pop(key, None)


# What the language download brings. Until it has run, its absence is not a
# failure: someone who had just installed the app was told «4 cosas no funcionan».
_LANGUAGE = ("translate-load-", "spacy-", "piper-", "sample-", "nouns-", "slang-", "wikdict-")


def forget_language() -> None:
    """Language just downloaded: whatever is still broken will be reported again."""
    for key in [k for k in _SEEN if k.startswith(_LANGUAGE)]:
        forget(key)


def active(language_ready: bool = True) -> list[str]:
    """What is degraded, in plain words and without the exception.

    The log is read by someone who already knows there is a problem. This is
    for the app to SAY so: if the translator is broken, the user sees empty
    cards and assumes that is normal. Nobody reports what they think is normal.
    """
    return [_SEEN[key][0] for key in _shown(language_ready)]


def keys(language_ready: bool = True) -> list[list[str] | None]:
    """The same, for the interface to say it in its language."""
    return [_SAID.get(key) for key in _shown(language_ready)]


def _shown(language_ready: bool) -> list[str]:
    return [key for key in list(_SEEN) if language_ready or not key.startswith(_LANGUAGE)]


def details() -> list[str]:
    """With the exception: for the diagnostics report, not for the interface."""
    return [f"{msg} ({det})" if det else msg for msg, det in _SEEN.values()]


def reset() -> None:
    """For tests only."""
    _SEEN.clear()
    _SAID.clear()


# Dictionaries that could not be downloaded are requested again after a while:
# a network cut must not leave them missing until the app restarts.
RETRY_SECS = 300.0
PAUSES = (2, 8)            # and twice more on the spot: most cuts last a moment


def retry_due(failed_at: dict, threads: dict, key: tuple) -> bool:
    """Is it time to ask again for what could not be downloaded?"""
    return (key in failed_at and key not in threads
            and time.time() - failed_at[key] >= RETRY_SECS)
