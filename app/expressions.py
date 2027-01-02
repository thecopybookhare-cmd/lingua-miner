"""Expressions: words that together say something else («faire semblant» is to
pretend, and neither «faire» nor «semblant» says so).

The dictionaries already downloaded hold thousands (French WikDict: about
23,000), but lookup was only word by word. Here we check whether the clicked
word is part of one in its sentence, even if the verb is conjugated or there is
something in between: «il fait toujours semblant», «je m'en suis pas rendu
compte».

No network and no model of its own: it uses the indexes opened by wikdict, the
bidix and the slang one. If anything fails, [] and the popup is the usual one.
"""
import re
import threading

from . import idioms, nlp, slang, spanish, wikdict

_INDEX: dict = {}          # (language, base) -> (sources, {word: [Entry]})
_LOCK = threading.Lock()
# «one's» stands for «my», «your»…, and the rest is cut as spaCy cuts the sentence: «God» and
# «'s», «you» and «'re», «do» and «n't»
_SPLIT = re.compile(r"\bone['’]s\b|[^\W_]+?(?=n['’]t\b)|n['’]t\b|[^\W_]+(?=['’](?:s|re|ve|ll|m|d)\b)|['’](?:s|re|ve|ll|m|d)\b"
                    r"|[^\W_]+['’]|[^\W_]+", re.UNICODE)
_HYPHENS = "-‐‑"
_MAX_WORDS = 7
_MAX_WORDS_SURE = 16        # «vendre la peau de l'ours avant de l'avoir tué»
_MAX_GAP = 3
_VERB_LAST = {"de", "nl"}      # «Angst haben», and in the sentence «ich habe Angst»
# The Spanish Wiktionary tags «give up» and «recht haben» as «frase»
_DE_VERBS = {"haben", "sein", "machen", "werden", "gehen", "kommen", "nehmen", "geben", "tun", "stehen", "stellen",
             "bringen", "halten", "lassen", "finden", "setzen", "sagen", "fallen", "bleiben", "legen", "ziehen"}
_EN_PARTICLES = {"up", "off", "out", "on", "down", "over", "away", "back", "in", "along", "around", "through"}
_ES_VERB = re.compile(r"^(?:\w+[aeiáéí]|[ií])r(?:se)?(?:l[aeo]s?)?$")
_ES_JOINED = re.compile(r"(\w*?[aeiíáé]r)(se)?(l[aeo]s?)?$")
_CLITICS = {"se", "s'", "en", "y", "ne", "n'", "le", "la", "les", "l'", "sich"}

# Words that on their own don't tell an expression apart: «il y a», «être à»
_LIGHT = {
    "fr": "être avoir faire aller pouvoir falloir est a ai as bien ce c' ça cela il elle on je j' tu t' ils elles y en se s' me m' "
          "te ne n' pas à au aux de du des d' le la les l' un une et ou où que qu' qui quoi dans par pour sur "
          "sous avec sans son sa ses mon ma mes ton ta tes plus moins très si dont comme moi toi lui nous vous "
          "eux leur là",
    "de": "sein haben werden machen tun es er sie ich du wir ihr sich der die das den dem des ein eine einen "
          "einem einer in im an am auf aus bei zu zum zur mit von vom für und oder nicht so wie als",
    "en": "be have do get go make it i you he she we they the a an to of in on at for with and or not that "
          "this one's one",
    "ca": "ser estar haver fer anar el la els les l' en na un una de d' del dels a al als amb per i o que "
          "es se s' no hi ho ne n'",
    "es": "ser estar haber hacer ir tener dar poner el la los las lo un una unos unas de del a al en con por para que y o no "
          "se me te nos os le les su sus mi mis tu tus más muy si como es está hay",
    "it": "essere avere fare andare il lo la i gli le l' un una di d' del della a al alla in con per e o che "
          "si non ci ne",
    "pt": "ser estar ter haver fazer ir o a os as um uma de do da dos das em no na com por para e ou que se não",
}
# «Ça va», «tu vois», «c'est bon»: they are a sentence, and nearly always go on
_SUBJECTS = {"ça", "c'", "il", "elle", "on", "je", "j'", "tu", "t'", "nous", "vous", "ils", "elles",
             "it", "i", "you", "es", "ich"}
