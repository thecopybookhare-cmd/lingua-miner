"""Tokenization, lemmas, POS (spaCy ca) + word frequency (wordfreq).

spaCy's ca_core_news_sm may be missing; degrade to a regex tokenizer with
lemma == lowercased form so the app still works.
"""
import re
import threading

_WORD = re.compile(r"[\w·]+(?:['’][\w·]+)*", re.UNICODE)

# What counts as a vocabulary word: letters with inner apostrophes/hyphens/punt
# volat («n'hi», «anem-hi», «l·l», «peut-être») and elisions at the edge
# («l'», «'s»). Numbers and oddities from auto subs («què?-no», «tant.-i») stay
# out of the word panel and the known %.
_WORDLIKE = re.compile(r"['’]?[^\W\d_]+(?:[·'’-][^\W\d_]+)*['’]?", re.UNICODE)


def is_wordlike(text: str) -> bool:
    return bool(_WORDLIKE.fullmatch(text))


_NLPS: dict = {}   # spaCy model per language
_FR_TABLES: dict = {}   # {the French model: what its lemmatizer knows}

# Bump to re-tokenize saved transcripts with old lemmas.
# v2: strict is_word (no numbers or tokens with inner punctuation) + ws.
# v3: German separable verbs («fängt … an» → «anfangen»).
# v4: German infinitives checked («komm» → «kommen»).
# v5: a line with words written without their accents («Adeu» → «Adéu») is
#     translated again: its saved translation left the word as is.
# v6: in Spanish and Korean, the lemma is a single word («hablar él» → «hablar»);
#     in Spanish, verbs with a pronoun or at the start of the sentence
#     («Dime» → «decir»), and in Russian, pronouns («меня» → «я»).
# v7: in French, no made-up lemmas («couronn», «vien»): see french_bases.py, which
#     also renames the words already stored.
# v8: in French and Catalan, the first word of a sentence isn't a name because of its
#     capital («Viens !» → «venir»): see sentence_starts.py. In all, the dash of a
#     dialogue isn't part of the word («-Oui»).
# v9: in Catalan, the right base among the several of the dictionary («penses» → «pensar»,
#     and not «pensa»; «cas», a case and not a dog): see catalan_bases.py.
# v10: two lines joined without a space are two sentences («bé?Sí» was one word). In French,
#     «on vit» is «vivre».
TOK_VERSION = 10

# Which entries of the Russian dictionary (OpenCorpora) are valid for each
# spaCy category, in order
_RU_KINDS = {"PRON": ("NPRO", "ADJF"), "DET": ("ADJF",), "ADJ": ("ADJF", "ADJS"), "NUM": ("NUMR", "ADJF"),
             "AUX": ("VERB", "INFN"), "VERB": ("VERB", "INFN"), "NOUN": ("NOUN",), "PROPN": ("NOUN",)}


def _russian_base(form: str, pos: str) -> str:
    """The lemma of a word that the Russian model has left as it was.

    spaCy doesn't lemmatize auxiliaries («были»), nor the rest when the case or
    gender it guesses aren't the dictionary's: «меня», «которые» and
    «недостатка» counted as separate words. With other languages it does
    nothing: only the Russian lemmatizer carries that dictionary."""
    model = _spacy()
    if pos not in _RU_KINDS or "lemmatizer" not in getattr(model, "pipe_names", ()):
        return form
    morph = getattr(model.get_pipe("lemmatizer"), "_morph", None)
    if morph is None:
        return form
    found: dict[str, list[str]] = {}
    for p in morph.parse(form):
        if p.is_known:
            found.setdefault(str(p.tag.POS), []).append(p.normal_form)
    for kind in _RU_KINDS[pos]:
        if kind in found:
            return form if form in found[kind] else found[kind][0]
    # spaCy got the category wrong: the first one that declines or conjugates
    bases = [b for kind, bs in found.items() if kind in {"NPRO", "ADJF", "NOUN", "VERB", "NUMR"} for b in bs]
    return bases[0] if bases else form


