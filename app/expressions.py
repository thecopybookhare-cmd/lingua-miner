"""Expresiones: palabras que juntas dicen otra cosa («faire semblant» es
fingir, y ni «faire» ni «semblant» lo dicen).

Los diccionarios ya descargados traen miles (WikDict francés: unas 23.000),
pero solo se buscaba palabra por palabra. Aquí se mira si la palabra pulsada
forma parte de una en su frase, aunque el verbo esté conjugado o haya algo en
medio: «il fait toujours semblant», «je m'en suis pas rendu compte».

Sin red y sin modelo propio: usa los índices que abre wikdict, el bidix y el
de argot. Si falla algo, [] y la ventana es la de siempre.
"""
import math
import re
import threading

from . import idioms, nlp, slang, spanish, wikdict

_INDEX: dict = {}          # (idioma, base) -> (fuentes, {palabra: [Entry]})
_LOCK = threading.Lock()
_SPLIT = re.compile(r"[^\W_]+['’]|[^\W_]+", re.UNICODE)
_HYPHENS = "-‐‑"
_MAX_WORDS = 7
_MAX_GAP = 3
_VERB_LAST = {"de", "nl"}      # «Angst haben», y en la frase «ich habe Angst»
# El Wikcionario español apunta «give up» y «recht haben» como «frase»
_DE_VERBS = {"haben", "sein", "machen", "werden", "gehen", "kommen", "nehmen", "geben", "tun", "stehen", "stellen",
             "bringen", "halten", "lassen", "finden", "setzen", "sagen", "fallen", "bleiben", "legen", "ziehen"}
_EN_PARTICLES = {"up", "off", "out", "on", "down", "over", "away", "back", "in", "along", "around", "through"}
_CLITICS = {"se", "s'", "en", "y", "ne", "n'", "le", "la", "les", "l'", "sich"}

# Palabras que solas no distinguen una expresión: «il y a», «être à»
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
    "it": "essere avere fare andare il lo la i gli le l' un una di d' del della a al alla in con per e o che "
          "si non ci ne",
    "pt": "ser estar ter haver fazer ir o a os as um uma de do da dos das em no na com por para e ou que se não",
}
# «Ça va», «tu vois», «c'est bon»: son una frase, y casi siempre siguen
_SUBJECTS = {"ça", "c'", "il", "elle", "on", "je", "j'", "tu", "t'", "nous", "vous", "ils", "elles",
             "it", "i", "you", "es", "ich"}
# «La nuit», «le jour», «ta mère»: el sustantivo de siempre, casi siempre
_DETERMINERS = {"le", "la", "les", "l'", "un", "une", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses",
                "der", "die", "das", "ein", "eine", "the", "a", "an", "my", "your", "el", "els", "il", "lo", "o"}
# Formas de una misma palabra del diccionario: «se rendre compte» en «tu te
# rends compte»; «prendre son temps» en «prends ton temps»
_SAME = {
    "fr": [("se s'", "me m' te t' se s' nous vous toi moi"),
           ("son", "mon ton son notre votre leur"), ("sa", "ma ta sa notre votre leur"),
           ("ses", "mes tes ses nos vos leurs"),
           ("de d' du des", "de d' du des"), ("le la les l'", "le la les l'"),
           ("que qu'", "que qu'"), ("ne n'", "ne n'"), ("à au aux", "à au aux")],
    "de": [("sich", "mich dich sich uns euch mir dir")],
    "en": [("one's", "my your his her its our their"),
           ("oneself", "myself yourself himself herself itself ourselves yourselves themselves")],
}
# Lo que cabe entre el verbo y el resto: «fait pas semblant», «a très envie»
_BETWEEN = {
    "fr": "pas plus jamais rien toujours encore bien mal très trop tout toute tous vraiment déjà même "
          "aussi un peu tellement tant assez juste moi toi lui leur nous vous je tu il elle on ils elles me "
          "te se le la les y en ça été eu suis es est sommes êtes sont ai as a avons avez ont",
    "en": "not n't really always never just it him her them me you us this that",
}
# Lo que se une al verbo con un guion: «fais-tu», «laisse-moi»
_AFTER_VERB = {"fr": "je tu il elle on nous vous ils elles ce moi toi le la les lui leur y en t"}
_GAP_POS = {"ADV", "PRON", "AUX", "PART"}
# El Wikcionario también lista formas de otras entradas: no son traducciones
_NOT_A_SENSE = re.compile(r"^(?:contracción|variante|grafía|forma|plural|participio|abreviatura|"
                          r"elipsis|contraction|alternative|obsolete|inflection|misspelling|singular|formerly|"
                          r"(?:first|second|third)-person)\b", re.I)
