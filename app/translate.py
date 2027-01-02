"""Softcatalà cat->spa neural translation via CTranslate2 + SentencePiece."""
import re
import threading
from collections import defaultdict
from pathlib import Path

from . import config, failures

_LEAD = re.compile(r"[^\W\d_]+", re.UNICODE)


def detok(pieces: list[str]) -> str:
    out = "".join(pieces).replace("▁", " ")
    return out.replace("<unk>", "").strip()


_AGAIN = re.compile(r"(\b[^\W\d_]+\b)((?:[\s,]+\1\b){3,})", re.I)


def unstuck(out: str, text: str) -> str:
    """Without the word it couldn't stop writing: «quién» gave «quién» 255 times. One the
    original repeats too is left alone («ja, ja, ja, ja»)."""
    def times(m) -> int:
        return len(re.findall(re.escape(m[1]), m[0], re.I))
    there = max((times(m) for m in _AGAIN.finditer(text)), default=1)
    return _AGAIN.sub(lambda m: m[0] if times(m) <= there + 2 else m[1], out)


def _find_sp(model_dir: Path) -> Path:
    """The model's SentencePiece. OPUS-MT ships source.spm/target.spm separately
    (we encode with the source one); Softcatalà ships a single shared
    sp_m.model."""
    src = next(iter(model_dir.glob("**/source.spm")), None)
    if src:
        return src
    for pat in ("**/*.model", "**/*.spm"):
        hits = sorted(model_dir.glob(pat))
        if hits:
            return hits[0]
    raise FileNotFoundError("no SentencePiece model in " + str(model_dir))


def _most(pieces: list[str]) -> int:
    """How many pieces a translation may have: with the 256 it comes with, one that gets
    stuck took a second."""
    return min(256, 3 * len(pieces) + 20)


class _Engine:
    def __init__(self, model_dir: Path, eos: bool = False,
                 target_token: str | None = None, nllb: dict | None = None):
        import ctranslate2
        import sentencepiece as spm
        self.sp = spm.SentencePieceProcessor(model_file=str(_find_sp(model_dir)))
        own = next(iter(model_dir.glob("**/target.spm")), None)      # OPUS-MT: one per language
        self.sp_out = spm.SentencePieceProcessor(model_file=str(own)) if own else self.sp
        self.eos = eos                        # OPUS-MT needs </s> on the source
        # multilingual (Romance) models: target language token at the start
        self.target_token = target_token
        # NLLB: for pairs OPUS-MT doesn't cover (Cantonese has no bilingual model).
        # It marks the SOURCE language at the start and forces the target one as
        # a decoder prefix, instead of a single target token.
        self.nllb = nllb
        ct2_dir = model_dir
        if not (model_dir / "model.bin").exists():
            cands = list(model_dir.glob("**/model.bin"))
            if not cands:
                raise FileNotFoundError("no CT2 model.bin under " + str(model_dir))
            ct2_dir = cands[0].parent
        self.tr = ctranslate2.Translator(str(ct2_dir), device="cpu")

    def translate(self, text: str) -> str:
        text = text.strip()
        if not text:
            return ""
        toks = self.sp.encode(text, out_type=str)
        if self.nllb:
            src, tgt = self.nllb["src"], self.nllb["tgt"]
            res = self.tr.translate_batch([[src] + toks + ["</s>"]],
                                          target_prefix=[[tgt]],
                                          beam_size=4, max_batch_size=1, max_decoding_length=_most(toks))
            out = res[0].hypotheses[0]
            if out and out[0] == tgt:        # the forced prefix isn't translation
                out = out[1:]
            return unstuck(detok(out), text)
        if self.target_token:
            toks = [self.target_token] + toks
        if self.eos:
            toks = toks + ["</s>"]
        res = self.tr.translate_batch([toks], beam_size=2, max_batch_size=1, max_decoding_length=_most(toks))
        return unstuck(detok(res[0].hypotheses[0]), text)

    def leaning(self, text: str, word: str, line: str, small: set[str]) -> list[tuple[str, float]]:
        """The words of the translated line and how much each one leans on this
        word of the original: from 1 up, it is its translation.

        The line is scored twice, with the word and with a gap in its place: what
        becomes unlikely without the word comes from it. With slang it doesn't
        know («relou») the gap changes nothing; then it is where it looks at while
        writing each word, which takes longer and in Catalan points anywhere."""
        out = self.sp_out.encode(line, out_type=str)
        source = self.sp.encode(text, out_type=str)
        joined, piece = _joined(source)
        m = re.search(rf"(?<!\w){re.escape(word)}(?!\w)", joined, re.I)
        if not m or not out:
            return []
        first, last = piece[m.start()], piece[m.end() - 1]
        lead = [self.target_token] if self.target_token else []
        end = ["</s>"] if self.eos else []
        whole = lead + source + end
        gap = lead + source[:first] + ["<unk>"] + source[last + 1:] + end
        joined, piece = _joined(out)

        def by_word(values, together):
            return [(m.group().lower(), together([values[i] for i in dict.fromkeys(piece[m.start():m.end()])]))
                    for m in re.finditer(r"[^\W\d_]+", joined)]
        a, b = self.tr.score_batch([whole, gap], [out, out])
        found = by_word([x - y for x, y in zip(a.log_probs, b.log_probs, strict=True)], max)
        if self.eos and all(x < 1 for w, x in found if w not in small):
            res = self.tr.translate_batch([whole], target_prefix=[out], beam_size=1, return_attention=True,
                                          max_decoding_length=len(out))
            looks = [2 * sum(row[first:last + 1]) for row in res[0].attention[0]]
            found = by_word(looks, lambda x: sum(x) / len(x))
        return found