def _french_tables():
    """What the French lemmatizer knows, or None (see french_bases.py)."""
    from . import french_bases
    model = _spacy()
    if model not in _FR_TABLES:
        _FR_TABLES.clear()
        _FR_TABLES[model] = french_bases.Tables.of(model)
    return _FR_TABLES[model]


def _correct(form: str, lemma: str, pos: str, sentence: str = "", before: str = "",
             after: str = "") -> tuple[str, str]:
    """Fix spaCy's lemma with the Softcatalà forms dictionary.

    spaCy sm mangles capitalized sentence-initial forms ('Ets' -> 'et' NOUN);
    the forms dict is authoritative, spaCy only disambiguates homographs.
    before, after: the words around it, in lowercase.
    """
    from . import catalan_bases, forms, french_bases, languages, spanish_verbs
    cands = forms.lookup(form)
    if not cands and languages.active_code() == "es":
        return spanish_verbs.correct(form, lemma, pos, before, after, sentence)
    if not cands and languages.active_code() == "fr" and (tables := _french_tables()):
        return french_bases.correct(form, lemma, pos, sentence, tables)
    base = _russian_base(lemma, pos) if not cands and lemma == form.lower() else lemma
    if cands or base == lemma and languages.active_code() == "ca":
        return catalan_bases.correct(form, lemma, pos, before, after)
    return base, pos


def _head_morpheme(lemma: str) -> str:
    """The first word of the lemma, for the spaCy models that chain several.

    Spanish says that «hablarle» is «hablar él», which is in no dictionary.
    Korean returns «영화+를» (noun + particle) and «좋+ㄴ». Since each word's
    status is stored by lemma, without this the same word with two different
    particles would count as two different words and would never get marked as
    known.
    """
    from . import languages
    sep = languages.profile().get("lemma_split", " ")
    return next((part.strip() for part in lemma.split(sep) if part.strip()), lemma)


_UNSET = object()
_LOADING = threading.RLock()      # two words at once on starting loaded two copies


def _spacy():
    from . import languages, spacy_models
    code = languages.active_code()
    # get() and not `in` + []: forget_models() may empty the dict from the
    # download job's thread while another request tokenizes
    model = _NLPS.get(code, _UNSET)
    if model is not _UNSET:
        return model
    with _LOADING:
        model = _NLPS.get(code, _UNSET)
        if model is _UNSET:
            prof = languages.PROFILES[code]
            # The parser is only needed to join the separable particle with its
            # verb; it costs ~0.3 ms per sentence.
            off = ["ner"] if prof.get("separable_particles") else ["parser", "ner"]
            model = spacy_models.load(prof["spacy"], disable=off)
            if model and "lemmatizer" in model.pipe_names:
                _index_as_sets(getattr(model.get_pipe("lemmatizer"), "lookups", None))
            _NLPS[code] = model          # only once it is ready to use
    return model


def _index_as_sets(lookups) -> None:
    """The lemmatizer's words, in sets: spaCy brings them as lists, and French
    walks its whole list for every word it analyses. There are models that
    learn the lemmas and don't carry them (Italian, Portuguese, Dutch)."""
    if lookups and lookups.has_table("lemma_index"):
        index = lookups.get_table("lemma_index")
        for pos in list(index):
            index[pos] = set(index[pos])


def forget_models() -> None:
    """Forgets the loaded models and the missing ones: after downloading one, the
    next sentence already uses it, without restarting the app."""
    _NLPS.clear()
    _FR_TABLES.clear()


def forget_failure() -> None:
    """The active language's model was missing: look for it again, and if it is
    still missing, say so again."""
    from . import languages
    code = languages.active_code()
    if _NLPS.get(code, _UNSET) is None:
        _NLPS.pop(code, None)


