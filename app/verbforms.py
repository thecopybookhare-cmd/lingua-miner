"""Verbs the analyser hasn't seen as verbs.

The small spaCy models are built from news, where hardly anyone gives orders:
«Ferme la porte», «Mach das Licht aus» or «Posa't la jaqueta» come out as a
proper noun or a noun, and the window showed «firme» and «pose». In series it is
what gets said most. Here the form and what sits next to it are looked at, and
infinitives are proposed; the caller keeps the first one that is in the
dictionary as a verb.

It is only for looking the word up. The key under which it is stored as known is
still the usual lemma: changing it would leave the earlier ones without their
mark.
"""
import re

from . import forms, languages, nlp

# ---------- French ----------

# The forms you don't get by removing the ending. With "+", also those of the
# verbs with a prefix: revenir, comprendre, promettre…
_FR = {
    "être": "sois soyez soyons étais était étaient", "avoir": "ai as avons avez avais avait avaient aie ayez",
    "aller": "vais vas va allons allez vont", "faire": "fais fait faisons faites font", "dire": "dis dit disons dites",
    "mettre": "mets met mettons mettez mettent", "prendre": "prends prend prenons prenez prennent",
    "venir": "viens vient venons venez viennent", "tenir": "tiens tient tenons tenez tiennent",
    "vouloir": "veux veut voulons voulez veulent voulais voulait", "pouvoir": "peux peut pouvons pouvez peuvent pouvais",
    "devoir": "dois doit devons devez doivent devais", "savoir": "sais sait savons savez savent sache sachez",
    "voir": "vois voit voyons voyez voient", "croire": "crois croit croyez croient", "boire": "bois boit buvez boivent",
    "attendre": "attends attend attendons attendez", "entendre": "entends entend entendez", "rendre": "rends rend rendez",
    "vendre": "vends vend vendez", "perdre": "perds perd perdez", "répondre": "réponds répond répondez",
    "descendre": "descends descend descendez", "sortir": "sors sort sortons sortez", "partir": "pars part partons partez",
    "dormir": "dors dort dormez", "sentir": "sens sent sentez", "mentir": "mens ment mentez", "servir": "sers sert servez",
    "courir": "cours court courez", "ouvrir": "ouvre ouvres ouvrez", "asseoir": "assieds assied asseyez asseyons",
    "taire": "tais tait taisez", "foutre": "fous fout foutez", "lire": "lis lit lisez", "écrire": "écris écrit écrivez",
    "suivre": "suit suivez", "connaître": "connais connaît connaissez", "finir": "finis finit finissez finissons",
    "rire": "ris rit riez", "vivre": "vis vit vivez", "mourir": "meurs meurt mourez", "jeter": "jette jettes",
    "appeler": "appelle appelles", "lever": "lève lèves", "acheter": "achète achètes", "emmener": "emmène emmènes",
}
_FR_PREFIX = {"venir": "re de sou pré", "tenir": "re ob main appar", "prendre": "com ap re sur", "mettre": "per re pro ad",
              "faire": "re", "dire": "re", "voir": "re", "partir": "re", "sentir": "res", "dormir": "en", "perdre": ""}
_FR_WORDS = {f: inf for inf, row in _FR.items() for f in row.split()}
_FR_WORDS |= {p + f: p + inf for inf, ps in _FR_PREFIX.items() for p in ps.split() for f in _FR[inf].split()}
# Forms in the table that are something else first: valid only after their subject
_FR_OTHER = set("as a ai font fait dit part cours court sens sent sort bois lis vis ris mens sers met".split())
_FR_AFTER = (r"(?:\s?-\s?(?:moi|toi|le|la|les|lui|leur|nous|vous|y|en)\b"
             r"|\s+(?:l['’]|d['’]?abord\b|(?:ta|ton|tes|ma|mon|mes|sa|son|ses|la|le|les|un|une|des|du|ce|cet|cette|ces|ça|pas|"
             r"plus|jamais|ici|là|moi|tout|bien|vite|attention|donc|juste|voir)\b"
             r"|de\s+(?:me|te|se|\w{2,}(?:er|ir|re))\b|d['’]\w+(?:er|ir|re)\b|[mts]['’]))")

# ---------- German ----------

