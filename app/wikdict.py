"""Glosas del Wikcionario por idioma (extracciones de kaikki.org), en el
idioma base activo: las españolas para base es, las inglesas para base en.

Antes solo había españolas, así que quien estudiaba con base inglesa se
quedaba sin ninguna definición — solo con la traducción neural de la frase.

Descarga única por (idioma, base) y offline después. Degradación total a [] si
no está disponible.

Hay dos formatos de origen. Los JSONL de kaikki (uno por idioma) y, para el
español con base inglesa, el sqlite de WikDict: el JSONL inglés del español
pesa ~1 GB y WikDict trae las mismas traducciones es→en en 11 MB. El chino y el
cantonés tienen los suyos, CC-CEDICT y CC-Canto (CC BY-SA). Todos acaban en el
mismo índice glosses(word, pos, gloss), así que lookup() no distingue de dónde
vino.
"""
import io
import json
import re
import sqlite3
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

import requests

from . import config, failures, sqlshare

_CONS: dict = {}          # (code, base) -> conexión sqlite (o None si falló)
_WD: dict = {}            # (code, base) -> conexión al índice de WikDict, si lo hay
_FOLDS: dict = {}         # (code, base) -> {forma sin acentos: [entradas con acento]}
_FOLDS_LOCK = threading.Lock()
_THREADS: dict = {}       # (code, base) -> hilo que baja lo que falta
_FOUND: dict = {}         # (code, base) -> {archivo: conexión} de las que ya están
_FAILED_AT: dict = {}     # (code, base) -> cuándo falló la última descarga
_LOCK = threading.Lock()
_FIRST_WAIT = 3.0         # segundos que espera la primera palabra si no hay nada


def build_from_lines(lines, db_path: Path):
    """Vuelca un JSONL de kaikki a un índice sqlite word->glosas.

    Recibe un iterable de líneas, no el texto entero: los extractos ingleses
    llegan a 153 MB (chino) y cargarlos en memoria dos veces era gratuito
    cuando solo había españoles de 1-8 MB, pero ya no.
    """
    tmp = db_path.with_suffix(".part")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")

    def rows():
        seen = set()
        for line in lines:
            try:
                d = json.loads(line)
            except Exception:
                continue
            w = (d.get("word") or "").strip().lower()
            if not w:
                continue
            pos = d.get("pos") or ""
            for s in d.get("senses") or []:
                for g in s.get("glosses") or []:
                    g = " ".join(g.split())
                    key = (w, g.lower())
                    if g and key not in seen:
                        seen.add(key)
                        yield w, pos, g
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", rows())
    con.execute("CREATE INDEX ix_gw ON glosses(word)")
    con.commit()
    con.close()
    # rename atómico: un corte a media construcción no deja un índice a medias
    # que luego parecería válido
    tmp.replace(db_path)


# WikDict guarda la categoría en español dentro del lexentry
# ("spa/gato__sustantivo_masculino__1"); el popup con base inglesa muestra las
# de kaikki ("noun", "verb"…), así que se traducen las que importan.
_WIKDICT_POS = {
    "sustantivo_propio": "name", "sustantivo": "noun", "verbo": "verb",
    "adjetivo": "adj", "adverbio": "adv", "locución": "phrase",
    "pronombre": "pron", "preposición": "prep", "conjunción": "conj",
    "artículo": "article", "interjección": "intj", "sufijo": "suffix",
    "prefijo": "prefix", "refrán": "proverb",
    # los sqlite X-es de WikDict vienen del Wikcionario de X: en alemán
    # («deu/Hund__Substantiv__1»)
    "Substantiv": "noun", "Eigenname": "name", "Vorname": "name",
    "Nachname": "name", "Toponym": "name", "Verb": "verb", "Adjektiv": "adj",
    "Präposition": "prep", "Konjunktion": "conj", "Subjunktion": "conj",
    "Artikel": "article", "Interjektion": "intj", "Grußformel": "intj",
    "Numerale": "num", "Redewendung": "phrase", "Wortverbindung": "phrase",
    "Sprichwort": "proverb", "Abkürzung": "abbrev", "Suffix": "suffix",
    "Präfix": "prefix",
    # en francés («fra/sournois__adjectif__1»); «nom_propre» antes que «nom»
    "nom_propre": "name", "prénom": "name", "nom_de_famille": "name",
    "nom": "noun", "verbe": "verb", "adjectif": "adj", "adverbe": "adv",
    "pronom": "pron", "préposition": "prep", "conjonction": "conj",
    "interjection": "intj", "article": "article", "locution": "phrase",
    "suffixe": "suffix", "préfixe": "prefix",
    # en inglés («eng/kind__Noun__1»), con los nombres que usa kaikki
    "Proper_noun": "name", "Noun": "noun", "Adjective": "adj", "Prepositional_phrase": "prep_phrase",
    "Preposition": "prep", "Postposition": "postp", "Phrase": "phrase", "Interjection": "intj",
    "Pronoun": "pron", "Conjunction": "conj", "Determiner": "det", "Article": "article",
    "Numeral": "num", "Number": "num", "Particle": "particle", "Proverb": "proverb", "Prefix": "prefix",
}
# «Personalpronomen», «Lokaladverb», «Modalpartikel»…
_WIKDICT_POS_END = {"pronomen": "pron", "adverb": "adv", "partikel": "particle"}