_TRANSLATED_LIGHT = {"tener", "hacer", "estar", "poner", "darse", "hacerse", "ponerse", "algo",
                     "alguien", "para", "como", "sobre", "todo", "have", "make", "with", "something"}


_LONG = 40                  # letras: más larga que esto no cabe en la ventana


def _norm(word: str) -> str:
    return word.lower().replace("’", "'")


def split(entry: str) -> tuple[str, ...]:
    """«se rendre compte» → sus palabras; el apóstrofo se queda con la suya."""
    return tuple(_norm(w) for w in _SPLIT.findall(entry))


def _joints(entry: str) -> tuple[bool, ...]:
    """¿Va cada palabra unida a la anterior con un guion? «c'est-à-dire»: no, no, sí, sí."""
    return tuple(m.start() > 0 and entry[m.start() - 1] in _HYPHENS for m in _SPLIT.finditer(entry))


def _set(table: dict, code: str) -> set[str]:
    return set((table.get(code) or "").split())


def echoes(es: str, words: set[str], conjugated: bool = True) -> bool:
    """¿Lo dice la frase traducida, aunque sea en otra forma? «fingir» en
    «está fingiendo», «engañado» en «no engaña a nadie», «doler» en «me duele».
    Sin conjugated, solo si empieza igual: «ciega» no es «cegar»."""
    # «rappeler», volver a llamar: «te llamaré» ya lo dice
    parts = re.findall(r"[^\W\d_]+", re.sub(r"^volver a (?=\w+r(?:se)?$)", "", es.lower()), re.UNICODE)
    main = [p for p in parts if len(p) >= 4 and p not in _TRANSLATED_LIGHT]
    plain = {spanish.fold(w) for w in words}

    def said(p: str) -> bool:
        if spanish.inflected(p, words) if conjugated else p in words:
            return True
        p = spanish.fold(p)
        need = max(4, math.ceil(0.65 * len(p)))
        return any(w[:need] == p[:need] for w in plain if len(w) >= need)
    if main:
        return all(said(p) for p in main)
    return bool(parts) and all(spanish.inflected(p, words) for p in parts)


def _entry(word: str, pos: str, code: str, light: set[str], sure: bool = False) -> dict | None:
    """La expresión lista para buscarla, o None si no ayuda.

    doubtful: sus palabras se juntan a menudo sin ser la expresión («j'en
    veux» no es «en vouloir», ni «ça va être dur» un saludo). Solo se enseña
    si la frase traducida la dice. sure: es de la lista a mano (idioms.py), y
    aquí no se duda. Con guion tampoco: «go-to» son dos palabras de cada
    frase, pero solo vale si en la frase también va unida."""
    words, joints = split(word), _joints(word)
    if not 2 <= len(words) <= _MAX_WORDS or pos in ("name", "np", "contraction"):
        return None
    if word[0] in _HYPHENS or word[-1] in _HYPHENS:
        return None                  # «-in-law» es un trozo, no una palabra
    hyphen = any(joints)
    keys = [w for w in words if w not in light] or list(words if hyphen else ())
    if sure:                         # «s'en faire»: todas son palabras de cada frase
        keys = keys or [w for w in words if w not in _CLITICS]
    if not keys:
        return None
    head = next((w for w in words if w not in _CLITICS), "")
    verb = pos in ("verb", "vblex") or (pos in ("", "phrase") and not hyphen and (
        code == "fr" and head.endswith(("er", "ir", "re"))
        or code == "de" and words[-1] in _DE_VERBS
        or code == "en" and len(words) == 2 and words[1] in _EN_PARTICLES))
    if verb:
        at = len(words) - 1 if code in _VERB_LAST or not head else words.index(head)
        if len(words) == 2 and at == 1 and words[0] in _CLITICS - {"en", "y"}:
            return None              # «s'appeler» es el verbo, no una expresión
        rest = [w for i, w in enumerate(words) if i != at and w not in light]
        doubtful = not rest or (words[at] == "être" and len(rest) == 1)
    else:
        if len(words) == 2 and words[0] in ("j'", "c'", "t'") and pos != "intj":
            return None              # «j'aime» es el verbo; «t'inquiète», no
        doubtful = (words[0] in _SUBJECTS or words[0] in _DETERMINERS
                    or len(words) == 2 and words[1] in light)      # «histoire de»
    return {"entry": word.replace("’", "'"), "raw": word, "pos": "verb" if verb else pos, "words": words,
            "verb": verb, "doubtful": doubtful and not sure and not hyphen, "sure": sure, "content": len(keys),
            "key": max(keys, key=len), "joints": joints, "hyphen": hyphen}