# «La nuit», «le jour», «ta mère»: nearly always just the plain noun
_DETERMINERS = {"le", "la", "les", "l'", "un", "une", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses",
                "der", "die", "das", "ein", "eine", "the", "a", "an", "my", "your", "el", "els", "il", "lo", "o"}
# Forms of one dictionary word: «se rendre compte» in «tu te rends compte»;
# «prendre son temps» in «prends ton temps»
_SAME = {
    "fr": [("se s'", "me m' te t' se s' nous vous toi moi"),
           ("son", "mon ton son notre votre leur"), ("sa", "ma ta sa notre votre leur"),
           ("ses", "mes tes ses nos vos leurs"),
           ("de d' du des", "de d' du des"), ("le la les l'", "le la les l'"),
           ("que qu'", "que qu'"), ("ne n'", "ne n'"), ("à au aux", "à au aux")],
    "de": [("sich", "mich dich sich uns euch mir dir"), ("seine", "meine deine ihre unsere eure"),
           ("seinen", "meinen deinen ihren unseren unsren euren"), ("seinem", "meinem deinem ihrem unserem euerem eurem"),
           ("seiner", "meiner deiner ihrer unserer eurer"), ("deiner", "meiner seiner ihrer unserer eurer")],
    "ca": [("seu", "meu teu nostre vostre"), ("seva", "meva teva nostra vostra"),
           ("seus", "meus teus nostres vostres"), ("seves", "meves teves nostres vostres")],
    "es": [("su", "mi tu su nuestro nuestra vuestro vuestra"), ("sus", "mis tus sus nuestros nuestras vuestros vuestras"),
           ("suyo", "mío tuyo suyo nuestro vuestro"), ("suya", "mía tuya suya nuestra vuestra"),
           ("suyas", "mías tuyas suyas nuestras vuestras"), ("sí", "mí ti sí")],
    "en": [("one's", "my your his her its our their"),
           ("oneself", "myself yourself himself herself itself ourselves yourselves themselves")],
}
# What fits between the verb and the rest: «fait pas semblant», «a très envie»
_BETWEEN = {
    "fr": "pas plus jamais rien toujours encore bien mal très trop tout toute tous vraiment déjà même "
          "aussi un peu tellement tant assez juste moi toi lui leur nous vous je tu il elle on ils elles me "
          "te se le la les y en ça été eu suis es est sommes êtes sont ai as a avons avez ont",
    "en": "not n't really always never just it him her them me you us this that",
    "es": "no ya muy tan más bien mal siempre nunca también casi solo sólo un una el la los las mucho mucha tanto tanta algo nada toda todo "
          "poco poca bastante me te se nos os lo le les yo tú él ella usted ustedes ellos",
}
# What joins the verb with a hyphen: «fais-tu», «laisse-moi»
_AFTER_VERB = {"fr": "je tu il elle on nous vous ils elles ce moi toi le la les lui leur y en t"}
_GAP_POS = {"ADV", "PRON", "AUX", "PART"}
_WHOSE = {"my", "your", "his", "its", "our", "their"}
# Wiktionary also lists forms of other entries: they are not translations
_NOT_A_SENSE = re.compile(r"^(?:contracción|variante|grafía|forma|plural|participio|abreviatura|"
                          r"elipsis|contraction|alternative|obsolete|inflection|misspelling|singular|formerly|"
                          r"(?:first|second|third)-person)\b", re.I)
_TRANSLATED_LIGHT = {"tener", "hacer", "estar", "poner", "darse", "hacerse", "ponerse", "algo",
                     "alguien", "para", "como", "sobre", "todo", "have", "make", "with", "something"}


_LONG = 40                  # characters: anything longer doesn't fit in the popup


def _norm(word: str) -> str:
    return word.lower().replace("’", "'")


def split(entry: str) -> tuple[str, ...]:
    """«se rendre compte» → its words; the apostrophe stays with its own word."""
    return tuple(_norm(w) for w in _SPLIT.findall(entry))


def _joints(entry: str) -> tuple[bool, ...]:
    """Is each word joined to the one before by a hyphen? «c'est-à-dire»: no, no, yes, yes."""
    return tuple(m.start() > 0 and entry[m.start() - 1] in _HYPHENS for m in _SPLIT.finditer(entry))


def _set(table: dict, code: str) -> set[str]:
    return set((table.get(code) or "").split())