def _wikdict_pos(lexentry: str | None) -> str:
    parts = (lexentry or "").split("__")
    if len(parts) < 3:
        return ""            # filas sin lexentry: vienen de tablas de traducción
    raw = parts[1]
    for k, v in _WIKDICT_POS.items():
        if raw.startswith(k):
            return v
    for k, v in _WIKDICT_POS_END.items():
        if raw.lower().endswith(k):
            return v
    return raw.replace("_", " ")


def build_from_wikdict(src: Path, db_path: Path):
    """Convierte un sqlite bilingüe de WikDict al índice glosses de siempre.

    Una fila por grupo de traducciones ("cat | tomcat" → "cat, tomcat"),
    ordenadas por importancia para que el LIMIT de lookup() se quede con las
    acepciones principales. WikDict repite a veces el mismo grupo en otro
    orden ("house | home" y "home | house"): se descarta el duplicado.
    """
    tmp = db_path.with_suffix(".part")
    if tmp.exists():
        tmp.unlink()
    out = sqlite3.connect(str(tmp))
    out.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    inp = sqlite3.connect(f"file:{src}?mode=ro", uri=True)

    def rows():
        seen = set()
        q = ("SELECT written_rep, lexentry, trans_list FROM translation_grouped "
             "ORDER BY lower(written_rep), lexentry IS NULL, importance DESC")
        for word, lex, trans in inp.execute(q):
            w = (word or "").strip().lower()
            items = [t.strip() for t in (trans or "").split("|") if t.strip()]
            if not w or not items:
                continue
            key = (w, frozenset(i.lower() for i in items))
            if key in seen:
                continue
            seen.add(key)
            yield w, _wikdict_pos(lex), ", ".join(items)
    try:
        out.executemany("INSERT INTO glosses VALUES (?,?,?)", rows())
        out.execute("CREATE INDEX ix_gw ON glosses(word)")
        out.commit()
    finally:
        out.close()
        inp.close()
    tmp.replace(db_path)


# «問題 问题 [wen4 ti2] {man6 tai4} /question/problem/ # nota»: tradicional,
# simplificado, pinyin, la pronunciación cantonesa (solo CC-Canto) y las glosas
_CEDICT = re.compile(r"(\S+) (\S+) \[([^\]]*)\](?: \{.*\})? /(.*)/")
_CEDICT_REF = re.compile("([⺀-\U0003ffff]+)\\|([⺀-\U0003ffff]+)")      # «個|个»
_CEDICT_SKIP = re.compile(r"CL:|(?:Taiwan|also) pr\. |Kangxi radical ")
_CEDICT_LAST = re.compile(r"surname |(?:\w+ )?variant of |see (?:also )?\W|used in ")
# Con mayúscula en el pinyin van los nombres propios, pero también los países,
# los idiomas, los meses y los días: esos son palabras que aprender
_CEDICT_NAME = re.compile(r"surname |.*\(.*\d{3}|.*\b(?:city|province|county|prefecture|district|town|township|river|"
                          r"company|newspaper|dynasty|given name|name of)\b")