def _build(code: str, sources: list, book) -> dict:
    """{palabra que la distingue: [expresión]}, en el orden de las fuentes."""
    light = _set(_LIGHT, code)
    rows = [(n, w, p) for n, (con, table) in enumerate(sources) for w, p in con.execute(
        f"SELECT word, pos FROM {table} WHERE word LIKE '% %' OR word LIKE '%''%' OR word LIKE '%’%'"
        " OR word LIKE '%-%'")]
    rows += [(len(sources), w, p) for w, p in book.phrases()] if book else []
    if _spanish():                   # delante: con la misma entrada, ganan a los diccionarios
        rows = [(-1, w, p) for w, p, _ in idioms.entries(code)] + rows
    index: dict[str, list] = {}
    seen = set()
    for n, word, pos in rows:
        x = _entry(word, pos or "", code, light, sure=n < 0)
        if x and (x["words"], x["verb"], x["joints"]) not in seen:
            seen.add((x["words"], x["verb"], x["joints"]))
            index.setdefault(x["key"], []).append({**x, "source": n})
    return index


def _spanish() -> bool:
    from . import languages
    return languages.base_code() == "es"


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
                a is not b for a, b in zip(got[0], sources, strict=True)):   # ha llegado una fuente nueva
            got = _INDEX[key] = (sources, _build(key[0], cons, book))
        return got[1]


def _forms(tok: dict, code: str) -> set[str]:
    """Las palabras del diccionario que puede ser esta de la frase."""
    w = _norm(tok["t"])
    out = {w}
    if not (tok.get("hy") and w in _set(_AFTER_VERB, code)):      # el «tu» de «fais-tu» no es «taire»
        out |= {_norm(tok.get("lemma") or w)} | set(slang.infinitives(w))
    for canon, variants in _SAME.get(code, ()):
        if w in variants.split():
            out |= set(canon.split())
    return out


def _follow(words, i: int, toks: list, ok, gap: int, fits) -> list[int] | None:
    """Los índices de `words`, en orden desde i, con hasta `gap` en medio."""
    if not words:
        return []
    for j in range(i, min(i + gap + 1, len(toks))):
        if not toks[j]["is_word"]:
            return None
        if ok(j, words[0]):
            rest = _follow(words[1:], j + 1, toks, ok, gap, fits)
            if rest is not None:
                return [j] + rest
        if not fits(toks[j]):
            return None
    return None


def _match(x: dict, forms: list, toks: list, code: str, light: set, between: set) -> list[int] | None:
    """Los índices de la frase de cada palabra de la expresión, o None. Un verbo va
    conjugado y admite algo en medio; lo demás va seguido y tal cual, salvo
    el plural."""
    words = x["words"]

    def ok(i: int, w: str) -> bool:
        t = _norm(toks[i]["t"])
        if x["sure"] and not x["verb"]:
            return t in (w, w + "s")            # «vous en faites» no es «en fait»
        return w == t or (w in forms[i] and (x["verb"] or w not in light))

    def fits(t: dict) -> bool:
        return t.get("pos") in _GAP_POS or _norm(t["t"]) in between

    if x["verb"] and code in _VERB_LAST:
        for i in range(len(toks)):
            rest = _follow(words[:-1], i, toks, ok, 0, fits)
            if rest:
                verb = next((j for j in range(max(0, i - 8), min(len(toks), rest[-1] + 9))
                             if j not in rest and ok(j, words[-1])
                             and all(t["is_word"] for t in toks[min(i, j):max(rest[-1], j) + 1])), None)
                if verb is not None:
                    return [*rest, verb]
        return None
    for i in range(len(toks)):
        if ok(i, words[0]):
            rest = _follow(words[1:], i + 1, toks, ok, _MAX_GAP if x["verb"] else 0, fits)
            if rest is not None:
                return [i, *rest]
    return None


def _split_tokens(toks: list) -> list:
    """«d'accord» puede venir en un trozo o en dos, según el analizador, y
    «allez-y», en uno, en dos («allez», «-y») o en tres. Aquí, siempre una
    palabra por trozo, sin el guion: hy dice que va unida a la anterior.
    Un tartamudeo no une nada: «I-I'm fine», «m-maybe»."""
    out, joined = [], False
    for n, t in enumerate(toks):
        glued = bool(out) and out[-1]["t"][-1:].isalnum() and not toks[n - 1]["ws"]      # y «18-year-old»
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