def freq_badge(zipf_value: float) -> str:
    if zipf_value >= 5.0:
        return "common"
    if zipf_value >= 3.3:
        return "medium"
    return "rare"


_ZIPF_WARNED: set = set()


def zipf(word: str) -> float:
    """Zipf frequency of the word in the active language.

    Returning 0.0 silently hid a serious failure: Chinese needs jieba
    (wordfreq[jieba]) to tokenize, and without it ALL words came out with zipf
    0; that is, the whole i+1 recommendation stopped working without anything
    saying so. Now it warns once per language.
    """
    from . import languages
    lang = languages.profile()["wordfreq"]
    try:
        from wordfreq import zipf_frequency
        return zipf_frequency(word, lang)
    except Exception as e:                       # noqa: BLE001
        if lang not in _ZIPF_WARNED:
            _ZIPF_WARNED.add(lang)
            import logging
            logging.getLogger("nlp").warning(
                "sin frecuencias para «%s» (%s): la recomendación i+1 no podrá "
                "priorizar palabras", lang, e)
        return 0.0


def _zipf_of(surface: str, lemma: str) -> float:
    """Frequency of the form; if it isn't in the list, the lemma's.

    In Korean «봤어요» doesn't appear (it's a conjugated form) and came out as
    0, that is, discarded as rare when it's among the most common. The lemma is
    there.
    """
    z = zipf(surface)
    if z <= 0 and lemma and lemma != surface.lower():
        z = zipf(lemma)
    return z


def naive_tokenize(text: str) -> list[dict]:
    # "ws": original whitespace after the token; the frontend rebuilds the exact
    # text (contractions like «dels» aren't split into «d els»)
    toks, i = [], 0
    for m in _WORD.finditer(text):
        if m.start() > i:
            gap = text[i:m.start()]
            if gap.strip():
                if toks:
                    toks[-1]["ws"] = " " if gap[:1].isspace() else ""
                toks.append({"t": gap.strip(), "lemma": "", "pos": "",
                             "is_word": False, "zipf": 0.0,
                             "ws": " " if gap[-1:].isspace() else ""})
        w = m.group(0)
        word = is_wordlike(w)
        lemma, pos = _correct(w, w.lower(), "") if word else ("", "")
        toks.append({"t": w, "lemma": lemma, "pos": pos,
                     "is_word": word, "zipf": zipf(w) if word else 0.0,
                     "ws": " " if text[m.end():m.end() + 1].isspace() else ""})
        i = m.end()
    tail = text[i:].strip()
    if tail:
        if toks:
            toks[-1]["ws"] = " " if text[i:i + 1].isspace() else ""
        toks.append({"t": tail, "lemma": "", "pos": "", "is_word": False,
                     "zipf": 0.0, "ws": ""})
    return toks


_UMLAUT = str.maketrans("äöü", "aou")


def _infinitive_guesses(form: str, lemma: str) -> list[str]:
    """Possible infinitives of a conjugated verb. spaCy sm sometimes fails
    («stehst» → «stehsen», the imperative «Komm» → «komm»): it also tries
    removing the ending, with and without the umlaut («fängt» → «fangen»)."""
    f = form.lower()
    out = [lemma.lower()]
    for suf in ("est", "st", "et", "t", "e", "en", "n", ""):
        if suf and not f.endswith(suf):
            continue
        stem = f[:len(f) - len(suf)] if suf else f
        if len(stem) < 2:
            continue
        for st in dict.fromkeys((stem, stem.translate(_UMLAUT))):
            out += [st + "n", st + "en"] if st.endswith(("el", "er")) else [st + "en"]
    return list(dict.fromkeys(out))


