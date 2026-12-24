"""The most frequent words of the language (wordfreq), one per dictionary entry,
and bulk marking of the known ones (Language Reactor style)."""
import json
import re
import threading
import unicodedata

_WORDS: dict = {}   # {language: (what it was made from, [(lemma, how it is shown)])}
_LOCK = threading.Lock()
# Words in the list. A C1 starts around 5,000 and a C2 around 8,000 or 9,000
# (Milton 2022, with Nation 2006): 15,000 goes well past C2, and up to there
# wordfreq still gives ordinary words («tact», «empressement»).
_N = 15_000
_FORMS = 100_000    # wordfreq forms they come from: «is», «was» and «are» are one
_BLOCK = 10_000     # checked in batches, until there are as many as needed
_VERSION = 4        # bump it if the way the list is made changes
# The one-letter words. Other lone letters are fragments («l'», «'s»)
_ONE = {"en": "ai", "fr": "aàyô", "ca": "aio", "es": "aeouy", "pt": "aàeéoó", "it": "aeèio", "nl": "u",
        "ru": "аивкосуя"}
# In Chinese, Japanese and Korean many words are a single character; on their own,
# the katakana ones («ヮ») and the Korean pieces («ㅋ») aren't words
_CJK = {"zh", "yue", "ja", "ko"}
_ONE_CJK = re.compile("[ぁ-ゟ々一-鿿가-힣]")
_NAMES = {"name", "np", "PROPN"}
_WHOLE = .75        # a dictionary with less than this of the most used words is small


def words() -> list[tuple[str, str]]:
    """[(lemma, how it is shown)] of the 15,000 most frequent, most frequent first.

    The lemma is the subtitles' one, which is what it is stored under if you know
    it. Making the list takes a few seconds: it is saved to disk, and made again
    if the language model or a dictionary arrives."""
    from . import config, failures, languages, nlp, wikdict
    code = languages.active_code()
    with _LOCK:
        made_of = [_VERSION, languages.PROFILES[code]["spacy"] if nlp._spacy() else "", *wikdict.signature()]
        have = _WORDS.get(code)
        if have and have[0] == made_of:
            return have[1]
        path = config.APP_DIR / f"words-{code}.json"
        try:
            old, rows = json.loads(path.read_text(encoding="utf-8"))
            rows = [(lemma, shown) for lemma, shown in rows]
        except (OSError, ValueError, TypeError):
            old, rows = None, []
        if old != made_of:
            with languages.held(code):
                rows = _make(code)
            try:
                path.write_text(json.dumps([made_of, rows], ensure_ascii=False), encoding="utf-8")
            except OSError as e:
                failures.warn_once("vocab-list", "no se pudo guardar la lista de palabras", e)
        _WORDS[code] = (made_of, rows)
        return rows


def _plain(lemma: str) -> str:
    """The word of a lemma: «clau1» is «clau», and «de+el», «de»."""
    return re.sub(r"(?<=\D)\d+$", "", lemma.split("+")[0])


def _bare(word: str) -> str:
    """Without accents: «gràcies» → «gracies»."""
    return "".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c))


def _traditional():
    """Converts wordfreq's simplified Chinese to the traditional characters of the
    Cantonese subtitles, using the dictionary's words: «电梯» is «電梯». What it
    doesn't have and lone characters go character by character, each as in the
    most used words. Without a dictionary, it stays as is."""
    from wordfreq.chinese import simplify_chinese

    from . import wikdict
    ranks = _rank_list("zh")
    whole: dict[str, list[str]] = {}
    letters: dict[str, dict[str, float]] = {}
    for word in sorted(wikdict.headwords()):
        plain = simplify_chinese(word)
        if len(word) > 1:
            whole.setdefault(plain, []).append(word)
        if len(plain) == len(word):
            for a, b in zip(plain, word, strict=True):
                seen = letters.setdefault(a, {})
                seen[b] = seen.get(b, 0) + 1 / ranks.get(plain, _TOP)
    best = {a: max(seen, key=seen.get) for a, seen in letters.items()}

    def to(w: str) -> str:
        spelled = "".join(best.get(c, c) for c in w)
        return next((x for x in whole.get(w, ()) if x == spelled), whole.get(w, [spelled])[0])
    return to