_PARTICLES = set("的地得了着著")


def build_from_cedict(text: str, db_path: Path, code: str):
    """Convierte un diccionario en formato CEDICT al índice glosses de siempre.

    El chino se busca en los dos tipos de caracteres. El cantonés, solo en los
    tradicionales, que son los de sus subtítulos; y lo que CC-Canto marca como
    propio del cantonés va primero: «睇» es «mirar» antes que «despreciar».
    Si una palabra se lee de varias formas, antes la que más sentidos tiene
    («看», mirar; no cuidar), salvo en las partículas."""
    entries: dict[str, dict[str, tuple]] = {}
    for line in text.splitlines():
        m = _CEDICT.match(line)
        if not m:
            continue                                   # los comentarios («# …»)
        trad, simp, pinyin, rest = m.groups()
        glosses = re.split(r"(?<! )/(?! )", rest)      # «he / she / it» es una
        proper = pinyin[:1].isupper()
        name = "name" if proper and any(map(_CEDICT_NAME.match, glosses)) else ""
        for word in dict.fromkeys([trad] if code == "yue" else [simp, trad]):
            have = entries.setdefault(word, {})
            particle = word in _PARTICLES and pinyin.endswith("5")
            for raw in glosses:
                g = _CEDICT_REF.sub(r"\1" if code == "yue" else r"\2", raw)
                g = " ".join(re.sub(r"\[[^\]]*\]|\(CL:[^)]*\)", "", g).split())
                if not g or _CEDICT_SKIP.match(raw) or re.fullmatch(r"(?:\w+ )?variant of " + re.escape(word), g):
                    continue
                order = (2 if _CEDICT_LAST.match(g) else 1 if proper else 0, "(Cantonese)" not in g,
                         "# adapted" not in line, not particle, -len(glosses))
                old = have.get(g.lower())
                if old is None or order < old[0]:
                    have.pop(g.lower(), None)          # que vaya con las de su lectura
                    have[g.lower()] = (order, name, g)
    tmp = db_path.with_suffix(".part")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(str(tmp))
    con.execute("CREATE TABLE glosses (word TEXT, pos TEXT, gloss TEXT)")
    con.executemany("INSERT INTO glosses VALUES (?,?,?)", (
        (word, pos, g) for word, have in entries.items()
        for _, pos, g in sorted(have.values(), key=lambda x: x[0])))
    con.execute("CREATE INDEX ix_gw ON glosses(word)")
    con.commit()
    con.close()
    tmp.replace(db_path)


def build(jsonl_text: str, db_path: Path):
    """Compat: misma construcción a partir del texto completo."""
    build_from_lines(jsonl_text.splitlines(), db_path)


def _url_for(code: str, base: str) -> str | None:
    from . import languages
    p = languages.PROFILES.get(code) or {}
    return p.get("wikdict_url_en") if base == "en" else p.get("wikdict_url")


def _extra_url_for(code: str, base: str) -> str | None:
    """Segunda fuente (un sqlite de WikDict) para un par con poca cobertura."""
    from . import languages
    p = languages.PROFILES.get(code) or {}
    return (p.get("wikdict_extra") or {}).get(base)