_DE = {"wissen": "weißt wisst wusste wusstest", "können": "kann kannst könnt konnte konntest", "müssen": "muss musst müsst musste",
       "dürfen": "darf darfst dürft durfte", "mögen": "mag magst mögt mochte", "wollen": "willst wollt wollte wolltest",
       "sollen": "soll sollst sollte solltest", "sehen": "siehst sieht sieh sah", "geben": "gib gibst gibt gab",
       "nehmen": "nimm nimmst nimmt nahm", "lassen": "lass lasst lässt ließ", "haben": "hast hatte hattest",
       "essen": "iss isst", "helfen": "hilf hilfst hilft", "sprechen": "sprich sprichst spricht", "lesen": "lies liest",
       "tun": "tust tut", "vergessen": "vergiss vergisst", "treffen": "triff triffst trifft", "werfen": "wirf wirfst wirft",
       "sein": "bist wart seid warst", "werden": "wirst wird wurde wurdest wurdet würdest würdet", "halten": "hältst hält", "schlafen": "schläfst schläft",
       "fahren": "fährst fährt", "laufen": "läufst läuft", "gefallen": "gefällst gefällt", "scheißen": "geschissen"}
_DE_WORDS = {f: inf for inf, row in _DE.items() for f in row.split()}
# Said on their own («Komm.», «Warte!») they are taken for nouns
_DE_ORDERS = {"komm": "kommen", "geh": "gehen", "bleib": "bleiben", "hör": "hören", "warte": "warten", "schau": "schauen",
              "guck": "gucken", "sag": "sagen", "mach": "machen", "zeig": "zeigen", "trink": "trinken", "steh": "stehen",
              "setz": "setzen", "lauf": "laufen", "schlaf": "schlafen", "hol": "holen", "pass": "passen", "glaub": "glauben"}
_DE_WITH_ZU = re.compile(r"(?!hinzu|dazu|herzu)([^\W\d_]{2,}?)zu([^\W\d_]{2,}en)")
_DE_PARTS = set("auf aus an ab zu mit ein weg los vor nach um her hin zurück zusammen fest bei durch weiter hoch runter raus "
                "rein rauf rüber vorbei heim".split())
_DE_AFTER = set("dir dich mir mich uns euch ihn ihm ihr es sie das die den dem dein deine deinen mein meine meinen ein eine einen "
                "bitte doch mal endlich nicht jetzt schnell hier her du sofort einfach ruhig kurz bloß ja lieber".split()) | _DE_PARTS

# ---------- Catalan ----------

_CA = {"tens": "tenir", "vols": "voler", "surts": "sortir", "fes": "fer", "vés": "anar", "digues": "dir"}
_CA_BEFORE = set("el la els les un una uns unes dels als pels aquest aquesta aquests aquestes molts tants quins els meus teus seus "
                 "dos tres".split())
_CA_AFTER = (r"(?:['’](?:t|m|l|ls|ns|n|s)\b|-(?:me|te|li|lo|la|los|les|nos|ne|hi|ho|vos)\b"
             r"|\s+(?:el|la|els|les|l['’]|un|una|uns|unes|això|aquí|que|bé|més|ja|aquest|aquesta)(?:\b|(?<=['’])))")

_START = r"(?:^|[.!?…,;:—–\"“”«»(]|\s-)\s*(?:-\s*)?"
_WORD = re.compile(r"[^\W\d_]+")


def _starts(word: str, sentence: str, lead: str = "", after: str = "") -> bool:
    """Does it start the sentence, or what comes after a comma?"""
    return bool(re.search(rf"{_START}{lead}{re.escape(word)}(?![\w]){after}", sentence, re.I))


def _french(word: str, sentence: str, lemma: str, pos: str) -> list[str]:
    known = _FR_WORDS.get(word)
    subject = nlp.after_subject(word, sentence)
    regular = [word[:-len(end)] + "er" for end in ("ent", "ons", "ez", "es", "e")
               if word.endswith(end) and len(word) > len(end) + 1]
    if pos in ("VERB", "AUX"):
        return [] if lemma.endswith(("er", "ir", "re", "ïr")) else ([known] if known else regular)
    if subject:
        return [known] if known else regular
    # «Mets ton manteau», «Arrête de crier», «T'en fais pas»
    lead = r"(?:(?:et|allez|bon|alors|mais|ne|va|t['’]en)\s+|n['’]|t['’])?"
    if known and word not in _FR_OTHER and _starts(word, sentence, lead):
        return [known]
    return regular if not known and _starts(word, sentence, lead, _FR_AFTER) else []


def _clause(word: str, sentence: str) -> tuple[list[str], int]:
    """The words of the stretch between commas and the word's position in it."""
    for part in re.split(r"[.!?…,;:]", sentence):
        words = [w.lower() for w in _WORD.findall(part)]
        if word in words:
            return words, words.index(word)
    return [], -1