def _make(code: str) -> list[tuple[str, str]]:
    from wordfreq import top_n_list, zipf_frequency

    from . import forms, languages, nlp, verbforms, wikdict
    wf = languages.PROFILES[code]["wordfreq"]
    top = top_n_list(wf, _FORMS)
    accents = {_bare(w): w for w in reversed(top) if _bare(w) != w}
    verbs: dict[str, list[str]] = {}
    cats: dict[str, set[str]] = {}

    def kinds_of(word: str) -> set[str]:
        """Its parts of speech in the dictionary. Korean stores verbs by the stem
        («노랗») and the dictionary has them with «다»."""
        return cats.get(word) or (cats.get(word + "다", set()) if code == "ko" else set())

    def rarer(form: str, word: str) -> float:
        return zipf_frequency(form, wf) - zipf_frequency(word, wf)

    def lemma_of(form: str, lemma: str) -> str:
        """The lemma it carries in subtitles. With the word on its own the model
        sometimes makes it up: «pèr» from «père», «pense» from «pense»."""
        word, mine = _plain(lemma), kinds_of(form)
        if not cats and lemma and code not in _CJK and not zipf_frequency(word, wf):
            return form              # no dictionary: «estadir», from «estado», doesn't exist
        if not cats or not lemma:
            return lemma
        real = [v for v in verbs[form] if "verb" in cats.get(v, ())]
        if real and verbforms.sure(form):
            return real[0]           # «muss» is also a noun, but hardly ever
        known, odd = kinds_of(word), rarer(form, word) > 2
        if word != form and known and not odd:
            return lemma
        if real and mine <= {"verb"}:
            return max(real, key=lambda v: zipf_frequency(v, wf))
        if odd:                      # «copa» isn't from «copar»; «lui» does come out as «luire»
            return form if not known or mine & {"noun", "adj"} else lemma
        return form if mine - {"verb"} else lemma

    def is_word(word: str) -> bool:
        """Is it of this language, and not a lone letter or an English word?"""
        if (code in _CJK or code == "ru") and word.isascii():
            return False
        if len(word) > 1:
            return True
        return bool(_ONE_CJK.match(word)) if code in _CJK else word in _ONE.get(code, "")

    out: dict[str, str] = {}
    to = _traditional() if code == "yue" else None
    whole = None                     # does the dictionary have almost all of the most used words?
    for start in range(0, len(top), _BLOCK):
        block = top[start:start + _BLOCK]
        lemmas = nlp.base_forms(block)
        if to:
            block, lemmas = [to(w) for w in block], [to(w) for w in lemmas]
        verbs = {form: verbforms.infinitives(form) for form in block}
        cats.update(wikdict.categories(
            {*block, *map(_plain, lemmas), *(v for vs in verbs.values() for v in vs)}
            | ({_plain(w) + "다" for w in lemmas} if code == "ko" else set())))
        rows = []
        for form, lemma in zip(block, lemmas, strict=True):
            if cats and form in accents and form not in cats and rarer(accents[form], form) > 0:
                continue             # «gracies» is «gràcies» misspelt
            lemma = lemma_of(form, lemma)
            word = _plain(lemma)
            if lemma and ("+" in lemma or is_word(word)):
                rows.append((form, lemma, word, kinds_of(form) | kinds_of(word) | {p for _, p in forms.lookup(form)}))
        if whole is None:
            first = rows[:3000]
            whole = bool(cats) and sum(bool(kinds) for *_, kinds in first) >= _WHOLE * len(first)
        for form, lemma, word, kinds in rows:
            if lemma in out or (kinds and kinds <= _NAMES):
                continue             # «Chicago»
            if not kinds and (whole or (code not in _CJK and not _in_language(form, code))):
                continue             # «xx», «etc»; with a small dictionary, «the» in Portuguese
            if rarer(form, word) > 1 and cats.get(form, set()) & _NAMES:
                continue             # «Paris» isn't the plural of «pari»
            # spaCy says «lui» is «luire»: it is stored that way, but not shown
            shown = form if rarer(form, word) > 2 or "+" in lemma else word
            if code == "de" and cats.get(word) and "noun" in cats[word] <= {"noun", "name", ""}:
                shown = shown[:1].upper() + shown[1:]
            elif code == "ko" and word not in cats and word + "다" in cats:
                shown = word + "다"
            out[lemma] = shown
            if len(out) == _N:
                return list(out.items())
    return list(out.items())


def ranks() -> dict[str, int]:
    """{lemma: rank} of the most frequent words of the active language."""
    return {lemma: i for i, (lemma, _) in enumerate(words(), start=1)}


def bulk_known(con, top_n: int, lang: str = "ca", skip=()) -> dict:
    """Marks as known the first top_n that don't have a status yet (never overwrites
    learning/ignored/tracking), except those in skip: the ones the user has said
    they don't know, which stop being known if they were."""
    from . import db
    current, skip = db.word_statuses(con, lang), {str(w).strip().lower() for w in skip}
    first = [lemma for lemma, _ in words()[:top_n]]
    new = [w for w in first if w not in current and w not in skip]
    forgotten = [w for w in first if w in skip and current.get(w) == "known"]
    db.set_word_statuses(con, new, "known", lang)
    db.set_word_statuses(con, forgotten, "unknown", lang, by_hand=True)
    return {"marked": len(new), "lemmas": new, "forgotten": forgotten}