def _open(url: str, dbp: Path, code: str = ""):
    """Índice de una fuente, descargándolo y construyéndolo si falta."""
    if not dbp.exists():
        if url.endswith(".zip"):
            with requests.get(url, timeout=600) as r:
                r.raise_for_status()
                with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                    text = z.read(z.namelist()[0]).decode("utf-8-sig")
            build_from_cedict(text, dbp, code)
        elif url.endswith((".sqlite3", ".sqlite")):
            src = dbp.with_suffix(".src.part")
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                with open(src, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            try:
                build_from_wikdict(src, dbp)
            finally:
                src.unlink(missing_ok=True)
        else:
            # Se indexa según llega, sin guardar el JSONL: los extractos
            # ingleses pesan cientos de MB y quedaban en disco para
            # siempre. Además, un JSONL cortado a media descarga se daba
            # por bueno en el siguiente arranque.
            with requests.get(url, stream=True, timeout=600) as r:
                r.raise_for_status()
                # iter_lines lee de 512 en 512 bytes por defecto: con
                # cientos de MB son millones de lecturas.
                build_from_lines(r.iter_lines(chunk_size=1 << 16), dbp)
    return sqlshare.connect(dbp)


def _drop_stale_jsonl():
    """Las versiones anteriores dejaban el JSONL descargado junto al índice
    (hasta ~1 GB por idioma). Ya no se usa: se borra. Y los índices del chino y
    del cantonés sacados del Wikcionario, que ya no se leen."""
    for p in (*config.MODELS_DIR.glob("wikdict-*.jsonl"),
              *(config.MODELS_DIR / f"wikdict-{c}-en.sqlite" for c in ("zh", "yue"))):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def _end(url: str, end: str = "") -> str:
    """Cómo acaba el nombre del índice: «-wd», el de WikDict; «-cedict»."""
    return "-" + re.split(r"[_-]", url.rsplit("/", 1)[-1])[0] if url.endswith(".zip") else end


def _key() -> tuple[str, str]:
    from . import languages
    return languages.active_code(), languages.base_code()


def _cons() -> list:
    """Conexiones a las fuentes de glosas del par activo, en orden de
    preferencia: el Wikcionario primero (definiciones), WikDict después.

    Lo que falta se baja en segundo plano y se añade al llegar. Antes se
    bajaba aquí mismo, y las palabras buscadas mientras tanto se quedaban
    también sin las fuentes que ya estaban en el disco."""
    key = _key()
    th = None
    with _LOCK:
        first = key not in _CONS
        if first or failures.retry_due(_FAILED_AT, _THREADS, key):
            code, base = key
            suffix = f"{code}-{base}" if base != "es" else code   # compat: es sin sufijo
            _drop_stale_jsonl()
            sources = [(u, config.MODELS_DIR / f"wikdict-{suffix}{_end(u, end)}.sqlite")
                       for u, end in ((_url_for(code, base), ""),
                                      (_extra_url_for(code, base), "-wd")) if u]
            found = _FOUND[key] = {} if first else _FOUND.get(key, {})
            for url, dbp in sources:
                if dbp not in found and dbp.exists():
                    _add(key, found, url, dbp)
            _publish(key, sources, found)
            missing = [s for s in sources if not s[1].exists()]
            if missing:
                th = _THREADS[key] = threading.Thread(
                    target=_fetch, args=(key, sources, missing, found),
                    daemon=True, name=f"wikdict-{suffix}")
                th.start()
    if th and first and not _CONS[key]:
        # sin nada en el disco, un momento: los extractos en español son de
        # 1-8 MB y suelen llegar a tiempo para esta misma palabra
        th.join(_FIRST_WAIT)
    v = _CONS[key]
    return v if isinstance(v, list) else ([v] if v is not None else [])


def _add(key: tuple, found: dict, url: str, dbp: Path):
    try:
        found[dbp] = _open(url, dbp, key[0])
        failures.forget(f"wikdict-{key}-{dbp.stem}")
    except Exception as e:                             # noqa: BLE001
        failures.warn_once(
            f"wikdict-{key}-{dbp.stem}",
            f"sin glosas del Wikcionario para {key[0]} (base {key[1]}): el "
            "popup se quedará sin definiciones", e)


def _publish(key: tuple, sources: list, found: dict):
    _CONS[key] = [found[dbp] for _, dbp in sources if dbp in found] or None
    for _, dbp in sources:
        if dbp in found and dbp.stem.endswith("-wd"):
            _WD[key] = found[dbp]


def _fetch(key: tuple, sources: list, missing: list, found: dict):
    try:
        for url, dbp in missing:
            _add(key, found, url, dbp)
            with _LOCK:
                _publish(key, sources, found)
            with _FOLDS_LOCK:
                _FOLDS.pop(key, None)      # el índice sin acentos era sin esta fuente
    finally:
        if all(dbp in found for _, dbp in missing):
            _FAILED_AT.pop(key, None)
        else:
            _FAILED_AT[key] = time.time()
        _THREADS.pop(key, None)


def pending() -> bool:
    """¿Se está bajando alguna fuente del par activo?"""
    return _key() in _THREADS


def prepare():
    """Deja las fuentes listas, esperando a la descarga si hace falta."""
    if _key() in _FAILED_AT:
        _FAILED_AT[_key()] = 0.0            # quien pulsa «Descargar» no espera la pausa
    _cons()
    th = _THREADS.get(_key())
    if th:
        th.join()


def _apostrophes(term: str) -> tuple[str, str]:
    """WikDict escribe «d’accord»; los subtítulos, muchas veces «d'accord»."""
    t = term.strip().lower()
    return t.replace("’", "'"), t.replace("'", "’")


def _clean(gloss: str) -> str:
    """WikDict pone un espacio de ancho cero junto a las barras
    («esperar/aguardar»): no se ve, pero acababa en las tarjetas."""
    return gloss.replace("\u200b", "")


def lookup(term: str, limit: int = 6) -> list[tuple[str, str]]:
    """[(glosa, pos)] para el término, en el idioma base activo."""
    from . import languages
    if not term:
        return []
    out: list[tuple[str, str]] = []
    for con in _cons():
        rs = con.execute(
            "SELECT gloss, pos FROM glosses WHERE word IN (?,?) LIMIT ?",
            (*_apostrophes(term), limit)).fetchall()
        have = {g.lower() for g, _ in out}             # CC-Canto copia algunas de CC-CEDICT
        out += [(_clean(g), p) for g, p in rs if _clean(g).lower() not in have][:limit - len(out)]
        if len(out) >= limit:
            break
    if not out and not term.endswith("다") and languages.active_code() == "ko":
        return lookup(term + "다", limit)    # el modelo da la raíz del verbo: «모르», de «모르다»
    return out


def translations(term: str, pos: str = "") -> list[tuple[str, str]]:
    """[(traducción, pos)] de WikDict para el término: una por una, sin repetir.
    Con pos, antes las de esa categoría: «kind» trae «especie» antes que «amable».

    El Wikcionario da definiciones («Sonrisa.»); WikDict, grupos de
    traducciones por acepción («astuto, marrullero, insidioso»). Sueltas
    sirven de acepciones cuando el bidix no trae la palabra: «sournois» no
    está en él, y el traductor, con la palabra sola, decía «asquerosa»."""
    if not term or not term.strip():
        return []
    from . import languages
    _cons()                       # abre (o descarga) las fuentes del par activo
    con = _WD.get((languages.active_code(), languages.base_code()))
    if con is None:
        return []
    rows = con.execute("SELECT gloss, pos FROM glosses WHERE word IN (?,?)",
                       _apostrophes(term)).fetchall()
    if pos:                       # antes de quitar repetidas: «atrás» también sale como verbo
        rows.sort(key=lambda r: 0 if r[1] == pos else 2 if r[1] else 1)
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for gloss, p in rows:
        for item in _clean(gloss).split(", "):
            item = item.strip()
            if item and item.lower() not in seen:
                seen.add(item.lower())
                out.append((item, p))
    return out


def categories(words) -> dict[str, set[str]]:
    """{palabra: sus categorías} de las que estén en algún diccionario."""
    out: dict[str, set[str]] = {}
    words = list(words)
    for con in _cons():
        for i in range(0, len(words), 500):
            part = words[i:i + 500]
            for w, p in con.execute(f"SELECT DISTINCT word, pos FROM glosses WHERE word IN ({','.join('?' * len(part))})", part):
                out.setdefault(w, set()).add(p or "")
    return out


def headwords() -> set[str]:
    """Todas las palabras de los diccionarios abiertos."""
    return {w for con in _cons() for w, in con.execute("SELECT DISTINCT word FROM glosses")}


def signature() -> list:
    """Qué diccionarios hay abiertos: cambia cuando llega uno."""
    out = []
    for con in _cons():
        file = Path(con.execute("PRAGMA database_list").fetchone()[2] or "")
        out.append([file.name, file.stat().st_size if file.is_file() else 0])
    return out


# Letras latinas con diacrítico (Latin-1, Extended-A/B y Extended Additional):
# solo las entradas que llevan alguna van al índice sin acentos.
_ACCENTED = "*[À-ɏḀ-ỿ]*"


def _fold(text: str) -> str:
    """«Adéu» → «adeu»: en minúsculas y sin acentos, diéresis ni cedillas.

    Solo se quitan las marcas de las letras latinas. El dakuten japonés
    (が = か + ゛) y la breve de la «й» rusa también son marcas combinables,
    pero sin ellas es otra palabra."""
    out: list[str] = []
    for ch in unicodedata.normalize("NFD", text.strip().lower()):
        if unicodedata.combining(ch) and out and "a" <= out[-1] <= "z":
            continue
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def _folds() -> dict:
    """{forma sin acentos: [entradas con acento]} del par activo.

    Se hace la primera vez que hace falta, y solo con las entradas que llevan
    alguna letra acentuada: en catalán son unas 800 (3 ms); en el alemán con
    base inglesa, 72.000 de 345.000 (0,3 s). No se escribe en el índice
    descargado."""
    from . import languages
    key = (languages.active_code(), languages.base_code())
    with _FOLDS_LOCK:
        if key not in _FOLDS:
            index: dict[str, list[str]] = {}
            for con in _cons():
                rows = con.execute("SELECT DISTINCT word FROM glosses WHERE word GLOB ?",
                                   (_ACCENTED,)).fetchall()
                for (w,) in rows:
                    f = _fold(w)
                    if f != w and w not in index.setdefault(f, []):
                        index[f].append(w)
            _FOLDS[key] = index
        return _FOLDS[key]


def respellings(term: str) -> list[str]:
    """Entradas que solo se distinguen de `term` en los acentos: «adeu» → ["adéu"].

    Para la palabra que no tiene entrada tal cual: Netflix escribe «Adeu» y el
    diccionario solo conoce «adéu»; un texto anterior a la reforma de 2016
    escribe «sóc» y el diccionario trae «soc». Devuelve todas las que haya
    («italia»: «italià» e «itàlia»); elige quien llama."""
    f = _fold(term)
    if not f:
        return []
    out = list(_folds().get(f, ()))
    if lookup(f, limit=1):
        out.insert(0, f)
    return [w for w in out if w != term.strip().lower()]


def respellable(words) -> set[str]:
    """Las palabras a las que respellings() podría darles alguna entrada: las
    demás no hace falta buscarlas. Para una línea entera, el índice sin
    acentos se mira una sola vez (cada búsqueda en el diccionario lee los
    ajustes del disco)."""
    index = _folds()
    return {w for w in words if (f := _fold(w)) in index or f != w.strip().lower()}


# «plural of Klemme», «Participio pasado de vergehen»: gramática, no significado.
# «inflection of wellen:» trae además sus casos en las glosas siguientes.
_GRAM_EN = ("plural|singular|genitive|dative|accusative|nominative|gerund|participle|imperative|"
            "infinitive|subjunctive|preterite|comparative|superlative|feminine|masculine|neuter")
_FORM_OF = re.compile(
    rf"(?:inflection of .+|(?:[\w/-]+ ){{0,4}}(?:{_GRAM_EN})(?: [\w/]+){{0,3}} of [^,;]+"
    r"|(?:Forma del|Participio|Gerundio|Plural|Singular|Femenino|Masculino|Infinitivo|"
    r"(?:Primera|Segunda|Tercera)(?: y \w+)? persona)\b.* de(?:l verbo)? \S+)", re.I)
_FORM_CASE = re.compile(rf"(?:(?:first|second|third|strong|weak|mixed|past|present)[/ -].*)?\b(?:{_GRAM_EN})\b", re.I)


def meanings(glosses: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Las glosas que dicen qué significa, sin las que solo dicen qué forma es."""
    out, listing = [], None                 # listing: categoría de «inflection of X:»
    for g, p in glosses:
        if _FORM_OF.fullmatch(g):
            listing = p if g.endswith(":") else None
        elif listing != p or not _FORM_CASE.match(g):
            listing = None
            out.append((g, p))
    return out
