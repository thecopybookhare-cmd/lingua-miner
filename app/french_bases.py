"""The base forms spaCy makes up in French, and the words already stored under one.

Its French lemmatizer goes by rules. When the category it guessed is wrong and the word
isn't in that category's list, it applies the rule all the same: «la fameuse couronne» is an
adjective for it, so «couronn»; «tu viens», a noun, so «vien». About one word in fifty, and
of the most said. The status of a word is stored by its base, so the same one was there
under several names.

Here a base is only made up if the model's own tables don't have it, and those same tables
usually say which one it is under another category.
"""
import json
import logging
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

_log = logging.getLogger("cards")

# spaCy's categories, in the order they are tried when the one it guessed doesn't have the
# word: «galère» is a noun before galérer
_KINDS = ("DET", "PRON", "ADV", "NOUN", "ADJ", "VERB", "AUX", "ADP", "CCONJ", "SCONJ")
_A_NOUN_NEXT = r"(?:une?|[mts](?:on|a|es)|[nv]otre|[nv]os|leurs?|du|des|ce|cet|cette|ces|quelle?s?)"
# How much rarer than the word its base can be (zipf: 1 is ten times). Otherwise it is
# another one: «copines» isn't from «copiner», nor «plait» from «pler»
_RARER, _PLURAL_RARER = 2.0, .7
# and how much commoner than the infinitive the form can be, and still be from the verb
_COMMONER = 1.5
INFINITIVE = re.compile(r"(?:er|[iï]r|[^è]re)$")     # «galère» is from galérer
_CLITICS = r"(?:(?:ne|me|te|se|nous|vous|le|la|les|lui|leur|y|en)\s+|[nmtsl]['’]\s*)*"
_PRONOUNS = {"je", "tu", "il", "ils", "elle", "elles", "on", "me", "te", "se", "j'", "t'", "m'", "s'"}
# After these, «force» or «marre» aren't the present of a verb
_TO_BE_TO_HAVE = {"suis", "es", "est", "sommes", "êtes", "sont", "étais", "était", "étaient", "serai", "seras", "sera", "être",
                  "ai", "as", "a", "avons", "avez", "ont", "avais", "avait", "avaient", "aurai", "auras", "aura", "avoir"}
_ARTICLES = {"le", "la", "l'", "de", "d'"}
# but «on la force», «ne la force pas»: there «la» is somebody
_BEFORE_A_PRONOUN = _PRONOUNS | {"nous", "vous", "qui", "ça", "ne", "n'"}


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "fr")


def _of_tu(word: str, sentence: str) -> bool:
    """«tu penses», «penses-tu», «t'inquiètes»: the -es of a verb, not that of a plural."""
    w = re.escape(word)
    return bool(re.search(rf"\btu\s+{_CLITICS}{w}\b|\b{w}[\s-]+tu\b|\bt['’]{_CLITICS}{w}\b", sentence, re.I))


def _a_verb(word: str, sentence: str) -> bool:
    """«on remonte», «qui bloque la rue», «faites-moi sortir»."""
    from . import nlp
    w = re.escape(word)
    return (_of_tu(word, sentence) or nlp.after_subject(word, sentence)
            or bool(re.search(rf"\bqui\s+{_CLITICS}{w}\b|\b{w}-(?:moi|toi|nous|vous|les?|la|lui|leur|y|en)\b", sentence, re.I)))


def _not_a_present(word: str, sentence: str) -> bool:
    """«j'ai pas la force», «j'en ai marre»."""
    before = re.split(rf"\b{re.escape(word)}\b", sentence.lower().replace("’", "'"), maxsplit=1)[0]
    last = ["", "", *re.findall(r"\w+'?|[^\w\s]", before)][-2:]
    return last[1] in _TO_BE_TO_HAVE or last[1] in _ARTICLES and last[0] not in _BEFORE_A_PRONOUN