def echoes(es: str, words: set[str], conjugated: bool = True) -> bool:
    """Does the translated sentence say it, even in another form? «fingir» in
    «está fingiendo», «engañado» in «no engaña a nadie», «doler» in «me duele».
    Without conjugated, only if it starts the same: «ciega» is not «cegar»."""
    # «rappeler», to call back: «te llamaré» already says it
    parts = re.findall(r"[^\W\d_]+", re.sub(r"^volver a (?=\w+r(?:se)?$)", "", es.lower()), re.UNICODE)
    main = [p for p in parts if len(p) >= 4 and p not in _TRANSLATED_LIGHT]
    from . import languages
    lang = languages.tongue()
    plain = {lang.fold(w) for w in words}

    def said(p: str) -> bool:
        if lang.inflected(p, words) if conjugated else p in words:
            return True
        return any(lang.alike(lang.fold(p), w) for w in plain)
    if main:
        return all(said(p) for p in main)
    return bool(parts) and all(lang.inflected(p, words) for p in parts)


def _entry(word: str, pos: str, code: str, light: set[str], sure: bool = False) -> dict | None:
    """The expression ready to look up, or None if it doesn't help.

    doubtful: its words often come together without being the expression («j'en
    veux» is not «en vouloir», nor «ça va être dur» a greeting). It is only
    shown if the translated sentence says it. sure: it is on the hand-made list
    (idioms.py), and there is no doubt here. Hyphenated ones neither: «go-to»
    is two words found in any sentence, but it only counts if they are also
    joined in the sentence."""
    words, joints = split(word), _joints(word)
    if not 2 <= len(words) <= (_MAX_WORDS_SURE if sure else _MAX_WORDS) or pos in ("name", "np", "contraction"):
        return None
    if word[0] in _HYPHENS or word[-1] in _HYPHENS:
        return None                  # «-in-law» is a piece, not a word
    if len(words) == 2 and (words[1][0] == "'" or words[1] == "n't"):
        return None                  # «let's», «what's», «don't»
    hyphen = any(joints)
    keys = [w for w in words if w not in light] or list(words if hyphen else ())
    if sure:                         # «s'en faire»: all are words found in any sentence
        keys = keys or [w for w in words if w not in _CLITICS]
    if not keys:
        return None
    head = next((w for w in words if w not in _CLITICS and (code != "es" or _ES_VERB.search(w))), "")
    verb = pos in ("verb", "vblex") or (not sure and pos in ("", "phrase") and not hyphen and (
        code == "fr" and head.endswith(("er", "ir", "re"))
        or code == "es" and bool(_ES_VERB.search(head))
        or code == "de" and words[-1] in _DE_VERBS
        or code == "en" and len(words) == 2 and words[1] in _EN_PARTICLES))
    if verb:
        at = len(words) - 1 if code in _VERB_LAST or not head else words.index(head)
        if len(words) == 2 and at == 1 and words[0] in _CLITICS - {"en", "y"}:
            return None              # «s'appeler» is the verb, not an expression
        rest = [w for i, w in enumerate(words) if i != at and w not in light]
        doubtful = not rest or (words[at] == "être" and len(rest) == 1)
    else:
        if len(words) == 2 and words[0] in ("j'", "c'", "t'") and pos != "intj" and not sure:
            return None              # «j'aime» is the verb; «t'inquiète» is not
        doubtful = (words[0] in _SUBJECTS or words[0] in _DETERMINERS
                    or len(words) == 2 and words[1] in light)      # «histoire de»
    itself, it = False, ""
    if verb and code == "es":        # «darse cuenta»: the line says «me di cuenta»; and «pasarlo bien», «lo pasé bien»
        base, se, it = _ES_JOINED.match(words[at]).groups()
        plain, itself, it = spanish.fold(base) if se or it else base, bool(se), it or ""
        keys = [plain if w == words[at] else w for w in keys]
        words = (*words[:at], plain, *words[at + 1:])
    return {"entry": word.replace("’", "'"), "raw": word, "pos": "verb" if verb else pos, "words": words,
            "itself": itself, "it": "" if it in ("le", "les") else it, "verb_at": at if verb else 0,
            "verb": verb, "doubtful": doubtful and not sure and not hyphen, "sure": sure, "content": len(keys),
            "key": max(keys, key=len), "joints": joints, "hyphen": hyphen}