def _unit(x: dict, each: list[int], toks: list) -> bool | None:
    """¿Va en la frase unida con guiones, como una sola palabra? None si por
    los guiones no puede ser: le faltan («peut être» no es «peut-être») o la
    cortan («of age» en «coming-of-age»)."""
    if any(j and not (toks[i]["hy"] and each[n] == i - 1) for n, (i, j) in enumerate(zip(each[1:], x["joints"][1:], strict=True))):
        return None
    after = toks[each[-1] + 1] if each[-1] + 1 < len(toks) else {"hy": False}
    if not x["verb"] and (toks[each[0]]["hy"] or after["hy"] and _norm(after["t"]) not in ("là", "ci")):
        return None
    inside = [toks[i]["hy"] or toks[i - 1]["t"][-1] in "'’" for i in each[1:]]
    return all(inside) and any(toks[i]["hy"] for i in each[1:]) and each[-1] - each[0] == len(each) - 1


def _spelled(entry: str, each: list[int], toks: list, code: str) -> str:
    """La entrada con las mayúsculas que lleva en la frase. El índice está en
    minúsculas, y en alemán «zum beispiel» es una falta de ortografía.

    Al empezar la frase, o si va toda en mayúsculas, la letra no dice nada:
    solo cuenta que sea un nombre propio o, en alemán, un sustantivo."""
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
    """Todas las expresiones de la frase, con las palabras que la forman."""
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
                if x["sure"] and idioms.spoiled(code, x["raw"], _norm(after)):
                    continue
                spelled = _spelled(x["entry"], each, toks, code)
                if joined and not x["verb"]:         # el diccionario trae «top notch», y la frase dice «top-notch»
                    spelled = spelled.replace(" ", "-")
                out.append({**x, "spelled": spelled, "joined": joined, "doubtful": x["doubtful"] and not joined, "found": tuple(_norm(toks[i]["t"]) for i in idx),
                            "span": tuple(_norm(t["t"]) for t in toks[idx[0]:idx[-1] + 1])})

    def order(x):
        # a igualdad, el modismo escrito tal cual: «tinc ganes» es «tenir ganes», no «tenir gana»
        same = -len(set(x["words"]) & set(x["found"])) if x["sure"] or x["joined"] else 0
        # y con guion antes que nada: «stuck-up» no es el verbo «stick up»
        return (not x["sure"], not x["joined"], same if x["joined"] else 0, x["joined"] and x["verb"],
                -x["content"], x["source"], -len(x["words"]), same, x["entry"])
    return sorted(out, key=order)


def _several(rows: list) -> dict:
    """Las tres primeras y, en «all», todas: main pone delante las que dice la
    frase. Las larguísimas («esperar/aguardar con entusiasmo…»), al final."""
    es = sorted((r[0] for r in rows), key=lambda t: len(t) > _LONG)
    return {"es": ", ".join(es[:3]), "label": "", "en": "", "all": es}


def _meaning(x: dict, book) -> dict | None:
    """Su traducción: la de idioms.py, la de WikDict, la glosa del Wikcionario, el
    bidix o el argot."""
    if x["sure"]:                     # en «all», también lo de WikDict: «laisser tomber» puede ser soltar
        from . import languages
        es = next(es for n, _, es in idioms.entries(languages.active_code()) if n == x["raw"])
        more = _several(wikdict.translations(x["raw"]))["all"]
        return {"es": es, "label": "", "en": "", "all": list(dict.fromkeys(es.split(", ") + more))}
    for term in dict.fromkeys((x["raw"], x["entry"])):
        rows = wikdict.translations(term)
        rows = [r for r in rows if (r[1] == "verb") == x["verb"]] or rows
        rows = [r for r in rows if not r[0].startswith("-")]       # «-ando»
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
    """[{entry, pos, es, label, en, doubtful}] de lo seleccionado, la mejor antes.

    Con una palabra, las expresiones de la frase en las que entra. Con
    varias, solo la que es justo eso, como en la frase o en el diccionario."""
    sel = split(selection)
    if not sel or not _SPLIT.search(sentence or ""):
        return []
    from . import languages
    article = len(sel) == 1 and sel[0] in _set(_LIGHT, languages.active_code())
    out = []
    for x in in_sentence(sentence, book):
        if x["doubtful"] and article:
            continue                         # «la» en «la nuit»
        fits = (sel in (x["words"], x["found"], x["span"]) if len(sel) > 1
                else sel[0] in x["found"])
        if fits and (m := _meaning(x, book)):
            out.append({"entry": x["spelled"], "pos": x["pos"], "doubtful": x["doubtful"], "sure": x["sure"],
                        "joined": x["joined"]} | m)
    return out