def _checked_infinitive(form: str, lemma: str, wf: str) -> str:
    """Reliable German infinitive for the word status key.

    spaCy sm sometimes leaves the conjugated form («Komm» → «komm») or makes
    one up («stehst» → «stehsen»). An infinitive ends in -n and exists: if not,
    the most frequent candidate in wordfreq wins."""
    import wordfreq
    if lemma.endswith("n") and wordfreq.zipf_frequency(lemma, wf) > 0:
        return lemma
    cands = [c for c in _infinitive_guesses(form, lemma) if c.endswith("n")]
    best = max(cands, key=lambda c: wordfreq.zipf_frequency(c, wf), default="")
    return best if best and wordfreq.zipf_frequency(best, wf) > 0 else lemma


def _separable_lemmas(doc) -> dict:
    """{token index: (infinitive, particle)} for separable verbs.

    In «Der Film fängt um acht Uhr an» the parser attaches «an» to «fängt»
    (dep «svp»); the verb is «anfangen», not «fangen» (to catch). Both tokens
    get the same lemma, so touching either of the two opens «anfangen». Among
    the candidates the most frequent in wordfreq wins: it rules out
    «aufstehsen» without depending on any downloaded dictionary."""
    from . import languages
    prof = languages.profile()
    if not prof.get("separable_particles"):
        return {}
    import wordfreq
    out = {}
    for tok in doc:
        head = tok.head
        if (tok.dep_ not in ("svp", "compound:prt") or head.i == tok.i
                or head.pos_ not in ("VERB", "AUX")):
            continue
        part = tok.text.lower()
        cands = [part + c for c in _infinitive_guesses(head.text, head.lemma_)]
        best = max(cands, key=lambda c: wordfreq.zipf_frequency(c, prof["wordfreq"]))
        if wordfreq.zipf_frequency(best, prof["wordfreq"]) > 0:
            out[head.i] = out[tok.i] = (best, part)
    return out


# «-Oui.»: the dash of a dialogue, glued to the word. Together they were no word
_DIALOGUE = re.compile(r"(?:^|(?<=[\s?!]))[-–—](?=[^\W\d_])")
# «Tot bé?Sí.»: two lines of subtitles that were joined without a space. «bé?Sí» was one word
_GLUED = re.compile(r"(?<=[^\W\d_])[?!]+(?=[-–—]?[^\W\d_])")
# «Vas-y.», «Tinc set.», «So am I.»: with the full stop, spaCy takes them for abbreviations
_NO_ABBREVIATION = {"fr": re.compile(r"(?<![^\W_])(?:y|a|sept)(?=\.(?:\s|$))", re.I),
                    "ca": re.compile(r"(?<![^\W_])set(?=\.(?:\s|$))", re.I),
                    "en": re.compile(r"(?<![^\W_])I(?=\.$)")}


def loosen(text: str) -> tuple[str, set[int]]:
    """(the text with a space between what the analyser would take as one piece, where
    those spaces are)."""
    from . import languages
    cuts = [m.end() for rule in (_DIALOGUE, _GLUED) for m in rule.finditer(text)]
    if rule := _NO_ABBREVIATION.get(languages.active_code()):
        cuts += [m.end() for m in rule.finditer(text)]
    added = set()
    for n, at in enumerate(sorted(cuts)):
        text = text[:at + n] + " " + text[at + n:]
        added.add(at + n)
    return text, added