def _build(code: str, sources: list, book) -> dict:
    """{word that tells it apart: [expression]}, in source order."""
    light = _set(_LIGHT, code)
    rows = [(n, w, p) for n, (con, table) in enumerate(sources) for w, p in con.execute(
        f"SELECT word, pos FROM {table} WHERE word LIKE '% %' OR word LIKE '%''%' OR word LIKE '%’%'"
        " OR word LIKE '%-%'")]
    rows += [(len(sources), w, p) for w, p in book.phrases()] if book else []
    if _by_hand():                   # in front: with the same entry, they beat the dictionaries
        rows = [(-1, w, p) for w, p, _ in idioms.entries(code)] + rows
    index: dict[str, list] = {}
    seen = set()
    for n, word, pos in rows:
        x = _entry(word, pos or "", code, light, sure=n < 0)
        if x and (x["words"], x["verb"], x["joints"], x["itself"]) not in seen:
            seen.add((x["words"], x["verb"], x["joints"], x["itself"]))
            index.setdefault(x["key"], []).append({**x, "source": n})
    return index


def _by_hand() -> bool:
    from . import languages
    return languages.line_decides()


def _entries(book=None) -> dict:
    from . import languages
    key = (languages.active_code(), languages.base_code())
    cons = [(c, "glosses") for c in wikdict._cons()]
    extra = slang._con()
    if extra is not None:
        cons.append((extra, "slang"))
    sources = [*(c for c, _ in cons), book]
    with _LOCK:
        got = _INDEX.get(key)
        if not got or len(got[0]) != len(sources) or any(
                a is not b for a, b in zip(got[0], sources, strict=True)):   # a new source has arrived
            got = _INDEX[key] = (sources, _build(key[0], cons, book))
        return got[1]


def _forms(tok: dict, code: str) -> set[str]:
    """The dictionary words that this one in the sentence may be."""
    w = _norm(tok["t"])
    if code == "es" and tok.get("pos") == "PRON":                     # the base of «ti» is not «sí»
        return {w}
    out = {w}
    if not (tok.get("hy") and w in _set(_AFTER_VERB, code)):      # the «tu» of «fais-tu» is not «taire»
        out |= {_norm(tok.get("lemma") or w)} | set(slang.infinitives(w))
    if code == "es" and (stuck := _STUCK_ES.match(w)):                # «venir a buscar»: «ven a buscarme»
        out.add(stuck[1])
    for canon, variants in _SAME.get(code, ()):
        if w in variants.split():
            out |= set(canon.split())
    return out


def _follow(words, i: int, toks: list, ok, gap: int, fits, comma: bool = False) -> list[int] | None:
    """The indexes of `words`, in order from i, with up to `gap` in between (and,
    with comma, the one of «Ende gut, alles gut»)."""
    if not words:
        return []
    if comma and i < len(toks) and toks[i]["t"] == ",":
        i += 1
    for j in range(i, min(i + gap + 1, len(toks))):
        if not toks[j]["is_word"]:
            return None
        if ok(j, words[0]):
            rest = _follow(words[1:], j + 1, toks, ok, gap, fits, comma)
            if rest is not None:
                return [j] + rest
        if not fits(toks[j]):
            return None
    return None


def _only_helps(verb: int, rest: list[int], toks: list) -> bool:
    """German: does «haben» or «sein» only help another verb of the same clause?
    «Hat den Geburtstag vergessen» is not «Geburtstag haben»."""
    own = toks[verb]["lemma"]
    for n in range(min(verb, rest[0]), len(toks)):
        t = toks[n]
        if not t["is_word"] or t.get("pos") == "CCONJ":
            return False
        if t.get("pos") == "VERB" and n != verb and n not in rest and t["lemma"] != own:
            beside = {_norm(toks[k]["t"]) for k in (n - 1, n + 1) if 0 <= k < len(toks)}
            # «Lust zu tanzen», «Lust mitzukommen»: with «zu» it is an infinitive
            if "zu" not in beside and not re.search(r"\wzu\w+e?n$", t["t"]):
                return True
    return False