class Tables:
    """What spaCy's French lemmatizer knows: the words of each category, the irregular
    forms, the endings, and a list of forms with no category."""

    def __init__(self, index, exc, rules, lookup):
        self.index, self.exc, self.rules, self.lookup = index, exc, rules, lookup
        # the index lacks the irregular ones («attendre»)
        self.infinitives = {b for bs in exc.get("verb", {}).values() for b in bs if INFINITIVE.search(b)}

    @classmethod
    def of(cls, model) -> "Tables | None":
        if "lemmatizer" not in getattr(model, "pipe_names", ()):
            return None
        t = getattr(model.get_pipe("lemmatizer"), "lookups", None)
        names = ("lemma_index", "lemma_exc", "lemma_rules", "lemma_lookup")
        return cls(*(t.get_table(n) for n in names)) if t and all(t.has_table(n) for n in names) else None

    def made_up(self, form: str, lemma: str, pos: str) -> bool:
        kind = pos.lower()
        return (lemma != form and kind in self.rules and lemma not in self.index.get(kind, ())
                and lemma not in self.exc.get(kind, {}).get(form, ()) and lemma not in self.lookup.get(form, ()))

    def present(self, form: str, lemma: str, pos: str) -> str:
        """The infinitive of «donne», when spaCy left it as it was, or ''. Its tables know
        «-es» and «-ent» but not «-e», the one said most. «porte», a noun, is in theirs."""
        kind, infinitive = pos.lower(), form + "r"
        if (lemma != form or not form.endswith("e") or kind not in self.rules or form in self.index.get(kind, ())
                or form in self.exc.get("verb", {})):        # «aille» is aller
            return ""
        return infinitive if self.a_verb(infinitive) else ""

    def a_verb(self, infinitive: str) -> bool:
        return infinitive in self.infinitives or infinitive in self.index.get("verb", ())

    def has(self, word: str) -> bool:
        return any(word in self.index.get(pos.lower(), ()) for pos in _KINDS)

    def _base(self, form: str, kind: str) -> str:
        """The one the tables give it in that category, or ''."""
        words = self.index.get(kind, ())
        if form in words:
            return form
        irregular = self.exc.get(kind, {}).get(form)
        if irregular:
            return irregular[0]
        if kind == "verb" and form in self.infinitives:
            return form
        return next((b for old, new in self.rules.get(kind, ())
                     if form.endswith(old) and (b := form[:len(form) - len(old)] + new) in words), "")

    def bases(self, form: str) -> list[tuple[str, str]]:
        """[(base, category)], the likeliest first."""
        out = [(b, pos) for pos in _KINDS if (b := self._base(form, pos.lower()))]
        return out + [(b, "VERB" if b.endswith(("er", "ir", "re")) else "") for b in self.lookup.get(form, ())]


def correct(form: str, lemma: str, pos: str, sentence: str, tables: Tables) -> tuple[str, str]:
    """(base, category) of a word: spaCy's, unless it made it up."""
    form = form.lower()
    if lemma == "voir" and form in ("vit", "vis"):
        return "vivre", "VERB"                       # «la vie qu'on vit»: nobody says «il vit la maison» aloud
    if form.replace("’", "'") in _PRONOUNS:
        # «tu» is a preposition for it, and «te» a verb
        return form if tables.made_up(form, lemma, pos) else lemma, "PRON"
    infinitive = tables.present(form, lemma, pos)
    if not infinitive and not tables.made_up(form, lemma, pos):
        return lemma, pos
    noun = re.search(rf"\b{_A_NOUN_NEXT}\s+{re.escape(form)}\b", sentence, re.I)
    verb = not noun and _a_verb(form, sentence)
    if infinitive:
        if _not_a_present(form, sentence):
            return lemma, pos
        if noun or not verb and _zipf(form) > _zipf(infinitive) + _COMMONER:
            return form, "NOUN"                      # «ferme ta porte», «oh merde»
        return infinitive, "VERB"
    ours, bases = _zipf(lemma), tables.bases(form)
    if not noun:                                     # «va te faire foutre»: a noun, but not there
        bases.sort(key=lambda b: b[1] != "VERB" or not (verb or b[0] == form and INFINITIVE.search(form)))
    for base, kind in bases:
        if _zipf(base) < ours - _RARER:
            continue
        if base == form + "r" and (noun or not verb and _zipf(form) > _zipf(base) + _COMMONER):
            return form, "NOUN"                      # «ton téléphone», «en route»: not téléphoner nor router
        if (form.endswith(("es", "as")) and lemma == form[:-1] and base in (lemma + "r", lemma[:-1] + "er")
                and not _of_tu(form, sentence)):
            continue                                 # «les forces», «des tortillas»: not forcer nor tortiller
        return base, kind or pos
    # It is in no table. A verb's ending can be right («kiffé»), and so can a plural's («œuvres»)
    if pos in ("VERB", "AUX"):
        right = ours >= _zipf(form) - _RARER
    else:
        right = lemma == form[:-1] and form[-1] in "sx" and len(lemma) > 2 and ours >= _zipf(form) - _PLURAL_RARER
    return (lemma if right else form), pos


# ---------- what was stored before ----------

def _named(old: str, tables: Tables) -> str:
    """The base a made-up one stands for, or '': «couronn» comes from «couronne»."""
    if " " in old or tables.bases(old):
        return ""
    came = [(z, f) for end in ("e", "es", "s", "x") if (z := _zipf(f := old + end)) >= _zipf(old) + 1]
    for _, form in sorted(came, reverse=True):
        bases = tables.bases(form)
        if bases:
            return bases[0][0]
    return ""