def _joined(pieces: list[str]) -> tuple[str, list[int]]:
    """The text of the pieces, and which one each letter belongs to."""
    return "".join(pieces).replace("▁", " "), [i for i, p in enumerate(pieces) for _ in p]


def model_dir() -> Path:
    from . import languages
    return config.MODELS_DIR / languages.translate_spec()["dir"]


def is_downloaded() -> bool:
    return model_dir().exists() and any(model_dir().glob("**/model.bin"))


def download():
    from . import languages
    _download(languages.translate_spec())


def forget_failure() -> None:
    """The active pair has just been downloaded: don't wait for the next retry."""
    from . import languages
    key = (languages.active_code(), languages.base_code())
    if _ENGINES.get(key) is None:
        _ENGINES.pop(key, None)
        _FAILED_AT.pop(key, None)


def _download(spec: dict) -> None:
    dest = config.MODELS_DIR / spec["dir"]
    if spec.get("zip"):
        _download_and_convert(spec["zip"], dest)
    elif spec.get("repo"):
        from . import hub
        hub.fetch(spec["repo"], dest=dest)


def _download_and_convert(zip_url: str, dest: Path) -> None:
    """Downloads an OPUS-MT Marian model (.zip) and converts it to CT2 without
    torch. For pairs with no ready-made CT2: e.g. pt→es via the multilingual
    Romance model itc-itc (there is no bilingual opus-mt-pt-es)."""
    import shutil
    import tempfile
    import zipfile

    import requests
    from ctranslate2.converters import OpusMTConverter
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        zpath = tdp / "model.zip"
        with requests.get(zip_url, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(zpath, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
        srcdir = tdp / "src"
        with zipfile.ZipFile(zpath) as z:
            z.extractall(srcdir)
        OpusMTConverter(str(srcdir)).convert(str(dest), quantization="int8",
                                             force=True)
        # the converter doesn't copy the source SentencePiece the engine uses
        shutil.copy(srcdir / "source.spm", dest / "source.spm")


_ENGINES: dict = {}       # engine per (study, base) pair
_FAILED_AT: dict = {}     # pair -> timestamp of the last failed attempt
_RETRY_SECS = 60.0        # a network drop mustn't kill the translator for good


def translate(text: str) -> str:
    """Translates into the active base language. Returns '' on any failure (never raises)."""
    from . import languages
    return _run((languages.active_code(), languages.base_code()),
                languages.translate_spec(), text,
                lambda: is_downloaded() or download())


def leaning(text: str, word: str, line: str, small: set[str]) -> list[tuple[str, float]]:
    """_Engine.leaning with the model of the active language; [] if it isn't loaded."""
    from . import languages
    eng = _ENGINES.get((languages.active_code(), languages.base_code()))
    if eng is None or eng.nllb or not word.strip() or not line.strip():
        return []
    try:
        return eng.leaning(text, word.strip(), line, small)
    except Exception as e:                              # noqa: BLE001
        failures.warn_once("translate-leaning", "no pude buscar la palabra en la frase traducida", e)
        return []


# Slang definitions come in English: they are translated with the English
# profile's model, whatever is being studied.
_ENGLISH = ("en", "es")


def _english_spec() -> dict:
    from . import languages
    return languages.spec_of(languages.PROFILES["en"], "es")


def _present(spec: dict) -> bool:
    d = config.MODELS_DIR / spec["dir"]
    return d.exists() and any(d.glob("**/model.bin"))


def there(code: str) -> bool:
    """Has this language been downloaded, into the one of the person?"""
    from . import languages
    with languages.held(code):
        return _present(languages.translate_spec())


def english_ready() -> bool:
    return _present(_english_spec())


def prepare_english() -> None:
    """Downloads the English → Spanish translator if missing (~150 MB). Never fails."""
    try:
        if not english_ready():
            _download(_english_spec())
    except Exception as e:                             # noqa: BLE001
        failures.warn_once("translate-english", "sin traductor inglés → español: el "
                           "argot saldrá con la definición en inglés", e)


def from_english(text: str) -> str:
    """English → Spanish, or '' if the model isn't there (doesn't download it)."""
    return (_run(_ENGLISH, _english_spec(), text, lambda: None)
            if english_ready() else "")


_LOADING: dict = defaultdict(threading.Lock)      # one per pair


def _run(key: tuple, spec: dict, text: str, fetch) -> str:
    """Translates with the pair's engine, loading it the first time (`fetch`
    downloads it if missing)."""
    if _ENGINES.get(key) is None:
        with _LOADING[key]:               # several at once loaded several copies
            if not _load(key, spec, fetch):
                return ""
    try:
        return _ENGINES[key].translate(text)
    except Exception as e:
        failures.warn_once(f"translate-run-{key}",
                           f"el traductor {key[0]}→{key[1]} falló al traducir", e)
        return ""


def _load(key: tuple, spec: dict, fetch) -> bool:
    import time
    if _ENGINES.get(key) is None:
        last = _FAILED_AT.get(key, 0.0)
        if key in _ENGINES and time.time() - last < _RETRY_SECS:
            return False                  # recent failure: wait for the retry
        try:
            fetch()
            _ENGINES[key] = _Engine(config.MODELS_DIR / spec["dir"],
                                    eos=bool(spec.get("eos")),
                                    target_token=spec.get("token"),
                                    nllb=spec.get("nllb"))
            _FAILED_AT.pop(key, None)
        except Exception as e:
            _ENGINES[key] = None
            _FAILED_AT[key] = time.time()
            failures.warn_once(
                f"translate-load-{key}",
                f"no pude cargar el traductor {key[0]}→{key[1]}; las tarjetas "
                "saldrán sin traducción", e)
            return False
    return True


# Two people on one subtitle line: «Moi, perso... - Toi, tu kiffes.».
# A dash between spaces after the end of a sentence separates the turns; inside a
# sentence («Il est - je crois - parti») or a word it doesn't.
_TURN = re.compile(r"(?<=[.!?…])\s+[-–—]\s+")
_FIRST_TURN = re.compile(r"\s*[-–—]\s+")
# End of sentence: the mark, maybe some quotes, and the next one capitalised
# (or in a language without capitals). «Но... я не знаю.» is one sentence
_END = re.compile(r"(?<=[.!?…])(?P<q>[\"»”]?)\s+(?=[\"«“¿¡]*(?P<next>[^\W\d_]))")
# …except after an abbreviation, an initial or a German ordinal («3. Oktober»)
_NO_END = re.compile(r"(?:^|[\s(\"«])(?:\w|\d+|Mme|Mlle|Mr|Mrs|Ms|Dr|Dra|Sr|Sra|St|"
                     r"Ste|Prof|Hr|Fr|Nr|Jr|vs|etc|cf|bzw)\.$", re.I)


def sentence(text: str) -> str:
    """A line translated turn by turn if more than one person speaks: the French
    model stopped at the ellipsis and the line above came out as «Yo,
    personalmente...», without the reply.

    The Mac's translator, if present, gets the whole line: it loses no
    sentences."""
    from . import apple_translate
    if out := apple_translate.translate(text):
        return out
    lead = _FIRST_TURN.match(text)
    parts = _TURN.split(text[lead.end():] if lead else text)
    if len(parts) > 1:
        outs = [_each(p) for p in parts]
        if all(outs):
            return ("- " if lead else "") + " - ".join(outs)
    return _each(text)


def _split(text: str) -> list[str]:
    """The sentences of a line, without cutting at «M. Dupont» or «3. Oktober»."""
    out, at = [], 0
    for m in _END.finditer(text):
        end = m.end("q")
        if not m["next"].islower() and not _NO_END.search(text[at:end]):
            out.append(text[at:end])
            at = m.end()
    return [*out, text[at:]]


def _each(text: str) -> str:
    """Sentence by sentence: the model is trained on single sentences and, from a
    line with two, often returned only one."""
    parts = _split(text)
    if len(parts) > 1:
        outs = [_sentence(p) for p in parts]
        if all(outs):
            return " ".join(outs)
    return _sentence(text)


def _sentence(text: str) -> str:
    """translate() + a decapitalised retry when the model leaves the first word
    untranslated because it is capitalised ('Ets molt...' -> 'Ets muy...'):
    it decapitalises, retranslates and recapitalises."""
    out = translate(text)
    if not out:
        return out
    m = _LEAD.search(text)
    if not m:
        return out
    w = m.group(0)
    if not w[0].isupper() or w.lower() == w or w not in out:
        return out
    from . import forms
    if forms.known_exact(w) or not forms.knows_lower(w):
        return out
    decap = text[:m.start()] + w[0].lower() + w[1:] + text[m.end():]
    out2 = translate(decap)
    if not out2 or w in out2:
        return out
    return out2[:1].upper() + out2[1:]