def _match(x: dict, forms: list, toks: list, code: str, light: set, between: set) -> list[int] | None:
    """The sentence indexes of each word of the expression, or None. A verb is
    conjugated and allows something in between; the rest is contiguous and as
    written, except for the plural."""
    words = x["words"]

    def ok(i: int, w: str) -> bool:
        t = _norm(toks[i]["t"])
        if x["sure"] and not x["verb"]:
            # «vous en faites» is not «en fait», nor «dans les temps» «dans le temps», nor «fas» «fa»
            if code == "en" and toks[i].get("lemma") == "be" and (t, w) in (("'s", "is"), ("'re", "are")):
                return True                  # «the jig's up»
            return t == w or t == w + "s" and w not in light and toks[i].get("pos") not in ("VERB", "AUX")
        return w == t or (w in forms[i] and (x["verb"] or w not in light))

    def fits(t: dict) -> bool:
        if code == "en" and _norm(t["t"]) in _WHOSE:
            return False                 # «take his place» is not «take place»
        if code == "es" and (x["raw"] in idioms.WITH_INFINITIVE["es"] or _norm(t["t"]) in _ARTICLES_ES):
            return False                 # «hay algo que ver» is not «hay que ver», nor «tuve un sueño» «tuve sueño»
        return t.get("pos") in _GAP_POS or _norm(t["t"]) in between

    if x["verb"] and code in _VERB_LAST:
        for i in range(len(toks)):
            rest = _follow(words[:-1], i, toks, ok, 0, fits)
            if rest:
                verb = next((j for j in range(max(0, i - 8), min(len(toks), rest[-1] + 9))
                             if j not in rest and ok(j, words[-1])
                             and not (words[-1] in ("haben", "sein") and _only_helps(j, rest, toks))
                             and all(t["is_word"] for t in toks[min(i, j):max(rest[-1], j) + 1])), None)
                if verb is not None:
                    return [*rest, verb]
        return None
    for i in range(len(toks)):
        if ok(i, words[0]):
            rest = _follow(words[1:], i + 1, toks, ok, _MAX_GAP if x["verb"] else 0, fits, "," in x["raw"])
            if rest is not None:
                return [i, *rest]
    return None


def _split_tokens(toks: list) -> list:
    """«d'accord» may come in one piece or two, depending on the analyser, and
    «allez-y», in one, two («allez», «-y») or three. Here, always one word per
    piece, without the hyphen: hy says it is joined to the one before. A
    stutter joins nothing: «I-I'm fine», «m-maybe»."""
    whole = []                      # Catalan «als» comes in two, «a» and «ls»; «pels», «p» and «els»; and «me'n», «me» and «'n»
    for t in toks:
        glued, last, this = bool(whole) and not whole[-1]["ws"], whole[-1]["t"].lower() if whole else "", t["t"].lower()
        if glued and (last in ("a", "de", "pe") and this in ("l", "ls") or last in ("d", "p") and this in ("el", "els")):
            whole[-1] = {**whole[-1], "t": whole[-1]["t"] + t["t"], "ws": t["ws"]}
        elif glued and last[-1:].isalpha() and _norm(this) in ("'n", "'ns", "'l", "'ls", "'t"):
            whole[-1] = {**whole[-1], "t": whole[-1]["t"] + "'"}
            whole.append({**t, "t": t["t"][1:]})
        else:
            whole.append(t)
    toks, out, joined = whole, [], False
    for n, t in enumerate(toks):
        glued = bool(out) and out[-1]["t"][-1:].isalnum() and not toks[n - 1]["ws"]      # and «18-year-old»
        if t["t"] in _HYPHENS and glued and not t["ws"] and n + 1 < len(toks) and toks[n + 1]["is_word"]:
            joined = True
            continue
        parts = list(_SPLIT.finditer(t["t"])) if t["is_word"] or glued and t["t"][0] in _HYPHENS else []     # «-moi»
        for m in parts:
            hy = m.start() > 0 and t["t"][m.start() - 1] in _HYPHENS and (m is not parts[0] or glued)
            hy = hy or joined and m is parts[0]
            stutter = hy and len(out[-1]["t"]) == 1 and _norm(m.group()).startswith(_norm(out[-1]["t"]))
            word = m.group() if len(parts) > 1 or t["t"][0] in _HYPHENS else t["t"]
            out.append({**t, "t": word, "is_word": True, "hy": hy and not stutter,
                        "lemma": _norm(word) if len(parts) > 1 else t.get("lemma")})
        if not parts:
            out.append({**t, "hy": False})
        joined = False
    return out


