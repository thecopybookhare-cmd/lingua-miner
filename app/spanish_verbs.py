"""The Spanish verbs spaCy doesn't see.

Its small model is built from news. At the start of a sentence it takes «Quiero»
or «Dime» for proper nouns, and with an attached pronoun it makes up the lemma
(«tráemir») or leaves the form as is («hazlo»). Here they are fixed from the
form, without a dictionary: a table of the most often said irregular ones, and
the pronoun rules. An infinitive is valid if it exists and isn't much rarer than
the word: «suerte» isn't «suer» with «te»."""
import re
from functools import lru_cache

_VERBS = {f: inf for inf, row in {
    "ser": "soy eres es somos sois son eras éramos seas sean seamos", "estar": "estoy estás está estamos están estuve estuvo esté estés estén",
    "haber": "hemos había hubo hubiera habrá habría haya", "ir": "voy vas va vamos vais van iba ibas iban vaya vayas vayan vayamos",
    "tener": "tengo tienes tiene tenemos tienen tuve tuvo tuvieron tendré tendrá tendría ten tenga tengas tengan tengamos",
    "venir": "vengo vienes viene vienen vine vinieron vendré vendrá vendría ven venga vengas vengan vengamos",
    "poner": "pongo pones pone ponen puse puso pusieron pondré pondrá pon ponga pongas pongan pongamos",
    "salir": "salgo sale salen saldré saldrá salga salgas salgan salgamos",
    "hacer": "hago haces hace hacen hice hiciste hizo hicieron haré harás hará haría haz haga hagas hagan hagamos",
    "decir": "digo dices dice dicen dije dijiste dijo dijeron diré dirás dirá diría diga digas digan digamos",
    "traer": "traigo traes trae traen trajiste trajo trajeron traiga traigas traigan",
    "saber": "sabes sabe sabemos saben supe supo sabré sabrá sepa sepas sepan",
    "poder": "puedo puedes puede podemos pueden pude pudo pudieron podré podrá podría podrías podemos pueda puedas puedan",
    "querer": "quiero quieres quiere queremos quieren quise quiso quisiera querría quiera quieras quieran",
    "dar": "doy das dio dieron", "ver": "veo ves vio vieron vea veas vean veamos", "creer": "creo crees cree creemos creen",
    "oír": "oigo oyes oye oyen oiga oigas oigan", "caer": "caigo caes cae caen caiga", "reír": "rie ríe ríes ríen",
    "seguir": "sigo sigues sigue siguen siga sigas sigan", "pedir": "pido pides pide piden pida pidas", "conocer": "conozco conoces conozca",
    "sentir": "siento sientes sienten", "volver": "vuelvo vuelves vuelve vuelven vuelva vuelvas", "morir": "muero muere murió",
    "pensar": "pienso piensas piensa piensan", "dormir": "duermo duermes duerme duermen", "jugar": "juegas juega juegan",
    "entender": "entiendo entiendes entiende entienden", "recordar": "recuerdas recuerda", "empezar": "empiezas empieza empiezan",
}.items() for f in row.split()}
# Pronouns always go in this order: «díselo», «quítatelo», «poneos»
_CLITICS = "(?=.)(?:se)?(?:te|os)?(?:me|nos)?(?:l[oae]s?)?"
_NOT_VERBS = set("pésame cábala cábalas pétalo pétalos óvalo óvalos órale píxeles ángelo".split())
# One-syllable commands take no accent with one pronoun: «hazlo», «dime»
_SHORT = {"haz": "hacer", "di": "decir", "da": "dar", "pon": "poner", "ten": "tener", "ven": "venir"}
_ORDERS = {"crea": "creer", "crean": "creer"}        # «créame» isn't from crear
_SHORT_INF = {"ver", "ser", "dar", "ir"}             # the others («par», «mar») aren't verbs
_PLAIN = str.maketrans("áéíóú", "aeiou")
_FLOOR, _RARER = 2.0, .5


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "es")


def _stems(stem: str) -> list[str]:
    """The stem and the one the infinitive would have: «sient» and «sent», «busqu» and
    «busc»."""
    out = [stem]
    for a, b in (("ie", "e"), ("ue", "o"), ("ue", "u"), ("i", "e"), ("u", "o")):
        out.append(re.sub(rf"{a}(?=[^aeiou]+(?:u)?$)", b, stem))
    for a, b in (("qu", "c"), ("gu", "g"), ("c", "z")):
        out += [re.sub(rf"{a}$", b, s) for s in out[:6]]
    return list(dict.fromkeys(out))


def _infinitive(stem: str, groups: tuple[tuple[str, ...], ...], word: str) -> str:
    """The first infinitive that exists: going by endings and, within each, trying
    the stem as it is first."""
    floor = max(_FLOOR, _zipf(word) - _RARER)
    for ends in groups:
        for s in _stems(stem):
            best = max((s + e for e in ends), key=_zipf)
            if _zipf(best) >= floor:
                return best
    return ""


