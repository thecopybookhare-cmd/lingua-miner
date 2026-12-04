"""Rangos de frecuencia del corpus (wordfreq) lematizados, y marcado en
masa de vocabulario conocido (estilo Language Reactor)."""

_RANKS: dict = {}   # {idioma: {lema: rango}}
_N = 5000


def ranks(n: int = _N) -> dict[str, int]:
    """{lema: rango} para las n palabras más frecuentes del idioma activo.
    Las formas se lematizan con el diccionario de formas; la primera
    aparición (rango más alto) gana."""
    from . import languages
    code = languages.active_code()
    if code not in _RANKS:
        from wordfreq import top_n_list

        from . import forms
        out: dict[str, int] = {}
        for i, w in enumerate(
                top_n_list(languages.PROFILES[code]["wordfreq"], n), start=1):
            cands = forms.lookup(w)
            lemma = (cands[0][0] if cands else w).lower()
            out.setdefault(lemma, i)
        _RANKS[code] = out
    return _RANKS[code]


def bulk_known(con, top_n: int, lang: str = "ca") -> int:
    """Marca como 'known' los lemas de rango <= top_n que aún no tienen
    estado (nunca pisa learning/ignored/tracking)."""
    from . import db
    current = db.word_statuses(con, lang)
    marked = 0
    for lemma, rank in ranks().items():
        if rank <= top_n and lemma not in current:
            db.set_word_status(con, lemma, "known", lang)
            marked += 1
    return marked


def _lemma_of(w: str, forms, nlp) -> str:
    """Lema de una palabra SUELTA, que no es lo mismo que dentro de una frase.

    spaCy necesita contexto: con «gos» a pelo devuelve «gosar» (atreverse), no
    «gos» (perro), porque sin frase alrededor lo toma por verbo. Importar así
    marcaba miles de lemas equivocados — y venía pasando desde que existe el
    sembrado desde Anki.

    El diccionario de formas sí acierta (su primer candidato para «gos» es
    «gos»), así que manda él. Sin diccionario de formas se usa la palabra tal
    cual: quedarse en la forma superficial es peor que nada, pero mucho mejor
    que marcar como conocida una palabra que el usuario no ha dicho.
    """
    w = (w or "").strip()
    cands = forms.lookup(w)
    if cands:
        return cands[0][0].lower().strip()
    return w.lower()