_OWN = {"me": "je", "m'": "je", "te": "tu", "t'": "tu", "nous": "nous", "vous": "vous"}
_SAYS = {"je", "j'", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "ça", "cela", "qui"}


def _oneself(at: int, toks: list) -> bool:
    """French: does this «me», «te», «nous» or «vous» stand for the subject? In «je me
    fais chier» it does; in «elle me fait chier» somebody else does it to me."""
    own = _OWN.get(_norm(toks[at]["t"]))
    if not own or toks[at]["hy"]:            # «dépêche-toi»
        return True
    if own in ("je", "tu") and at and toks[at - 1].get("pos") in ("NOUN", "PROPN"):
        return False                         # «ma mère me fait chier»
    for i in range(at - 1, max(-1, at - 8), -1):
        word = _norm(toks[i]["t"])
        if not toks[i]["is_word"] or _norm(toks[i + 1]["t"]) in ("faut", "fallait", "faudra", "faudrait", "vaut"):
            break
        if word in _SAYS:
            return word[0] == own[0] and word != "nous" or word == own or word == "qui" and i > 0 and (
                _norm(toks[i - 1]["t"]) in ("moi", "toi", "nous", "vous"))
    near = toks[at + 1:at + 5]
    infinitive = any(t.get("lemma") == _norm(t["t"]) and t.get("pos") == "VERB" for t in near)
    if own not in ("nous", "vous"):
        return own == "tu" or infinitive     # «te prends pas pour…» is an order; «me prends pas pour…», to somebody else
    # «vous en voulez»: alone, it is the subject, unless it is an order not to («vous en
    # faites pas») or an infinitive follows
    return infinitive or any(_norm(t["t"]) in (own, "pas") for t in near)


# Whose the verb is, by its ending: «em deixo», «et deixes», «ens deixem», «us deixeu»
_MINE_CA = {"em": r"o$|ré$", "m'": r"o$|ré$", "et": r"s$", "t'": r"s$", "ens": r"m$", "us": r"u$", "vos": r"u$"}


def _oneself_in_catalan(at: int, toks: list) -> bool:
    """«Es deixa veure», «em deixo portar», «deixa't veure»; not «et deixo veure la casa»."""
    verb, after = _norm(toks[at]["t"]), _norm(toks[at + 1]["t"]) if at + 1 < len(toks) else ""
    if after.strip("-'") in ("se", "s", "t", "te", "vos", "us"):
        return True
    for t in toks[max(0, at - 2):at]:
        word = _norm(t["t"])
        if word in ("es", "s'", "se") or word in _MINE_CA and re.search(_MINE_CA[word], verb):
            return True
    return False


# Whose the verb is in Spanish: «me doy», «te das», «nos damos», «os dais»; «se», always
_ARTICLES_ES = {"un", "una", "unos", "unas", "el", "los"}
_MINE_ES = {"me": r"(?:o|oy|é|í|he|aba|ía|era|ese|di|fui|vi|[^aeiou]id[oa]|puse|hice|tuve|dije|quise|vine|estuve|anduve|supe|pude|traje)$",
            "te": r"(?:s|ste)$", "nos": r"mos$", "os": r"(?:is|ad|ed|id)$"}
_STUCK_ES = re.compile(r"(\w+[aei]r)(?:me|te|se|nos|os|l[aeo]s?){1,2}$")
_JOINED_ES = re.compile(r"(?:[aeiáéí]r|[aeiáéí]|[aeiáéí]nd[oó]|[aáeé]n|[nz])(me|te|se|nos|os)(?:l[aeo]s?)?$")


def _oneself_in_spanish(at: int, toks: list) -> bool:
    """«Me di cuenta», «se ha dado cuenta», «darte cuenta», «date cuenta»; not «me da cuenta de todo»."""
    verb = _norm(toks[at]["t"])
    for i in range(at - 1, max(-1, at - 6), -1):
        word = _norm(toks[i]["t"])
        if not toks[i]["is_word"]:
            break
        if word == "se":
            return True
        if word in _MINE_ES:                # the verb that says whose it is comes right after: «me he dado», «te vas a dar»
            return bool(re.search(_MINE_ES[word], _norm(toks[i + 1]["t"])))
    helper = _norm(toks[at - 1]["t"]) if at else ""
    return any(_JOINED_ES.search(w) and w not in ("este", "ese") for w in (verb, helper) if len(w) > 3)