def _split(word: str) -> str:
    """The infinitive of a verb with attached pronouns, or ""."""
    if word in _NOT_VERBS:
        return ""
    # From the shortest pronoun to the longest: «verte» is «ver» with «te»
    cuts = [(word[:n], word[n:]) for n in range(len(word) - 2, 1, -1) if re.fullmatch(_CLITICS, word[n:])]
    for base, pron in cuts:
        if base.translate(_PLAIN) in _SHORT and pron != "os":      # «dámelo» does take one: there are two
            return _SHORT[base.translate(_PLAIN)]
    for base, pron in cuts:
        plain = base.translate(_PLAIN)
        if word.endswith("os") and pron.endswith(("os", "nos")) and plain not in _SHORT_INF \
                and not pron.startswith("l") and _zipf(word[:-1]) >= _FLOOR:
            continue                                   # «primeros», «internos»: there is «primero»
        if plain.endswith(("ar", "er", "ir")):
            if plain in _SHORT_INF:
                return plain
            best = max((plain, base), key=_zipf)
            if len(re.findall("[aeiou]+", plain)) + plain.endswith(("eer", "aer", "oir", "eir")) > 1 \
                    and _zipf(best) >= max(_FLOOR, _zipf(word) - _RARER):
                return best
        if base == plain:
            continue                                   # the rest always take an accent
        if len(plain) > 2 and (plain in _VERBS or plain + "s" in _VERBS and pron == "nos"):
            return _VERBS.get(plain) or _VERBS[plain + "s"]      # «vámonos»: vamos + nos
        if plain in _ORDERS:
            return _ORDERS[plain]
        if plain.endswith("ando"):
            found = _infinitive(plain[:-4], (("ar",),), word)
        elif re.search("[iy]endo$", plain):
            found = _infinitive(plain[:-5], (("er", "ir", "ír"),), word)
        else:
            # «calla», «come» (tú); «calle», «coma» (usted, with «se»); with -n,
            # ustedes; with -mos, nosotros, which before «nos» drops the s
            stem = re.sub("(?:n|mos?)$", "", plain) if pron.startswith(("se", "me", "nos", "l")) else plain
            tu = {"a": (("ar",), ("er", "ir")), "e": (("er", "ir"), ("ar",))}.get(stem[-1:])
            if not tu or len(stem) < 3:
                continue
            found = _infinitive(stem[:-1], tu[::-1] if pron == "se" or stem != plain else tu, word)
        if found:
            return found
    return ""


# After these it is a noun: «una pregunta». And after «la», only if the line says nothing else: «la cuenta, por favor»
_ITS_NOUN = set("un una unos unas el mi tu su mis tus sus nuestra nuestro este esta ese esa del al otra otro ningún ninguna qué".split())
_MAYBE_NOUN = {"la", "los", "las"}
_AROUND = ("", ",", ".", "¡", "¿", "!", "?", "…", "...", "-", "—", ":", ";", '"', "«", "»")
_WHO = {"yo", "tú", "usted", "ustedes", "ellos", "ellas", "nosotros", "vosotros", "vos", "ella"}
# After an order or a verb, and not after a noun: «suelta el arma», «trabajo en un banco»
_OF_A_VERB = set("el la los las un una unos unas mi tu su mis tus sus eso esto esa ese este esta al a en con me te lo que "
                 "dos tres cuatro cinco diez veinte cien mil mucho mucha muchos muchas algo nada".split())
_NEITHER = set("para como sobre entre nada casi puesto hecho dicho visto escrito abierto roto muerto vuelto cubierto suelto frente solo sola junto junta días".split())
_TO_ONESELF = {"me", "te", "se", "nos", "os", "le", "les"}
_WENT = set("fui fuiste fue fuimos fuisteis fueron fuera fueras fueran fuéramos fuese fueses fuesen".split())


def _everyday(kind: str, word: str) -> bool:
    """Is it one of the nouns or adjectives of every day?"""
    tries = (word, word[:-1] if word.endswith("s") else word, word[:-2] if word.endswith("es") else word)
    return any(t in _book(kind) or kind == "adj" and t.endswith("a") and t[:-1] + "o" in _book(kind) for t in tries)


@lru_cache
def _book(kind: str) -> frozenset[str]:
    from . import spanish_words
    rows = [row.partition(" = ")[0] for k in {kind, ""} for row in spanish_words.WORDS[k].strip().splitlines()
            if k == kind or kind == "verb" and re.search("[aei]r(?:se)?$", row.partition(" = ")[0])]
    return frozenset(w.removesuffix("se") if kind == "verb" else w for w in rows)


def _everyday_verb(word: str) -> str:
    """The verb of every day it is a form of, or ""; an infinitive or a participle doesn't count."""
    from . import spanish
    if re.search(r"(?:[aeií]r|[aií]d[oa]s?|(?:[^maeín]|[^ro]n)os)$", word) and word != "sos" or word in _NEITHER:
        return ""
    if known := _VERBS.get(word) or _split(word):
        return known
    if len(word) < 3:                        # «ui» is not «oír»
        return ""
    return max((v for v in spanish.infinitives(word) if v in _book("verb")), key=lambda v: _alike(v, word), default="")