def seed_words(con, words: list[str], lang: str = "ca") -> dict:
    """Marca como 'known' una lista de palabras ya sabidas.

    Lematiza cada una con el modelo del idioma activo (así «coneixes» y
    «conèixer» cuentan como el mismo lema) y nunca pisa un estado existente:
    lo que ya marcaste a mano manda.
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


# ---------- sembrado desde un mazo de Anki ----------
#
# Antes se leía el primer campo de cada nota, estudiada o no. En los mazos de
# francés de un usuario eso daba: Refold FR1K, 0 palabras (el primer campo es el
# número de tarjeta); «Frances 500…», palabras españolas marcadas como
# francesas (el anverso es la traducción); y el de 5.000, 5.000 «conocidas»
# con 64 tarjetas estudiadas. Ahora cuenta solo lo estudiado, y de cada tipo
# de nota se lee el campo que está en el idioma que estudias.

KNOWN_IVL = 21          # días: la misma regla que /api/anki/sync-statuses
_TOP = 100_000          # palabras de wordfreq con las que se decide el idioma
_RATIO = 8              # cuánto peor puede ser su rango que en español o inglés
_MIN_SCORE = 0.3        # parte de las notas en las que el campo tiene que acertar
_BASES = ("es", "en")   # las lenguas base de la app: de ahí suelen ser las traducciones
_RANK_LISTS: dict[str, dict[str, int]] = {}


def _rank_list(code: str) -> dict[str, int]:
    """{palabra: rango} de wordfreq. Sin tokenizar: vale también para el
    japonés y el chino, que para tokenizar pedirían MeCab o jieba."""
    if code not in _RANK_LISTS:
        from wordfreq import top_n_list
        _RANK_LISTS[code] = {w: i for i, w in enumerate(top_n_list(code, _TOP), start=1)}
    return _RANK_LISTS[code]


def clean_field(value: str) -> str:
    """El texto de un campo de Anki: sin HTML, sin [sound:…], sin entidades y
    sin las tildes con que los mazos de ruso marcan el acento (соба́ка), que
    los subtítulos no llevan. Antes pasa a NFC: así la é del francés es una
    sola letra y conserva la suya."""
    import html
    import re
    import unicodedata
    text = re.sub(r"\[sound:[^\]]*\]", " ", value or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = unicodedata.normalize("NFC", text).replace("́", "").replace("̀", "")
    return " ".join(text.split())


def _entry_words(text: str) -> list[str]:
    """Las palabras de una entrada de vocabulario (1–3, ≤ 40 caracteres); []
    si no lo es: vacía, un número, una frase entera."""
    from .nlp import _WORDLIKE
    if not text or len(text) > 40:
        return []
    words = _WORDLIKE.findall(text)
    return words if 1 <= len(words) <= 3 else []


def _key(word: str, code: str) -> str:
    """Cómo se busca una palabra en la lista de wordfreq: en minúsculas, con
    apóstrofo recto y, en chino, en simplificado. La lista es de chino
    simplificado (學校 está como 学校), y el cantonés usa la misma."""
    w = word.lower().replace("’", "'")
    if code == "zh":
        from wordfreq.chinese import simplify_chinese
        w = simplify_chinese(w)
    return w


def _in_language(word: str, code: str) -> bool:
    """¿La palabra es del idioma? Tiene que estar en su lista y no ser mucho
    más frecuente en español o en inglés: «buenos» sale en textos franceses
    (rango 12.731), pero en español es la 301."""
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
    """Las palabras de una entrada que votan su idioma. wordfreq parte las
    elisiones y los guiones (l'eau → l, eau; peut-être → peut, être) pero deja
    enteras otras palabras (aujourd'hui), así que la que no está entera en la
    lista vota por sus partes. Las letras sueltas no votan: «(n.f) mother» no
    es francés por la «n» y la «f»."""
    import re
    out: list[str] = []
    for w in _entry_words(text):
        parts = [w] if _key(w, code) in _rank_list(code) else re.split(r"['’-]", w)
        out += [p for p in parts if p and not (len(p) == 1 and p.isascii())]
    return out


def pick_fields(notes: list[dict], lang: str) -> dict[str, str]:
    """{tipo de nota: campo} con la palabra en el idioma que estudias.

    Una entrada es del idioma si todas las palabras que votan lo son. Con la
    mitad bastaba un artículo: «le but» pasaba por el «le» y el campo con
    artículo le ganaba al de la palabra sola.

    Un campo cuenta si sus entradas son del idioma en al menos el 30 % de las
    notas de su tipo; si no cuenta ninguno, el tipo no se lee (será de otro
    idioma). Entre los que cuentan gana el de más entradas distintas: un
    campo de género («masculin», «féminin») o de lección acierta en todas las
    notas, pero repite dos o tres valores. En empate, el de menos palabras por
    entrada (la palabra sola antes que con artículo) y luego el que va antes."""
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
    """Lemas de una entrada. Una palabra sola va por _lemma_of (spaCy sin
    contexto se equivoca, ver arriba). «une mère» o «l'eau» pasan por el
    mismo tokenizador que los subtítulos, así las claves coinciden."""
    words = _entry_words(text)
    if not words:
        return []
    if len(words) == 1 and not any(a in words[0] for a in "'’"):
        return [_lemma_of(words[0], forms, nlp)]
    return [t["lemma"] for t in nlp.tokenize(text) if t["is_word"] and t["lemma"]]


def deck_statuses(notes: list[dict], lang: str) -> tuple[dict[str, str], list[str]]:
    """({lema: "known"|"learning"}, campos leídos) de las notas estudiadas.

    Con 21 días o más de intervalo la palabra es conocida; con menos, la
    estás aprendiendo. Si sale en varias notas, manda la de intervalo mayor."""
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
    """Siembra el vocabulario con lo que ya estudiaste en un mazo de Anki.

    Lo que ya tiene estado no se toca, con una excepción que pidió el usuario
    (3-dic): al volver a importar, la palabra en aprendiendo cuya tarjeta ya
    maduró pasa a conocida. Si no, las de un mazo que estás estudiando se
    quedarían en aprendiendo para siempre. Una conocida nunca baja, y lo
    ignorado o seguido no se mira."""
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
