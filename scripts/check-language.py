#!/usr/bin/env python3
"""Can this language be added to LinguaMiner? Checks the pieces one by one.

    .venv/bin/python scripts/check-language.py it ru zh

A language needs five things, and they don't all weigh the same:

  Whisper    transcribes the audio. Without it there is nothing to do.
  translator OPUS-MT →es or →en. Without either of the two, nothing either.
  wordfreq   word frequency. Without it the i+1 recommendation can't tell a
             word worth learning from a rare one.
  spaCy      lemma and part of speech. Without it the forms of a word aren't
             grouped and proper names aren't filtered out.
  Piper      neural voice for pronunciation. Optional.

The first three decide whether the language is viable; the other two, whether it
is complete or lame.
"""
import sys
import urllib.error
import urllib.request

HF = "https://huggingface.co/api/models/"
SPACY_COMPAT = ("https://raw.githubusercontent.com/explosion/spacy-models/"
                "master/compatibility.json")
TIMEOUT = 20


def _exists(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=TIMEOUT)
        return True
    except urllib.error.HTTPError:
        return False
    except Exception:                      # network down: better "?" than a false no
        raise


def whisper_ok(code: str) -> bool:
    from faster_whisper.tokenizer import _LANGUAGE_CODES
    return code in _LANGUAGE_CODES


def wordfreq_ok(code: str) -> bool:
    import wordfreq
    return code in set(wordfreq.available_languages())


def spacy_models(code: str, cache: dict) -> list[str]:
    if "m" not in cache:
        import json
        d = json.loads(urllib.request.urlopen(SPACY_COMPAT, timeout=TIMEOUT).read())
        models: set[str] = set()
        for mm in d.get("spacy", {}).values():
            models.update(mm.keys())
        cache["m"] = models
    return sorted(m for m in cache["m"] if m.startswith(code + "_"))


def translators(code: str) -> dict[str, bool]:
    return {
        "→es": _exists(f"{HF}Helsinki-NLP/opus-mt-{code}-es"),
        "→en": _exists(f"{HF}Helsinki-NLP/opus-mt-{code}-en"),
    }


def piper_ok(code: str, cache: dict) -> bool:
    if "p" not in cache:
        import json
        d = json.loads(urllib.request.urlopen(
            f"{HF}rhasspy/piper-voices/tree/main", timeout=TIMEOUT).read())
        cache["p"] = {x["path"] for x in d if x["type"] == "directory"}
    return code in cache["p"]


# NLLB-200 covers 200 languages and there is a ready CTranslate2 conversion; it
# is used when OPUS-MT falls short (Cantonese has no bilingual model). Codes at
# https://github.com/facebookresearch/flores/blob/main/flores200
NLLB = {"yue": "yue_Hant", "bn": "ben_Beng", "te": "tel_Telu", "kk": "kaz_Cyrl",
        "bg": "bul_Cyrl", "zh": "zho_Hans", "nl": "nld_Latn"}


def verdict(w: bool, tr: dict, wf: bool, sp: list[str], code: str = "") -> str:
    if not w:
        return "NO: Whisper does not transcribe this language"
    if not any(tr.values()):
        if code in NLLB:
            return (f"NO OPUS-MT, but NLLB-200 covers it as {NLLB[code]}: "
                    "Cantonese was added this way (see translate_bases, key nllb)")
        return "NO: there is no OPUS-MT translator into Spanish or English"
    if not wf and not sp:
        return "VERY LIMITED: no frequency and no lemmas, so the i+1 recommendation does not work"
    if not wf:
        return "LIMITED: no frequency, so it cannot put the words worth learning first"
    if not sp:
        return "LIMITED: no lemmas or parts of speech, so forms are not grouped and some names slip in"
    base = "Spanish and English" if tr["→es"] and tr["→en"] else (
        "Spanish" if tr["→es"] else "English")
    return f"YES: complete, translated into {base}"


def main(codes: list[str]) -> int:
    cache: dict = {}
    worst = 0
    for code in codes:
        try:
            w, wf = whisper_ok(code), wordfreq_ok(code)
            tr, sp = translators(code), spacy_models(code, cache)
            pv = piper_ok(code, cache)
        except Exception as e:                     # noqa: BLE001
            print(f"\n=== {code} ===\n  could not be checked: {e}")
            worst = 2
            continue
        print(f"\n=== {code} ===")
        print(f"  Whisper      {'yes' if w else 'NO'}")
        print(f"  translator   →es {'yes' if tr['→es'] else 'no'} · "
              f"→en {'yes' if tr['→en'] else 'no'}")
        print(f"  wordfreq     {'yes' if wf else 'NO'}")
        print(f"  spaCy        {sp[0] if sp else 'NONE'}")
        print(f"  Piper voice  {'yes' if pv else 'no'} (optional)")
        v = verdict(w, tr, wf, sp, code)
        print(f"  → {v}")
        worst = max(worst, 0 if v.startswith("YES") else 1)
    return worst


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1:]))
