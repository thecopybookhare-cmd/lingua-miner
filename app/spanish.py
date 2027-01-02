"""Does this Spanish sentence say this verb, even if conjugated?

The translated line is what decides which sense gets highlighted: «Me duele la
espalda» says «doler», and «Quítate los zapatos», «quitarse». Comparing letters
isn't enough («duele» and «doler» only share the d), so here are the changes of
the regular verbs and the stems of the most used irregular ones. It isn't a
conjugator: it only has to recognise, among a few senses, the one in the sentence.
"""
import math
import re
import unicodedata

# They are in almost any sentence: «a» being there doesn't say «avoir» is «a»
TINY = {"a", "al", "de", "del", "en", "el", "la", "los", "las", "lo", "le", "un", "una", "no", "se", "que", "y", "o",
        "es", "me", "te", "su", "mi", "tu", "por", "con", "si"}
# Same with these verbs: «es» doesn't say «kommen» is «ser», its sixth sense
ANYWHERE = {"ser", "estar", "haber", "tener", "ir", "hacer", "dar", "poder"}
ARTICLE = re.compile(r"^(?:el|la|los|las|un|una) ")
PARTICIPLE = re.compile(r"^[^\W\d_]+[ai]d[oa]s?$")
HAVE = {"he", "has", "ha", "hemos", "habéis", "han", "había", "habías", "habían", "haya", "hayas", "hayan"}
# «Me gusta esa chica»: for «fille», the dictionary has «chico»
PEOPLE = set("""chico hijo hermano amigo niño gato perro primo tío abuelo novio vecino alumno compañero muchacho
 suegro cuñado sobrino nieto esposo médico abogado camarero enfermero cocinero maestro criado loco enano mago
 empleado desconocido extranjero dueño bebito cachorro""".split())
LIGHT = set("""a al de del en con sin por para que qué el la lo los las un una unos unas me te se le les nos os mi mis tu tus su sus
 tener tengo tienes tiene tenemos haber hay hacer hace haces estar estoy estás está están ser soy eres es son ir voy vas va dar da
 poner quedar muy más todo toda todos todas algo alguien cada este esta ese esa""".split())

_ENDINGS = set("""o as a amos ais an es e emos eis en imos is aba abas abamos abais aban ia ias iamos iais ian
 aste asteis aron i iste io isteis ieron yo yeron ado ada ados adas ido ida idos idas ando iendo yendo
 ara aras aramos arais aran ase ases asen iera ieras ieramos ierais ieran yera yeran iese ieses iesen
 ad ed id""".split())
_FUTURE = "e as a emos eis an ia ias iamos iais ian".split()
_CLITICS = re.compile(r"(?:(?:me|te|se|nos|os)?(?:l[aeo]s?)|me|te|se|nos|os)$")

# Stems that don't follow from the rule, with their endings
_ROOTS = {
    "tener": "teng tuv tendr", "venir": "veng vin vendr", "poner": "pong pus pondr puest", "salir": "salg saldr",
    "hacer": "hag hic hiz har hech haz", "decir": "dig dic dij dir dich di", "querer": "quis querr",
    "poder": "pud podr", "saber": "sep sup sabr", "caer": "caig cay ca", "traer": "traig traj tra",
    "oír": "oig oy o", "morir": "muert", "volver": "vuelt", "romper": "rot", "abrir": "abiert",
    "escribir": "escrit", "cubrir": "cubiert", "oler": "huel", "andar": "anduv", "caber": "quep cup cabr",
    "valer": "valg valdr", "leer": "ley le", "creer": "crey cre", "reír": "ri re", "ver": "ve vist", "resolver": "resuelt",
}
# The ones that change entirely. With their accents: «está» is estar, «esta» isn't
_WHOLE = {
    "ser": "soy eres es somos sois son sea seas sean seamos fui fuiste fue fuimos fueron era eras éramos eran sido "
           "siendo seré serás será seremos serán sería serían fuera fueran sé",
    "ir": "voy vas va vamos vais van vaya vayas vayamos vayan ve vete vámonos váyase fui fuiste fue fuimos fueron iba "
          "ibas íbamos iban ido yendo iré irás irá iremos irán iría irían fuera fueran",
    "estar": "estoy estás está estamos estáis están esté estés estén estuve estuvo estuvimos estuvieron estuviera "
             "estaba estabas estábamos estaban estado estando estaré estarás estará estaremos estarán estaría",
    "haber": "he has ha hemos habéis han hay haya hayas hayan hubo hubiera hubiese había habías habían habrá habrán "
             "habría habido habiendo",
    "dar": "doy das da damos dais dan di diste dio dimos dieron dé des den dado dando daba daban daré dará darán "
           "daría dame dale dales danos darle darme darte",
}