def _lemma_of(w: str, forms, nlp) -> str:
    """Lemma of a word ON ITS OWN, which isn't the same as inside a sentence.

    spaCy needs context: with a bare «gos» it returns «gosar» (to dare), not
    «gos» (dog), because with no sentence around it takes it for a verb.
    Importing like that marked thousands of wrong lemmas, and it had been
    happening ever since seeding from Anki has existed.

    The forms dictionary does get it right (its first candidate for «gos» is
    «gos»), so it has the final say. Without a forms dictionary the word is used
    as is: staying with the surface form is worse than nothing, but far better
    than marking as known a word the user never said.
    """
    w = (w or "").strip()
    cands = forms.lookup(w)
    if cands:
        return cands[0][0].lower().strip()
    return w.lower()


def seed_words(con, words: list[str], lang: str = "ca") -> dict:
    """Marks a list of already known words as 'known'.

    Lemmatises each with the active language's model (so «coneixes» and
    «conèixer» count as the same lemma) and never overwrites an existing status:
    what you already marked by hand wins.
    """
    from . import db, forms, nlp
    current = db.word_statuses(con, lang)
    marked, skipped = 0, 0
    seen: set[str] = set()
    for w in words:
        lemma = _lemma_of(w, forms, nlp)
        if not lemma or not nlp.is_wordlike(lemma) or lemma in seen:
            continue
        seen.add(lemma)
        if lemma in current:
            skipped += 1
            continue
        db.set_word_status(con, lemma, "known", lang)
        marked += 1
    return {"marked": marked, "skipped": skipped, "read": len(words)}


# ---------- seeding from an Anki deck ----------
#
# It used to read the first field of every note, studied or not. On a user's
# French decks that gave: Refold FR1K, 0 words (the first field is the card
# number); «Frances 500…», Spanish words marked as French (the front is the
# translation); and on the 5,000 one, 5,000 "known" with 64 cards studied. Now
# only what has been studied counts, and from each note type the field that is in
# the language you study is read.

KNOWN_IVL = 21          # days: the same rule as /api/anki/sync-statuses
_TOP = 100_000          # wordfreq words used to decide the language
_RATIO = 8              # how much worse its rank can be than in Spanish or English
_MIN_SCORE = 0.3        # share of the notes in which the field has to match
_BASES = ("es", "en")   # the app's base languages: translations are usually in one of these
_RANK_LISTS: dict[str, dict[str, int]] = {}


def _rank_list(code: str) -> dict[str, int]:
    """{word: rank} from wordfreq. Without tokenising: it also works for Japanese
    and Chinese, which would need MeCab or jieba to tokenise."""
    if code not in _RANK_LISTS:
        from wordfreq import top_n_list
        _RANK_LISTS[code] = {w: i for i, w in enumerate(top_n_list(code, _TOP), start=1)}
    return _RANK_LISTS[code]