def tokenize(text: str) -> list[dict]:
    nlp_model = _spacy()
    if nlp_model is None:
        from . import nospaces
        return nospaces.tokenize(text) or naive_tokenize(text)
    text, added = loosen(text)
    toks = []
    doc = nlp_model(text)
    sep = _separable_lemmas(doc)
    from . import languages, sentence_starts
    prof = languages.profile()
    check_verbs = prof.get("verb_infinitive_check")
    opens = True                          # does this word start a sentence?
    for n, tok in enumerate(doc):
        if tok.is_space:
            continue
        is_word = not tok.is_punct and is_wordlike(tok.text)
        lemma, pos = ("", "")
        if is_word and tok.i in sep:
            lemma, pos = sep[tok.i][0], "VERB"
        elif is_word:
            lemma, pos = _correct(tok.text, tok.lemma_.lower(), tok.pos_, text, doc[n - 1].text.lower() if n else "",
                                  doc[n + 1].text.lower() if n + 1 < len(doc) else "")
            if opens and pos == "PROPN" and tok.text[0].isupper():
                after = doc[n + 1] if n + 1 < len(doc) else None
                name_next = after is not None and not after.is_punct and after.pos_ == "PROPN" and after.text[:1].isupper()
                found = sentence_starts.word(tok.text, text, name_next, lambda i=tok.idx: _in_small(text, i))
                lemma, pos = found or (lemma, pos)
            # Without a lemmatizer (zh_core_web_sm has none) spaCy returns "" and the
            # word status is stored BY LEMMA: without this, no word could be
            # marked in Chinese. The surface form is the lemma in languages
            # without inflection, so it is the right fallback.
            lemma = lemma or tok.text.lower()
            lemma = _head_morpheme(lemma)
            if check_verbs and pos in ("VERB", "AUX"):
                lemma = _checked_infinitive(tok.text, lemma, prof["wordfreq"])
        d = {"t": tok.text, "lemma": lemma, "pos": pos, "is_word": is_word,
             "zipf": _zipf_of(tok.text, lemma) if is_word else 0.0,
             "ws": "" if tok.idx + len(tok.text) in added else tok.whitespace_}
        if is_word and tok.i in sep:
            d["sep"] = sep[tok.i][1]           # the particle: the «an» of «anfangen»
        toks.append(d)
        opens = not is_word and (opens or sentence_starts.opens(tok.text))
    return toks


def _in_small(text: str, at: int) -> tuple[str, str]:
    """(base, category) of the word at `at`, analysed again without its capital."""
    text = text[:at] + text[at].lower() + text[at + 1:]
    tok = next((t for t in _spacy()(text) if t.idx == at), None)
    return _correct(tok.text, tok.lemma_.lower(), tok.pos_, text) if tok is not None else ("", "PROPN")


def base_forms(words: list[str]) -> list[str]:
    """The lemma of each standalone word, or "" if it isn't a word: a number, or
    what subtitles split in two («don't»). For the frequency lists: thousands
    at once."""
    from . import forms, languages
    model, prof = _spacy(), languages.profile()
    if model is None:
        return [(c[0][0].lower() if (c := forms.lookup(w)) else w.lower()) if is_wordlike(w) else "" for w in words]
    out = []
    for w, doc in zip(words, model.pipe(words, batch_size=1000), strict=True):
        tok = next(iter(doc)) if len(doc) == 1 else None
        if tok is None or tok.is_punct or not is_wordlike(w):
            out.append("")
            continue
        lemma, pos = _correct(tok.text, tok.lemma_.lower(), tok.pos_)
        lemma = _head_morpheme(lemma or w.lower())
        if prof.get("verb_infinitive_check") and pos in ("VERB", "AUX"):
            lemma = _checked_infinitive(tok.text, lemma, prof["wordfreq"])
        # German gives "--" as the lemma of what it doesn't know
        out.append(lemma if any(c.isalpha() for c in lemma) else w.lower())
    return out