# Too short to be told by their stem. «ven» is also «ver», which has its own
_SHORT = {"ven": "venir", "ten": "tener", "pon": "poner", "sé": "saber"}


def fold(text: str) -> str:
    """Without accents or capitals, but keeping the ñ."""
    out = "".join(c for c in unicodedata.normalize("NFD", text.lower())
                  if not unicodedata.combining(c) or c == "\u0303")
    return unicodedata.normalize("NFC", out)


def _roots(verb: str) -> set[str]:
    """The stems of the infinitive (no accents): doler → dol, duel; buscar → busc, busqu."""
    root, kind = verb[:-2], verb[-2:]
    out = {root}
    core = root[:-1] if root.endswith(("gu", "qu")) else root       # «seguir»: the one that changes is the e
    at = max(core.rfind(v) for v in "aeiou")
    if at >= 0:
        change = {"o": ["ue"], "e": ["ie"], "u": ["ue"] if kind == "ar" else []}.get(root[at], [])
        if kind == "ir":
            change = change + {"e": ["i"], "o": ["u"]}.get(root[at], [])
        out |= {root[:at] + new + root[at + 1:] for new in change}
    spell = ({"c": ["qu"], "g": ["gu"], "z": ["c"]} if kind == "ar" else
             {"c": ["z", "zc"], "g": ["j"]}).get(root[-1:], [])
    out |= {r[:-1] + new for r in list(out) for new in spell}
    if kind == "ir" and root.endswith("gu"):
        out |= {r[:-1] for r in list(out)}
    if kind == "ir" and root.endswith("u") and root[-2:] not in ("gu", "qu"):        # «construir»: construyen
        out.add(root + "y")
    return out


def _bare(word: str) -> set[str]:
    """The word, and without attached pronouns: «quitate» → quita, «ponte» → pon."""
    short = _CLITICS.sub("", word)
    return {word, short} if len(short) >= 2 else {word}


def inflected(word: str, words: set[str]) -> bool:
    """Is the word there, plural, feminine or conjugated? «mes» in «meses»."""
    word = word.lower()
    forms = {word, word + "s", word + "es"}
    if word.endswith("z"):
        forms.add(word[:-1] + "ces")
    if word.endswith("o") and len(word) > 3:
        forms |= {word[:-1] + end for end in ("a", "os", "as")}
    if re.search(r"[áéíóú]n$", word):          # «estación» → estaciones
        forms.add(fold(word) + "es")
    return bool(forms & words) or says(word, words)


def related(es: str, word: str) -> bool:
    """Do they start with the same five letters? «perjuicio» and «perjudicar»."""
    return " " not in es and len(es) >= 5 and fold(es)[:5] == fold(word)[:5]


def alike(es: str, word: str) -> bool:
    """Does the word of the line start as this one? «engañado» and «engaña»."""
    need = max(4, math.ceil(0.65 * len(es)))
    return len(word) >= need and word[:need] == es[:need]


def singular(word: str) -> list[str]:
    """What a dictionary may have for it: «luces» → luz, «flores» → flor."""
    if not word.endswith("s"):
        return [word]
    return [word, *([word[:-3] + "z"] if word.endswith("ces") else []), word[:-1], *([word[:-2]] if word.endswith("es") else [])]


def _zipf(word: str) -> float:
    import wordfreq
    return wordfreq.zipf_frequency(word, "es")


_ONLY_PLURAL = set("""gracias ganas celos modales cosquillas deberes vacaciones tijeras esposas bragas narices cojones huevos antes
 afueras novedades víveres prismáticos calzoncillos pantalones alrededores recuerdos saludos felicidades""".split())


def one(word: str) -> str:
    """The singular, if it is a word people say: «deudas» → deuda, but «gafas» and «gracias»."""
    if not word.endswith("s") or len(word) < 4 or word in _ONLY_PLURAL:
        return word
    found = [w for w in singular(word)[1:] if len(w) > 2]
    if word.endswith("nes"):                            # «canciones» → canción; «jóvenes» → joven
        found += [fold(word[:-2]), word[:-4] + "ón"]
    best = max(found, key=_zipf, default=word)
    return best if _zipf(best) >= max(2.5, _zipf(word) - 1) else word