def _german(word: str, sentence: str, lemma: str, pos: str) -> list[str]:
    words, at = _clause(word, sentence)
    if at < 0:
        return []
    known, verb = _DE_WORDS.get(word), pos in ("VERB", "AUX")
    if not verb and at == 0:
        known = known or _DE_ORDERS.get(word)
    if (joined := _DE_WITH_ZU.fullmatch(word)) and lemma == word:       # «klarzukommen» is «klarkommen»
        import wordfreq
        whole = "".join(joined.groups())
        return [whole] if wordfreq.zipf_frequency(whole, "de") > max(1.5, wordfreq.zipf_frequency(word, "de") - .5) else []
    if word in _DE_PARTS and at:
        # «Steh endlich auf!»: tapping «auf» is also getting up
        if not (at == len(words) - 1 or words[at + 1] == "zu"):
            return []
        first = words[0]
        whole = [word + i for i in ([_DE_WORDS[first]] if first in _DE_WORDS else nlp._infinitive_guesses(first, first))]
        return whole if words[1] in _DE_AFTER else []
    if known:
        found = [known]
    elif verb:
        return []
    elif at == 0 and len(words) > 1 and words[1] in _DE_AFTER and pos not in ("DET", "PRON", "ADP", "SCONJ", "CCONJ"):
        found = nlp._infinitive_guesses(word, word)
    else:
        return []
    part = next((w for i, w in enumerate(words[at + 1:], at + 1)
                 if w in _DE_PARTS and (i == len(words) - 1 or words[i + 1] == "zu")), "")
    whole = [part + v for v in found] if part else []
    if known and lemma == known:
        return []
    return whole + found


def _catalan(word: str, sentence: str, lemma: str, pos: str, capital: bool) -> list[str]:
    if pos in ("VERB", "AUX"):
        return []
    before = re.search(rf"([^\W\d_]+)['’]?\s*\b{re.escape(word)}\b", sentence, re.I)
    if before and before[1].lower() in _CA_BEFORE:
        return []
    if word in _CA:
        return [_CA[word]]
    rows = [(re.sub(r"\d+$", "", lem.lower()), p) for lem, p in forms.lookup(word)]
    verbs = [lem for lem, p in rows if p in ("VERB", "AUX")]
    first = _starts(word, sentence)
    if verbs and (first or not capital) and (len(verbs) == len(rows) or first and _starts(word, sentence, "", _CA_AFTER)):
        return verbs
    return []


# Endings of the -er verbs, from longest to shortest
_FR_ENDS = ("eraient", "aient", "erais", "erait", "erons", "erez", "eront", "erai", "eras", "ions", "iez", "era", "ais", "ait",
            "ant", "ées", "ent", "ons", "ée", "és", "ez", "es", "ai", "a", "é", "e")


def infinitives(form: str) -> list[str]:
    """The infinitives a lone form can belong to, with no sentence: those in the
    table and, in French, the -er ones («espère» → «espérer»). The caller checks
    which exist."""
    w, code = form.strip().lower(), languages.active_code()
    table = {"fr": _FR_WORDS, "de": _DE_WORDS, "ca": _CA}.get(code, {})
    if w in table and not (code == "fr" and w in _FR_OTHER):
        return [table[w]]
    out = []
    if code == "fr":
        for end in _FR_ENDS:
            stem = w[:-len(end)]
            if w.endswith(end) and len(stem) > 1:
                stems = [stem, re.sub(r"è(?=[^è]+$)", "é", stem), re.sub(r"è(?=[^è]+$)", "e", stem),
                         re.sub(r"([lt])\1$", r"\1", stem), re.sub(r"ge$", "g", stem), re.sub(r"ç$", "c", stem),
                         re.sub(r"i$", "y", stem)]
                out += [s + "er" for s in stems]
    return list(dict.fromkeys(out))


def sure(word: str) -> bool:
    """Forms that are nothing else («mets», «weißt», «vols»): valid even if the
    translated line says otherwise, because its translator gets it wrong the
    same way."""
    w = word.strip().lower()
    return {"fr": w in _FR_WORDS and w not in _FR_OTHER, "de": w in _DE_WORDS,
            "ca": w in _CA}.get(languages.active_code(), False)


def misread(word: str, sentence: str, lemma: str, pos: str) -> list[str]:
    """Infinitives the word could be if the analyser got it wrong; [] if there is
    no reason to doubt."""
    w = word.strip()
    low = w.lower()
    if not re.fullmatch(r"[^\W\d_]+", low):
        return []
    code = languages.active_code()
    if code == "fr":
        out = _french(low, sentence, lemma, pos)
    elif code == "de":
        out = _german(low, sentence, lemma, pos)
    elif code == "ca":
        out = _catalan(low, sentence, lemma, pos, w[:1].isupper())
    else:
        return []
    return [v for v in dict.fromkeys(out) if v != lemma or pos not in ("VERB", "AUX")]