def _alike(infinitive: str, word: str) -> tuple[int, float]:
    """«Crees» is from creer and not from crear, which is as usual."""
    from . import spanish
    same = next((i for i, (a, b) in enumerate(zip(infinitive, spanish.fold(word), strict=False)) if a != b), len(infinitive))
    return same, _zipf(infinitive)


def _conjugated(word: str, floor: float) -> str:
    """The infinitive that is conjugated like this, if it is a word people say: «arrepiento» → arrepentir."""
    from . import spanish
    return max((v for v in spanish.infinitives(word) if _zipf(v) >= floor and _is_a_verb(v)), key=lambda v: _alike(v, word), default="")


def _is_a_verb(infinitive: str) -> bool:
    """«Homer», «primer» and «cher» end like one, but nobody says «homiendo»."""
    stem, end = infinitive[:-2], infinitive[-2:]
    return max(_zipf(stem + e) for e in (("ado", "ando") if end == "ar" else ("ido", "ído", "iendo", "yendo"))) >= 1.5


def _in_its_line(word: str, lemma: str, pos: str, before: str, after: str, sentence: str) -> tuple[str, str] | None:
    """What the words beside it say it is, or None."""
    verb = pos in ("VERB", "AUX")
    if word in _WENT and lemma in ("ir", "ser"):
        if before in _TO_ONESELF | {"adónde", "dónde"}:
            return "ir", "VERB"
        near = re.split(rf"\b{word}\b", sentence.lower(), maxsplit=1)[-1]
        to = re.match(r"(?:\s+\w+){0,2}?\s+(?:al?|hacia|hasta)\b(?!\s+las?\s+(?:un|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|\d))", near)
        if lemma == "ir" and sentence and not to and after not in ("de", "con", "por", "para", *_AROUND):
            return "ser", "AUX"
        if lemma == "ser" and after in ("a", "al", "hacia", "hasta") and to:
            return "ir", "VERB"
    if word == "sé" and before in _AROUND and after and _everyday("adj", after):
        return "ser", "AUX"
    if verb and (before in _ITS_NOUN or before in _MAYBE_NOUN and re.match(rf"\W*{before}\s+{word}\s*(?:[,.!?…]|$|de\b|del\b)", sentence.lower())) \
            and not re.search(r"(?:[aeií]r|[aeií][sz]?te|nd[oó])$", word) and _everyday("noun", word):
        return (word[:-1] if word.endswith("s") and _everyday("noun", word[:-1]) else word), "NOUN"
    if pos in ("NOUN", "PROPN", "ADJ", "X") and (found := _everyday_verb(word)):
        noun, adj = _everyday("noun", word), _everyday("adj", word)
        if before in _WHO and after != "de" or before in ("qué", "cómo", "cuándo", "dónde", "cuánto") and after in _WHO:
            return found, "VERB"             # «tú flipas», «¿qué pintas tú aquí?»
        starts = before in _AROUND or before in ("no", "ya", "y", "pero") and bool(re.match(rf"\W*{before}\s+{word}\b", sentence.lower()))
        if starts and (not noun and not adj or after in _OF_A_VERB or before == "ya" and word.endswith("o")):
            return found, "VERB"             # «¡Suelta el arma!», «ya bajo»
    if pos in ("NOUN", "PROPN", "ADJ", "X") and before in _TO_ONESELF and (found := _conjugated(word, 2.5)):
        return found, "VERB"
    return None


def correct(form: str, lemma: str, pos: str, before: str = "", after: str = "", sentence: str = "") -> tuple[str, str]:
    """(lemma, part of speech) of a subtitle word, corrected if it is a misread
    verb; otherwise, the ones it came with. before, after: the words beside it, in lowercase."""
    word, verb = form.lower(), pos in ("VERB", "AUX")
    named = form[:1].isupper() and before not in ("", ".", "!", "?", "¡", "¿", "…", "...", "-", "—", ":", '"', "«")
    if sentence and not named and (found := _in_its_line(word, lemma, pos, before, after, sentence)):
        return found
    if word in ("buenos", "buenas") and pos == "PROPN":
        return "bueno", "ADJ"
    if word in _VERBS:
        good = lemma.endswith(("ar", "er", "ir", "ír")) and _zipf(lemma) >= _FLOOR
        if (verb and not good) or (not verb and (form[:1].isupper() or pos in ("INTJ", "X"))):
            return _VERBS[word], "VERB"
        return lemma, pos
    if word == "vete":
        return "ir", "VERB"
    if found := _split(word):
        return found, "VERB"
    if verb and not _conjugates(lemma, word) and (found := _conjugated(word, max(2.0, _zipf(word) - 2))):
        return found, pos                    # «arrepientir», «atreves», and «echo» from «acer»
    return lemma, pos


def _conjugates(lemma: str, word: str) -> bool:
    """Does that verb exist, and is the word one of its forms?"""
    from . import spanish
    return lemma in ("ser", "ir", "haber", "estar") or spanish.is_infinitive(lemma) and _zipf(lemma) >= _FLOOR and spanish.says(lemma, {word})