_ORDERS = {"vete": "irse", "vámonos": "irse", "váyase": "irse", "dime": "decir", "dile": "decir", "dinos": "decir", "dígame": "decir"}
_JOINED = re.compile(r"[aeiouáéíóú](?:te|se)$")
_PAST = re.compile(r"(?:[^\W\d_]{2,}[ai]d|[^\W\d_]*(?:puest|[cb]iert|muert|[vd]uelt|scrit))[oa]s?$")


_ONLY_ITSELF = set("abstener adueñar antojar apoderar arrepentir atrever contonear desvivir dignar escabullir esforzar "
                   "fugar inmutar jactar obstinar percatar quejar suicidar".split())


def with_se(verb: str) -> str:
    """«percatar» and «quejar» aren't said without it."""
    return verb + "se" if verb in _ONLY_ITSELF else verb


tidy = with_se                      # what a sense of the dictionary needs before it is shown


def entry(word: str, verb: bool) -> str:
    """A word of a sentence, as a dictionary has it: «apesta» → apestar (if it is a verb),
    «sometidas» → sometido, «hermosos» → hermoso."""
    plain = one(word)
    if _PAST.match(word):
        man = re.sub(r"a$", "o", plain)
        return man if _zipf(man) >= _zipf(plain) - 1 else plain          # «embarazada» stays
    if not verb or is_infinitive(word):
        return plain
    if whole := _ORDERS.get(word) or _SHORT.get(word) or next((v for v, row in _WHOLE.items() if word in row.split()), ""):
        return whole
    could = [v for v in infinitives(word) if not v.endswith("se")]
    if order := _JOINED.search(word):                   # «siéntate» is sentar, and not sentir; «duérmase», dormir
        of_ar = (order[0][0] in "aá") == word.endswith("te")
        could = [v for v in could if v.endswith("ar") == of_ar] or could
    found = max(could, key=_zipf, default="")
    if _zipf(found) < 2 and found not in _ONLY_ITSELF:
        return plain
    itself = _JOINED.search(word) and says(found, {fold(word)[:-2]})      # «quédate» is quedarse; «mate», matar
    return found + "se" if itself else with_se(found)


def infinitives(form: str) -> list[str]:
    """The infinitives it could be a form of, whether they exist or not: «queje» →
    quejar, quejer, quejir. Whoever asks knows which do."""
    out = [v for v in (*_ROOTS, *_WHOLE) if says(v, {form})]
    for w in _bare(fold(form)):
        stems = {w[:-len(end)] for end in _ENDINGS if w.endswith(end)} | {w}
        for old, new in (("ie", "e"), ("ue", "o"), ("ue", "u"), ("i", "e"), ("u", "o")):       # as in _roots, backwards
            stems |= {re.sub(rf"{old}(?=[^aeiou]+u?$)", new, x) for x in stems}
        for old, new in (("qu", "c"), ("gu", "g"), ("zc", "c"), ("c", "z"), ("z", "c"), ("j", "g"), ("g", "gu"), ("uy", "u")):
            stems |= {x[:-len(old)] + new for x in stems if x.endswith(old)}
        out += [w] if is_infinitive(w) else []
        out += [x + end for x in sorted(stems) if len(x) > 1 for end in ("ar", "er", "ir") if says(x + end, {form})]
    return list(dict.fromkeys(out))


def is_infinitive(word: str) -> bool:
    return bool(re.fullmatch(r"[^\W\d_]*[aeií]r(?:se)?", word))


def says(verb: str, words: set[str]) -> bool:
    """Is this infinitive, conjugated, among the words of the sentence?"""
    verb = verb.lower()
    if verb.endswith("se") and is_infinitive(verb):
        verb = verb[:-2]
    if not is_infinitive(verb):
        return False
    if any(_SHORT.get(word) == verb for word in words):
        return True
    if verb in _WHOLE:
        return verb in words or bool(words & set(_WHOLE[verb].split()))
    plain = fold(verb)
    if len(plain) < 4 and verb not in _ROOTS:
        return False
    roots = _roots(plain) | set(_ROOTS.get(verb, "").split())
    for word in words:
        for w in _bare(fold(word)):
            if w.startswith(plain) and w[len(plain):] in ("", *_FUTURE):
                return True
            for r in roots:
                if not w.startswith(r):
                    continue
                rest = w[len(r):]
                if rest in _ENDINGS or (not rest and len(r) >= 3 and w != fold(word)):
                    return True
                if r.endswith("dr") or r in ("har", "dir", "querr", "sabr", "cabr"):
                    if rest in _FUTURE:
                        return True
    return False
