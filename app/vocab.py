"""Las palabras más frecuentes del idioma (wordfreq), una por entrada del
diccionario, y marcado en masa de las conocidas (estilo Language Reactor)."""
import json
import re
import threading
import unicodedata

_WORDS: dict = {}   # {idioma: (de qué se hizo, [(lema, cómo se enseña)])}
_LOCK = threading.Lock()
# Palabras de la lista. Un C1 empieza hacia las 5.000 y un C2, hacia las 8.000 o
# 9.000 (Milton 2022, con Nation 2006): 15.000 pasan de largo el C2, y hasta ahí
# wordfreq sigue dando palabras corrientes («tact», «empressement»).
_N = 15_000
_FORMS = 100_000    # formas de wordfreq de las que salen: «is», «was» y «are» son una
_BLOCK = 10_000     # se miran por tandas, hasta tener las que hacen falta
_VERSION = 4        # súbelo si cambia cómo se hace la lista
# Las palabras de una letra. Las demás letras sueltas son trozos («l'», «'s»)
_ONE = {"en": "ai", "fr": "aàyô", "ca": "aio", "es": "aeouy", "pt": "aàeéoó", "it": "aeèio", "nl": "u",
        "ru": "аивкосуя"}
# En chino, japonés y coreano muchas palabras son de una letra; sueltas, las del
# katakana («ヮ») y las piezas del coreano («ㅋ») no lo son
_CJK = {"zh", "yue", "ja", "ko"}
_ONE_CJK = re.compile("[ぁ-ゟ々一-鿿가-힣]")
_NAMES = {"name", "np", "PROPN"}
_WHOLE = .75        # un diccionario que trae menos de esto de lo más usado es pequeño


def words() -> list[tuple[str, str]]:
    """[(lema, cómo se enseña)] de las 15.000 más frecuentes, de más a menos.

    El lema es el de los subtítulos, que es con el que se guarda si la conoces.
    Hacer la lista cuesta unos segundos: se guarda en el disco, y se vuelve a
    hacer si llega el modelo del idioma o un diccionario."""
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
    """La palabra de un lema: «clau1» es «clau», y «de+el», «de»."""
    return re.sub(r"(?<=\D)\d+$", "", lemma.split("+")[0])


def _bare(word: str) -> str:
    """Sin acentos: «gràcies» → «gracies»."""
    return "".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c))


def _traditional():
    """Pasa del chino simplificado de wordfreq a los caracteres tradicionales de
    los subtítulos cantoneses, con las palabras del diccionario: «电梯» es
    «電梯». Lo que no trae y las letras sueltas, letra a letra, cada una como en
    las palabras que más se usan. Sin diccionario, se queda igual."""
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
        """Sus categorías en el diccionario. El coreano guarda los verbos por la
        raíz («노랗») y el diccionario los trae con «다»."""
        return cats.get(word) or (cats.get(word + "다", set()) if code == "ko" else set())

    def rarer(form: str, word: str) -> float:
        return zipf_frequency(form, wf) - zipf_frequency(word, wf)

    def lemma_of(form: str, lemma: str) -> str:
        """El lema que lleva en los subtítulos. Con la palabra suelta el modelo
        a veces se lo inventa: «pèr» de «père», «pense» de «pense»."""
        word, mine = _plain(lemma), kinds_of(form)
        if not cats and lemma and code not in _CJK and not zipf_frequency(word, wf):
            return form              # sin diccionario: «estadir», de «estado», no existe
        if not cats or not lemma:
            return lemma
        real = [v for v in verbs[form] if "verb" in cats.get(v, ())]
        if real and verbforms.sure(form):
            return real[0]           # «muss» también es un sustantivo, pero casi nunca
        known, odd = kinds_of(word), rarer(form, word) > 2
        if word != form and known and not odd:
            return lemma
        if real and mine <= {"verb"}:
            return max(real, key=lambda v: zipf_frequency(v, wf))
        if odd:                      # «copa» no es de «copar»; «lui» sí sale como «luire»
            return form if not known or mine & {"noun", "adj"} else lemma
        return form if mine - {"verb"} else lemma

    def is_word(word: str) -> bool:
        """¿Es de este idioma, y no una letra suelta o una palabra inglesa?"""
        if (code in _CJK or code == "ru") and word.isascii():
            return False
        if len(word) > 1:
            return True
        return bool(_ONE_CJK.match(word)) if code in _CJK else word in _ONE.get(code, "")

    out: dict[str, str] = {}
    to = _traditional() if code == "yue" else None
    whole = None                     # ¿el diccionario trae casi todo lo que más se usa?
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
                continue             # «gracies» es «gràcies» mal escrito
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
                continue             # «xx», «etc»; con un diccionario pequeño, «the» en portugués
            if rarer(form, word) > 1 and cats.get(form, set()) & _NAMES:
                continue             # «Paris» no es el plural de «pari»
            # spaCy dice que «lui» es «luire»: se guarda así, pero no se enseña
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
    """{lema: rango} de las palabras más frecuentes del idioma activo."""
    return {lemma: i for i, (lemma, _) in enumerate(words(), start=1)}


def bulk_known(con, top_n: int, lang: str = "ca", skip=()) -> dict:
    """Marca como conocidas las top_n primeras que aún no tienen estado (nunca
    pisa learning/ignored/tracking), salvo las de skip: las que el usuario ha
    dicho que no conoce, que si estaban en conocidas dejan de estarlo."""
    from . import db
    current, skip = db.word_statuses(con, lang), {str(w).strip().lower() for w in skip}
    first = [lemma for lemma, _ in words()[:top_n]]
    new = [w for w in first if w not in current and w not in skip]
    forgotten = [w for w in first if w in skip and current.get(w) == "known"]
    db.set_word_statuses(con, new, "known", lang)
    db.set_word_statuses(con, forgotten, "unknown", lang, by_hand=True)
    return {"marked": len(new), "lemmas": new, "forgotten": forgotten}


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