def done_to_oneself(selection: str, sentence: str) -> bool:
    """Is the verb of a Spanish line reflexive there? «Me levanto», and not «te llamo»."""
    toks, word = _split_tokens(nlp.tokenize(sentence)), _norm(selection)
    return any(_norm(t["t"]) == word and _oneself_in_spanish(i, toks) for i, t in enumerate(toks))


def _with_it(it: str, at: int, toks: list) -> bool:
    """«Lo pasé bien», «pasarlo bien»: has the verb that «lo» beside it?"""
    return any(_norm(t["t"]) == it for t in toks[max(0, at - 3):at]) or any(
        len(w := _norm(t["t"])) > 3 and w.endswith(it) for t in toks[max(0, at - 1):at + 1])


def _unit(x: dict, each: list[int], toks: list) -> bool | None:
    """Is it joined with hyphens in the sentence, as a single word? None if the
    hyphens rule it out: they are missing («peut être» is not «peut-être») or
    they cut it («of age» in «coming-of-age»)."""
    if any(j and not (toks[i]["hy"] and each[n] == i - 1) for n, (i, j) in enumerate(zip(each[1:], x["joints"][1:], strict=True))):
        return None
    after = toks[each[-1] + 1] if each[-1] + 1 < len(toks) else {"hy": False}
    if not x["verb"] and (toks[each[0]]["hy"] or after["hy"] and _norm(after["t"]) not in ("là", "ci")):
        return None
    inside = [toks[i]["hy"] or toks[i - 1]["t"][-1] in "'’" for i in each[1:]]
    return all(inside) and any(toks[i]["hy"] for i in each[1:]) and each[-1] - each[0] == len(each) - 1


def _spelled(entry: str, each: list[int], toks: list, code: str) -> str:
    """The entry with the capitals it has in the sentence. The index is lowercase,
    and in German «zum beispiel» is a spelling mistake.

    At the start of the sentence, or if it is all in capitals, the letter says
    nothing: it only counts if it is a proper name or, in German, a noun."""
    shout = not any(t["t"].islower() for t in toks if t["is_word"])
    words = iter(each)

    def one(m):
        i, w = next(words), m.group()
        t = toks[i]
        starts = shout or not any(p["is_word"] for p in toks[:i]) or toks[i - 1]["t"][-1:] in ".!?…:"
        if starts:
            cap = t.get("pos") == "PROPN" or code == "de" and t.get("pos") == "NOUN"
        else:
            cap = t["t"][:1].isupper()
            if cap and _norm(t["t"]) == w:
                return t["t"].replace("’", "'")
        return w[:1].upper() + w[1:] if cap else w
    return _SPLIT.sub(one, entry)


def in_sentence(sentence: str, book=None) -> list[dict]:
    """All the expressions in the sentence, with the words that make them up."""
    from . import languages
    code = languages.active_code()
    index = _entries(book)
    if not index:
        return []
    light, between = _set(_LIGHT, code), _set(_BETWEEN, code)
    toks = _split_tokens(nlp.tokenize(sentence))
    forms = [_forms(t, code) if t["is_word"] else set() for t in toks]
    out = []
    for f in set().union(*forms):
        for x in index.get(f, ()):
            each = _match(x, forms, toks, code, light, between)
            joined = _unit(x, each, toks) if each else None
            if joined is not None:
                idx = sorted(each)
                after = toks[idx[-1] + 1]["t"] if idx[-1] + 1 < len(toks) else ""
                before = toks[idx[0] - 1] if idx[0] else {"is_word": False}
                if x["sure"] and idioms.spoiled(code, x["raw"], _norm(after), _norm(before["t"]) if before["is_word"] else ""):
                    continue
                if code == "fr" and x["verb"] and x["words"][0] in ("se", "s'") and not _oneself(each[0], toks):
                    continue
                if x["itself"] and not _oneself_in_spanish(each[x["verb_at"]], toks) or x["it"] and not _with_it(x["it"], each[x["verb_at"]], toks):
                    continue
                if x["sure"] and x["raw"] in idioms.ONESELF.get(code, ()) and not _oneself_in_catalan(each[0], toks):
                    continue
                spelled = _spelled(x["entry"], each, toks, code)
                if joined and not x["verb"]:         # the dictionary has «top notch», and the sentence says «top-notch»
                    spelled = spelled.replace(" ", "-")
                out.append({**x, "spelled": spelled, "joined": joined, "doubtful": x["doubtful"] and not joined, "at": set(idx), "found": tuple(_norm(toks[i]["t"]) for i in idx),
                            "span": tuple(_norm(t["t"]) for t in toks[idx[0]:idx[-1] + 1])})

    # «tout de suite» is not «de suite» too
    out = [x for x in out if not x["sure"] or x["verb"] or not any(y["sure"] and x["at"] < y["at"] for y in out)]

    def order(x):
        # all else equal, the idiom written as is: «tinc ganes» is «tenir ganes», not «tenir gana»
        same = -len(set(x["words"]) & set(x["found"])) if x["sure"] or x["joined"] else 0
        # and hyphenated before anything: «stuck-up» is not the verb «stick up»
        return (not x["sure"], not x["joined"], same if x["joined"] else 0, x["joined"] and x["verb"],
                -x["content"], x["source"], -len(x["words"]), same, x["entry"])
    return sorted(out, key=order)