def _of_a_verb(word: str, tables: Tables, own_word) -> str:
    """The infinitive a stored present stands for, or '': «fonce» is foncer, but «bouffe» is food."""
    infinitive = "" if tables.has(word) else tables.present(word, word, "VERB")
    return infinitive if infinitive and _zipf(word) <= _zipf(infinitive) + _COMMONER and not own_word(word) else ""


def _cards(con, tables: Tables) -> dict[str, tuple[str, str]]:
    """{card: (its base, the one its sentence gives it)}, of those under one in no table."""
    from . import nlp
    out = {}
    for cid, word, base, line in con.execute(
            "SELECT id, paraula, lema, frase FROM cards WHERE language='fr' ORDER BY created_at").fetchall():
        if base and " " not in word.strip() and not tables.has(base):
            now = nlp.selection_info(word, line)["lemma"]
            if now and now != base:
                out[cid] = (base.strip().lower(), now)
    return out


def _lines_again(segs: list[dict], tables: Tables) -> bool:
    """Splits again the lines with some made-up base. Did any change?"""
    from . import nlp
    changed = False
    for s in segs:
        if any(t["is_word"] and tables.made_up(t["t"].lower(), t["lemma"], t["pos"]) for t in s.get("tokens") or []):
            now = nlp.tokenize(s["text"])
            changed, s["tokens"] = changed or now != s["tokens"], now
    return changed


# The analysis of a French line in these versions is that of version 7 but for the made-up
# bases. The ones before, and what came after, are done again when the session is opened.
_ALIKE, _TIDY = (5, 6), 7


def _plan(con, tables: Tables, own_word, again: dict) -> tuple[list, dict[str, str], dict[str, str]]:
    """(lines, cards, words) to change: [(session, what it had, what it will have)],
    {card: base} and {stored word: its base}. again: what _cards() gives."""
    from . import db
    lines, said = [], defaultdict(Counter)
    for sid, had, version in con.execute(
            "SELECT id, transcript_json, tok_version FROM sessions WHERE language='fr'").fetchall():
        segs = json.loads(had)
        if version in _ALIKE:
            lines.append((sid, had, json.dumps(segs) if _lines_again(segs, tables) else had))
        for s in segs:
            for t in s.get("tokens") or []:
                if t["is_word"]:
                    said[t["t"].lower()][t["lemma"]] += 1
    bases = {b for n in said.values() for b in n}

    stored = db.word_statuses(con, "fr")
    cards = {cid: now for cid, (_, now) in again.items()}
    words = {base: now for base, now in again.values() if base in stored}
    for w in stored:
        if words.get(w) == w + "r":
            continue                                 # the lines not opened since still have it as their base
        if verb := _of_a_verb(w, tables, own_word):
            words[w] = verb
        elif w in bases:
            words.pop(w, None)                       # some line has it as its base: it is one
        elif w not in words:
            # «personnes»: in every line it is in, its base is another. But not «entre»,
            # which for spaCy is always entrer: it means something by itself
            to = _named(w, tables) or (said[w].most_common(1)[0][0] if w in said and not own_word(w) else "")
            if to and to != w:
                words[w] = to
    return lines, cards, words


def _backup(con, app_dir: Path) -> None:
    """A copy of everything as it was, next to the daily ones and never removed. The
    first time only: after that the daily one is enough."""
    from . import db
    folder = app_dir / "backups"
    if not any(folder.glob("before-french-words-*.db")):
        folder.mkdir(exist_ok=True)
        db.copy_to(con, folder / time.strftime("before-french-words-%Y%m%d.db"))


def tidy(con, app_dir: Path, own_word) -> dict[str, str]:
    """Puts under their real base the French words, cards and lines stored under a made-up
    one. {word it was under: its base}. With nothing to change, it costs next to nothing.
    own_word(w): does a dictionary give that word a meaning of its own?"""
    from . import db, nlp
    tables = Tables.of(nlp._spacy())
    if tables is None:
        return {}
    pending = con.execute("SELECT 1 FROM sessions WHERE language='fr' AND tok_version IN (?,?) LIMIT 1", _ALIKE).fetchone()
    again = _cards(con, tables)
    if not pending and not again and not any(
            _named(w, tables) or _of_a_verb(w, tables, own_word) for w in db.word_statuses(con, "fr")):
        return {}
    lines, cards, words = _plan(con, tables, own_word, again)
    if cards or words or any(had != will for _, had, will in lines):
        _backup(con, app_dir)                        # if it can't be made, nothing is touched
    db.rename_words(con, "fr", lines, cards, words, _TIDY)
    _log.info("French words under their real base: %d words, %d cards", len(words), len(cards))
    return words