def selection_info(text: str, context: str = "") -> dict:
    """{lemma, pos, separable} of a selected word or expression
    (separable: the particle if it is a separable verb, «an»; if not, "").

    When `context` (the full sentence) is given, the selection is located
    inside it and lemma/POS are taken from the in-context analysis — an
    isolated "gos" gets mis-lemmatized as the verb "gosar", but inside
    "El gos corre" spaCy tags it correctly as a noun. The same is needed for
    separable verbs: «fängt» alone says nothing about «an».
    """
    target = [t["t"].lower() for t in tokenize(text) if t["is_word"]]
    if context and target:
        ctx = [t for t in tokenize(context) if t["is_word"]]
        n = len(target)
        for i in range(len(ctx) - n + 1):
            if [w["t"].lower() for w in ctx[i:i + n]] == target:
                span = ctx[i:i + n]
                if n == 1:
                    return {"lemma": span[0]["lemma"], "pos": span[0]["pos"],
                            "separable": span[0].get("sep") or ""}
                return {"lemma": " ".join(w["lemma"] for w in span), "pos": "EXPR",
                        "separable": ""}
    words = [t for t in tokenize(text) if t["is_word"]]
    if not words:
        return {"lemma": text.lower(), "pos": "", "separable": ""}
    if len(words) == 1:
        return {"lemma": words[0]["lemma"], "pos": words[0]["pos"],
                "separable": words[0].get("sep") or ""}
    return {"lemma": " ".join(w["lemma"] for w in words), "pos": "EXPR",
            "separable": ""}


def grammar(word: str, context: str = "") -> dict:
    """{plural, gender} of a word inside its sentence: «claus» is plural and
    feminine. Empty if there is no model, if the model doesn't say or if more
    than one word was selected."""
    model = _spacy()
    if not model or not word.strip() or " " in word.strip():
        return {}
    doc = model(loosen(context)[0] if context else word)
    tok = next((t for t in doc if t.text.lower() == word.strip().lower()), None)
    if tok is None:
        return {}
    return {"plural": "Plur" in tok.morph.get("Number"),
            "gender": next(iter(tok.morph.get("Gender")), "").lower()[:1]}


def found_verb(word: str, context: str) -> bool:
    """Is it a verb the model took for something else, and french_bases.py found?"""
    from . import languages
    if languages.active_code() != "fr" or not (model := _spacy()):
        return False
    tok = next((t for t in model(context or word) if t.text.lower() == word.strip().lower()), None)
    return tok is not None and tok.pos_ not in ("VERB", "AUX")


def other_lemmas(word: str, context: str = "") -> list[tuple[str, str]]:
    """Other lemmas of the word if its category were different: [(lemma, category)].

    For when the lemma spaCy gives is in no dictionary: in «Toi, tu kiffes.» it
    says «kiffe», noun, and as a verb you get «kiffer», which is there. Only
    with models that lemmatize by rules (French); empty with the others, with
    no model or with more than one word."""
    model = _spacy()
    w = word.strip()
    if not model or not w or " " in w:
        return []
    try:
        rule = model.get_pipe("lemmatizer").rule_lemmatize
        doc = model(context or w)
    except Exception:                                  # noqa: BLE001
        return []
    tok = next((t for t in doc if t.text.lower() == w.lower()), None)
    if tok is None:
        return []
    out: list[tuple[str, str]] = []
    orig = tok.pos_
    for pos in ("VERB", "ADJ", "NOUN"):
        if pos == orig:
            continue
        tok.pos_ = pos
        try:
            cands = rule(tok)
        except Exception:                              # noqa: BLE001
            continue
        for c in cands:
            c = c.strip().lower()
            if c and c != w.lower() and (c, pos) not in out:
                out.append((c, pos))
    return out


_FR_CLITICS = (r"(?:(?:ne|me|te|se|nous|vous|le|la|les|lui|leur|y|en)\s+|[nmtsl]['’]\s*)*")


def after_subject(word: str, sentence: str) -> bool:
    """Does it come after its subject, and is therefore a verb? «Il dupe», «je
    t'en veux», «elle se lave». French only."""
    from . import languages
    return languages.active_code() == "fr" and bool(re.search(
        rf"(?<![\w-])(?:(?:je|tu|il|elle|on|ils|elles)\s+|j['’]\s*){_FR_CLITICS}"
        rf"{re.escape(word.strip())}\b", sentence, re.I))


def analyze_selection(text: str, context: str = "") -> tuple[str, str]:
    """Return (lemma, pos) for a selected word/expression."""
    i = selection_info(text, context)
    return i["lemma"], i["pos"]