def _several(rows: list) -> dict:
    """The first three and, in «all», every one: main puts first the ones the
    sentence says. The very long ones («esperar/aguardar con entusiasmo…») last."""
    es = sorted((r[0] for r in rows), key=lambda t: len(t) > _LONG)
    return {"es": ", ".join(es[:3]), "label": "", "en": "", "all": es}


# «me gusta» → "i like you", «no sé nadar» → "i can't swim": the phrasebook of Wiktionary
_A_SENTENCE = re.compile(r"(?:i|i'\w+|you|he|she|it|we|they|it's|where|how|what|who|is|are|do|does|can|may|my|your|don't|let's)\b.* |.*\?$", re.I)


def _meaning(x: dict, book, alone: bool = False) -> dict | None:
    """Its translation: the one from idioms.py, WikDict's, the Wiktionary gloss,
    the bidix or the slang. alone: for a click on one of its words, where a whole
    sentence isn't what the word means."""
    from . import languages
    if x["sure"]:                     # in «all», WikDict's too: «laisser tomber» can be to let go
        es = next(es for n, _, es in idioms.entries(languages.active_code()) if n == x["raw"])
        more = _several(wikdict.translations(x["raw"]))["all"]
        return {"es": es, "label": "", "en": "", "all": list(dict.fromkeys(es.split(", ") + more))}
    for term in dict.fromkeys((x["raw"], x["entry"])):
        rows = wikdict.translations(term)
        rows = [r for r in rows if (r[1] == "verb") == x["verb"]] or rows
        rows = [r for r in rows if not r[0].startswith("-")]       # «-ando»
        if alone and languages.active_code() == "es":
            rows = [r for r in rows if not _A_SENTENCE.match(r[0])]
        if rows:
            return _several(rows)
        glosses = [g for g, _ in wikdict.meanings(wikdict.lookup(term)) if not _NOT_A_SENSE.match(g)]
        if glosses:
            g = re.sub(r"[₀-₉]", "", glosses[0]).rstrip(".")
            return {"es": (g[:1].lower() + g[1:])[:90], "label": "", "en": ""}
        rows = book.lookup(term) if book else []
        if rows:
            return _several(rows)
        s = next(iter(slang.lookup(term, limit=1)), None)
        if s:
            return {"es": s["es"], "label": s["label"], "en": s["en"]}
    return None


def find(selection: str, sentence: str, book=None) -> list[dict]:
    """[{entry, pos, es, label, en, doubtful}] for the selection, best first.

    With one word, the expressions in the sentence it belongs to. With
    several, only the one that is exactly that, as in the sentence or in the
    dictionary."""
    sel = split(selection)
    if not sel or not _SPLIT.search(sentence or ""):
        return []
    from . import languages
    article = len(sel) == 1 and sel[0] in _set(_LIGHT, languages.active_code())
    out = []
    for x in in_sentence(sentence, book):
        if x["doubtful"] and article:
            continue                         # «la» in «la nuit»
        fits = (sel in (x["words"], x["found"], x["span"]) if len(sel) > 1
                else sel[0] in x["found"])
        if fits and (m := _meaning(x, book, alone=len(sel) == 1)):
            out.append({"entry": x["spelled"], "pos": x["pos"], "doubtful": x["doubtful"], "sure": x["sure"],
                        "joined": x["joined"]} | m)
    return out
