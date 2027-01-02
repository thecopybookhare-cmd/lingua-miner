"""Which word of the translated line stands for the one that was looked up.

The dictionary often lacks the word the translation uses: for «soudés» it only
has «soldar», and the line says «están muy unidos». The translator that comes with
the language can tell which one it is (translate.leaning), and here that word is
turned into what a card would say: «unido», «venirse abajo», «quejarse».
"""
import re

from . import english, forms, languages, nlp, slang, spanish, translate, verbforms, wikdict

_SMALL = set("""a al de del en el la los las lo le les un una unos unas se me te nos os que qué y o con por para su sus mi mis
 tu tus tú yo él muy más no ya sí si esto eso ese esa esta este esos esas estos estas es ha he has han hay""".split())
_SMALL_EN = set("""a an the of to in on at for with by from and or but not no t s m re ve ll d i you he she it we they me him her us them
 my your his its our their this that these those is am are was were be been being do does did have has had will would can could there here
 so very too as if what who how when where why""".split())
_ARTICLES = set("el la los las un una unos unas al del su sus mi mis tu tus este esta ese esa".split())
# Where it was measured. In Portuguese it already missed two out of six by hand
_LANGUAGES = {"ca", "de", "en", "es", "fr"}
_CLITICS = {"me", "te", "se", "nos", "os"}
# On their own they don't say what happens: «se ha venido abajo», «darle vueltas»
_LIGHT = ("dar", "echar", "hacer", "poner", "tener", "venir", "volver", "quedar", "llevar", "tomar", "ir")
_GOING = ("ir", "tener")                # «va a», «tenemos que». Not «volví a»: that is what «recommencer» says
_AUXILIARY = ("ser", "estar", "haber")
_PARTICIPLE = re.compile(r"(?:[ai]d|[^aeiou]t|ch|[^aeiou]s)[oa]s?$")
_NOUN, _ADJ, _VERB = 1, 2, 4
_BIT = {"noun": _NOUN, "name": _NOUN, "n": _NOUN, "np": _NOUN, "adj": _ADJ, "verb": _VERB, "vblex": _VERB}
_VOCABULARY: dict = {}       # (language, base) -> (bidix, WikDict, {Spanish word: what it can be})


class Said:
    """The counterpart, with its place in the translated line."""

    def __init__(self, words: list[tuple[str, float]], at: int):
        self.words, self.lean, self.at = [w for w, _ in words], [x for _, x in words], at
        self.word = self.words[at]


def find(selection: str, sentence: str, line: str) -> Said | None:
    """None if nothing stands out, or if the translator left the word as it was."""
    small = _SMALL if languages.base_code() == "es" else _SMALL_EN
    words = translate.leaning(sentence, selection, line, small) if languages.active_code() in _LANGUAGES else []
    at = max((i for i, (w, _) in enumerate(words) if w not in small), key=lambda i: words[i][1], default=None)
    if at is None or words[at][1] < 1 or re.search(rf"\b{words[at][0]}\b", sentence, re.I):
        return None
    return Said(words, at)


# In the languages where it was measured. French needs «ne» or «pas»; «rien» and «jamais» come with «ne»
_NO = {"fr": "ne n' n pas non rien jamais personne aucun aucune sans ni plus", "ca": "no mai res cap ningú sense ni tampoc gens",
       "en": "not n't no never nothing nobody none without nor neither cannot don't can't won't",
       "es": "no ni nunca jamás nada nadie ninguno ninguna ningún sin tampoco",
       "de": "nicht kein keine keinen keinem keiner nie niemals nichts niemand ohne weder noch nein"}
_BETWEEN = _CLITICS | {"lo", "la", "le", "los", "las", "les", "he", "ha", "has", "han", "hay", "está", "estás", "esté", "estés", "es", "eres", "seas",
                       "sea", "muy", "tan", "más"}


_BETWEEN_EN = {"be", "been", "being", "a", "an", "the", "so", "very", "to", "too", "any", "that", "really", "get", "feel"}


