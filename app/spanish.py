"""¿Dice esta frase en español este verbo, aunque vaya conjugado?

La línea traducida es lo que decide qué acepción se resalta: «Me duele la
espalda» dice «doler», y «Quítate los zapatos», «quitarse». Comparar letras no
basta («duele» y «doler» solo comparten la d), así que aquí están los cambios de
los verbos regulares y las raíces de los irregulares más usados. No es un
conjugador: solo tiene que reconocer, entre pocas acepciones, la de la frase.
"""
import re
import unicodedata

_ENDINGS = set("""o as a amos ais an es e emos eis en imos is aba abas abamos abais aban ia ias iamos iais ian
 aste asteis aron i iste io isteis ieron yo yeron ado ada ados adas ido ida idos idas ando iendo yendo
 ara aras aramos arais aran ase ases asen iera ieras ieramos ierais ieran yera yeran iese ieses iesen
 ad ed id""".split())
_FUTURE = "e as a emos eis an ia ias iamos iais ian".split()
_CLITICS = re.compile(r"(?:(?:me|te|se|nos|os)?(?:l[aeo]s?)|me|te|se|nos|os)$")

# Raíces que no salen de la regla, con sus terminaciones
_ROOTS = {
    "tener": "teng tuv tendr", "venir": "veng vin vendr", "poner": "pong pus pondr puest", "salir": "salg saldr",
    "hacer": "hag hic hiz har hech haz", "decir": "dig dic dij dir dich di", "querer": "quis querr",
    "poder": "pud podr", "saber": "sep sup sabr", "caer": "caig cay ca", "traer": "traig traj tra",
    "oír": "oig oy o", "morir": "muert", "volver": "vuelt", "romper": "rot", "abrir": "abiert",
    "escribir": "escrit", "cubrir": "cubiert", "oler": "huel", "andar": "anduv", "caber": "quep cup cabr",
    "valer": "valg valdr", "leer": "ley le", "creer": "crey cre", "reír": "ri re", "ver": "ve vist", "resolver": "resuelt",
}
# Los que cambian enteros. Con sus acentos: «está» es estar, y «esta», no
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


def fold(text: str) -> str:
    """Sin acentos ni mayúsculas, pero con la ñ."""
    out = "".join(c for c in unicodedata.normalize("NFD", text.lower())
                  if not unicodedata.combining(c) or c == "\u0303")
    return unicodedata.normalize("NFC", out)


def _roots(verb: str) -> set[str]:
    """Las raíces del infinitivo (sin acentos): doler → dol, duel; buscar → busc, busqu."""
    root, kind = verb[:-2], verb[-2:]
    out = {root}
    core = root[:-1] if root.endswith(("gu", "qu")) else root       # «seguir»: la que cambia es la e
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
    return out


def _bare(word: str) -> set[str]:
    """La palabra, y sin los pronombres pegados: «quitate» → quita, «ponte» → pon."""
    short = _CLITICS.sub("", word)
    return {word, short} if len(short) >= 2 else {word}


def inflected(word: str, words: set[str]) -> bool:
    """¿Está la palabra, en plural, en femenino o conjugada? «mes» en «meses»."""
    word = word.lower()
    forms = {word, word + "s", word + "es"}
    if word.endswith("z"):
        forms.add(word[:-1] + "ces")
    if word.endswith("o") and len(word) > 3:
        forms |= {word[:-1] + end for end in ("a", "os", "as")}
    if re.search(r"[áéíóú]n$", word):          # «estación» → estaciones
        forms.add(fold(word) + "es")
    return bool(forms & words) or says(word, words)


def is_infinitive(word: str) -> bool:
    return bool(re.fullmatch(r"[^\W\d_]*[aeií]r(?:se)?", word))


def says(verb: str, words: set[str]) -> bool:
    """¿Está este infinitivo, conjugado, entre las palabras de la frase?"""
    verb = verb.lower()
    if verb.endswith("se") and is_infinitive(verb):
        verb = verb[:-2]
    if not is_infinitive(verb):
        return False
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