def clean_field(value: str) -> str:
    """The text of an Anki field: no HTML, no [sound:…], no entities and without
    the accent marks Russian decks use for stress (соба́ка), which subtitles
    don't carry. It is converted to NFC first: that way the French é is a single
    character and keeps its accent."""
    import html
    import re
    import unicodedata
    text = re.sub(r"\[sound:[^\]]*\]", " ", value or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = unicodedata.normalize("NFC", text).replace("́", "").replace("̀", "")
    return " ".join(text.split())


def _entry_words(text: str) -> list[str]:
    """The words of a vocabulary entry (1–3, ≤ 40 characters); [] if it isn't
    one: empty, a number, a whole sentence."""
    from .nlp import _WORDLIKE
    if not text or len(text) > 40:
        return []
    words = _WORDLIKE.findall(text)
    return words if 1 <= len(words) <= 3 else []


def _key(word: str, code: str) -> str:
    """How a word is looked up in the wordfreq list: in lower case, with a straight
    apostrophe and, in Chinese, in simplified. The list is simplified Chinese
    (學校 is there as 学校), and Cantonese uses the same one."""
    w = word.lower().replace("’", "'")
    if code == "zh":
        from wordfreq.chinese import simplify_chinese
        w = simplify_chinese(w)
    return w


def _in_language(word: str, code: str) -> bool:
    """Is the word of the language? It has to be in its list and not be much more
    frequent in Spanish or English: «buenos» appears in French texts
    (rank 12,731), but in Spanish it is number 301."""
    w = _key(word, code)
    rank = _rank_list(code).get(w)
    if rank is None:
        return False
    for base in _BASES:
        if base != code:
            other = _rank_list(base).get(w)
            if other is not None and rank > _RATIO * other:
                return False
    return True


def _voters(text: str, code: str) -> list[str]:
    """The words of an entry that vote for its language. wordfreq splits elisions
    and hyphens (l'eau → l, eau; peut-être → peut, être) but leaves other words
    whole (aujourd'hui), so one that isn't whole in the list votes through its
    parts. Lone letters don't vote: «(n.f) mother» isn't French because of the
    «n» and the «f»."""
    import re
    out: list[str] = []
    for w in _entry_words(text):
        parts = [w] if _key(w, code) in _rank_list(code) else re.split(r"['’-]", w)
        out += [p for p in parts if p and not (len(p) == 1 and p.isascii())]
    return out


def pick_fields(notes: list[dict], lang: str) -> dict[str, str]:
    """{note type: field} with the word in the language you study.

    An entry is of the language if all the words that vote are. With half, an
    article was enough: «le but» passed because of the «le», and the field with
    the article beat the one with the bare word.

    A field counts if its entries are of the language in at least 30 % of the
    notes of its type; if none counts, the type isn't read (it must be another
    language). Among those that count, the one with most distinct entries wins:
    a gender field («masculin», «féminin») or a lesson field matches in every
    note, but repeats two or three values. On a tie, the one with fewer words
    per entry (the bare word before the one with an article) and then the one
    that comes first."""
    from . import languages
    code = languages.PROFILES[lang]["wordfreq"]
    by_model: dict[str, list[dict]] = {}
    for n in notes:
        by_model.setdefault(n["model"], []).append(n)
    out: dict[str, str] = {}
    for model, group in by_model.items():
        hits: dict[str, int] = {}
        words: dict[str, int] = {}
        seen: dict[str, set[str]] = {}
        order: dict[str, int] = {}
        for n in group:
            for name, (pos, value) in n["fields"].items():
                order[name] = min(order.get(name, pos), pos)
                text = clean_field(value)
                votes = _voters(text, code)
                if votes and all(_in_language(w, code) for w in votes):
                    hits[name] = hits.get(name, 0) + 1
                    words[name] = words.get(name, 0) + len(votes)
                    seen.setdefault(name, set()).add(text.casefold())
        valid = [f for f in hits if hits[f] >= _MIN_SCORE * len(group)]
        if valid:
            out[model] = max(valid, key=lambda f: (len(seen[f]), hits[f],
                                                   -words[f], -order[f]))
    return out


def _entry_lemmas(text: str, forms, nlp) -> list[str]:
    """Lemmas of an entry. A lone word goes through _lemma_of (spaCy without context
    gets it wrong, see above). «une mère» or «l'eau» go through the same
    tokeniser as the subtitles, so the keys match."""
    words = _entry_words(text)
    if not words:
        return []
    if len(words) == 1 and not any(a in words[0] for a in "'’"):
        return [_lemma_of(words[0], forms, nlp)]
    return [t["lemma"] for t in nlp.tokenize(text) if t["is_word"] and t["lemma"]]


def deck_statuses(notes: list[dict], lang: str) -> tuple[dict[str, str], list[str]]:
    """({lemma: "known"|"learning"}, fields read) of the studied notes.

    With an interval of 21 days or more the word is known; with less, you are
    learning it. If it appears in several notes, the longest interval wins."""
    from . import forms, nlp
    fields = pick_fields(notes, lang)
    longest: dict[str, int] = {}
    for n in notes:
        field = fields.get(n["model"])
        if field is None or field not in n["fields"]:
            continue
        for lemma in _entry_lemmas(clean_field(n["fields"][field][1]), forms, nlp):
            if lemma and nlp.is_wordlike(lemma):
                longest[lemma] = max(longest.get(lemma, 0), n["interval"])
    statuses = {lm: "known" if iv >= KNOWN_IVL else "learning"
                for lm, iv in longest.items()}
    return statuses, list(dict.fromkeys(fields.values()))


def seed_from_anki(con, deck: str, lang: str = "ca") -> dict:
    """Seeds the vocabulary with what you already studied in an Anki deck.

    What already has a status isn't touched, with one exception the user asked
    for (3 Dec): on importing again, a word in learning whose card has now
    matured moves to known. Otherwise those of a deck you are studying would
    stay in learning for ever. A known one never goes down, and ignored or
    tracked ones aren't looked at."""
    from . import anki, db
    notes = anki.studied_notes(deck)
    statuses, fields = deck_statuses(notes, lang)
    current = db.word_statuses(con, lang)
    counts = {"known": 0, "learning": 0, "skipped": 0}
    for lemma, status in statuses.items():
        now = current.get(lemma)
        if now is not None and not (now == "learning" and status == "known"):
            counts["skipped"] += 1
            continue
        db.set_word_status(con, lemma, status, lang)
        counts[status] += 1
    return {**counts, "read": len(notes), "fields": fields}