def turned_round(sentence: str, line: str, said: str) -> bool:
    """Is it what the line denies, when the original denies nothing? «Rassurez-vous» → «No te
    preocupes»: taken from there, the word would mean its opposite."""
    never = set(_NO.get(languages.active_code(), "").split())
    if not never or never & set(re.findall(r"[^\W\d_]+(?:['’]t\b)?|n['’]t\b", sentence.lower().replace("’", "'"))) or "n't" in sentence.replace("’", "'"):
        return False
    words = re.findall(r"[^\W\d_]+|[.,;:!?¡¿…]", line.lower())
    at = words.index(said.lower()) if said.lower() in words else -1
    into_english = languages.tongue() is english
    while at > 0 and words[at - 1] in (_BETWEEN_EN if into_english else _BETWEEN):
        at -= 1
    return at > 0 and words[at - 1] in (("not", "t", "no", "never", "without", "cannot") if into_english else ("no", "ni", "nunca", "sin"))


def _verb(word: str, verbs) -> str:
    return next((v for v in verbs if spanish.says(v, {word})), "")


def _vocabulary(book) -> dict[str, int]:
    """The words the dictionaries of the language translate into, with their parts of
    speech. In English, those of two words too: "wake up" is a verb."""
    key, files = wikdict._key(), wikdict.signature()
    had = _VOCABULARY.get(key)
    if had and had[0] is book and had[1] == files:
        return had[2]
    kinds: dict[str, int] = {}
    for es, pos in [*book.translations(), *wikdict.all_translations()]:
        if es.count(" ") <= (languages.tongue() is english):
            kinds[es] = kinds.get(es, 0) | _BIT.get(pos, 0)
    _VOCABULARY[key] = book, files, kinds
    return kinds


def _infinitive(said: Said, known: dict[str, int]) -> str:
    """«me acuerdo» → acordarse; "" if no dictionary has such a verb."""
    found = [v for v in spanish.infinitives(said.word) if (known.get(v, 0) | known.get(v + "se", 0)) & _VERB]
    if not found:
        return ""
    verb = max(found, key=len)           # «vístete» is vestir, and not «ver»
    before = said.words[said.at - 1] if said.at else ""
    itself = (before == "se" or (before, said.word[-1]) in (("me", "o"), ("te", "s"))
              or before == "nos" and said.word.endswith("mos") or re.search(r"[aeiour][ts]e$", said.word))
    return verb + "se" if verb + "se" in known and (itself or verb not in known) else spanish.with_se(verb)


_BEING = set("be am is are was were been being m re s have has had ve do does did done will would can could may might should must ll d".split())
_LIGHT_EN = set("get gets got getting make makes made making take takes took taking go goes went going give gives gave put puts come comes came keep kept let lets".split())
_PARTICLES = set("up out off down away back over on in along around through".split())
_ARTICLES_EN = set("a an the my your his her its our their this that these those some any no every".split())


def _in_english(said: Said, kind: str, known: dict[str, int]) -> str:
    """sense(), in English: "realized" → realize, "woke up" → wake up, "knives" → knife."""
    word, before = said.word, said.words[said.at - 1] if said.at else ""
    after = said.words[said.at + 1] if said.at + 1 < len(said.words) else ""

    def may_be(w: str, bit: int) -> bool:                    # half of the rows don't say what they are
        return w in known and (not known[w] or bool(known[w] & bit))
    if word in _BEING:
        return ""
    noun = next((w for w in english.singular(word)[::-1] if may_be(w, _NOUN)), "")
    if kind != "verb":
        return {"noun": noun, "name": noun, "adj": word if may_be(word, _ADJ) else ""}.get(kind, "")
    verb = next((v for v in english.infinitives(word) if may_be(v, _VERB)), "")
    if after in _PARTICLES and (phrase := f"{verb or word} {after}") in known:
        return phrase
    if word in _LIGHT_EN or before in _ARTICLES_EN and noun:
        return ""
    return verb


def sense(said: Said, kind: str, book) -> str:
    """What the card would say, or "" if it can't be a word of this kind: a noun
    that turned into a verb is another way of saying the whole sentence."""
    if languages.tongue() is english:
        return _in_english(said, kind, _vocabulary(book))
    word, words, at, known = said.word, said.words, said.at, _vocabulary(book)
    if _verb(word, _AUXILIARY):
        return ""
    noun = "" if spanish.is_infinitive(word) else next((w for w in spanish.singular(word) if known.get(w, 0) & _NOUN), "")
    adj = next((w for w in (re.sub("(?:as?|os)$", "o", word), *spanish.singular(word)) if known.get(w, 0) & _ADJ), "")
    before = words[max(0, at - 2):at] or [""]
    if kind != "verb":                   # «una chiflada» is one, but not «la chica pelirroja»
        noun = noun or (adj if before[-1] in _ARTICLES else "")
        return {"noun": noun, "name": noun, "adj": adj}.get(kind, "")
    # «va a atacarnos», «tenemos que cerrar»: what it says is the second verb
    first = at if _verb(word, _GOING) else next((i for i in range(max(0, at - 2), at) if _verb(words[i], _GOING)), None)
    if first is not None and words[first + 1:first + 2] and words[first + 1] in ("a", "que") and len(words) > first + 2:
        if (then := _infinitive(Said([(w, 0.0) for w in words], first + 2), known)) and re.search(r"[aeií]r(?:[mts]e|[nl]?[oe]s?|l[aoe]s?)?$", words[first + 2]):
            return then.removesuffix("se")
    participle = bool(_PARTICIPLE.search(word))
    for i in range(max(0, at - 2), at):
        if (light := _verb(words[i], _LIGHT)) and (noun and not participle or light == "dar" or said.lean[i] >= .5):
            return " ".join([light + "se" * ("se" in words[max(0, i - 2):i]), *words[i + 1:at + 1]])
    if light := _verb(word, _LIGHT):
        last = next((i for i in range(at + 1, min(at + 4, len(words))) if said.lean[i] >= .5 and words[i] not in _SMALL), 0)
        itself = "se" * ("se" in before)
        if last:
            return " ".join([light + itself, *words[at + 1:last + 1]])
        return light if light in ("venir", "volver") and not itself else ""
    if participle and not any(_verb(w, ("haber",)) for w in before) and (adj or _infinitive(said, known)):
        return adj or re.sub(r"[oa]s?$", "o", word)
    if noun and (before[-1] in _ARTICLES or before[-1] == "de" or word.endswith("s") and before[-1] not in _CLITICS):
        return ""
    return _infinitive(said, known)


def readings(selection: str, sentence: str, key: str, pos: str) -> list[tuple[str, str]]:
    """Other dictionary words the form can be, with their part of speech: «caus»
    is the plural of «cau» and also of the verb «caure»; «dépêche», «se dépêcher»."""
    form, french = selection.strip().lower(), languages.active_code() == "fr"
    if verbforms.sure(form) and key in verbforms.infinitives(form):
        return []
    out = [(re.sub(r"\d+$", "", lemma.lower()), p) for lemma, p in forms.lookup(form)]
    out += [(v, "VERB") for v in (*verbforms.infinitives(form), *wikdict.verbs_of(form), *slang.infinitives(form))]
    if french:
        if pos == "PROPN" or re.search(rf"\b(?:[mts]e |[mts]['’]|nous |vous ){re.escape(form)}\b", sentence, re.I):
            verbs = [v for v, p in [*out, (key, pos), (form, "VERB")] if p == "VERB"]
            out = [(("s'" if v[0] in "aeiouéèêhy" else "se ") + v, "VERB") for v in verbs] + out
        if re.search(r"(?:é|ée|és|ées)$", form):
            out.append((re.sub(r"e?s?$", "", form), "ADJ"))
    out += nlp.other_lemmas(selection, sentence)
    return [x for x in dict.fromkeys(out) if x != (key, pos)]
