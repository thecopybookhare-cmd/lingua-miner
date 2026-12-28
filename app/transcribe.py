"""faster-whisper transcription with word timestamps + spaCy tokens."""
import logging
import threading
from contextlib import contextmanager

from . import hub, jobs, net, nlp

_log = logging.getLogger(__name__)
_MODELS: dict[str, object] = {}
_USERS = 0
_USERS_LOCK = threading.Lock()


@contextmanager
def in_use():
    """Whisper stays in memory while someone is inside, and leaves with the last
    one: its hundreds of MB stayed taken until the app was closed, and loading it
    again costs less than a second."""
    global _USERS
    with _USERS_LOCK:
        _USERS += 1
    try:
        yield
    finally:
        with _USERS_LOCK:
            _USERS -= 1
            if not _USERS:
                _MODELS.clear()


# what faster-whisper reads of a model
_FILES = ("config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*")


def _folder(name: str) -> str:
    """Where that model is, downloading it the first time."""
    try:
        return hub.fetch(name if "/" in name else f"Systran/faster-whisper-{name}", _FILES)
    except Exception as e:
        if not (net.is_offline(e) or hub.refused(e)):
            raise
        _log.warning("el modelo de voz %s no baja: %s", name, e)
        raise jobs.JobError("err.model_fetch", "No se pudo descargar el modelo de voz de Hugging Face. "
                            "Comprueba tu conexión o prueba dentro de un rato.") from e


def _model(key: str, language: str | None = None):
    from faster_whisper import WhisperModel

    from . import languages
    code = language or languages.active_code()
    models = languages.PROFILES[code]["whisper_models"]
    cache_key = (code, key)
    if cache_key not in _MODELS:
        _MODELS[cache_key] = WhisperModel(_folder(models.get(key) or key),
                                          device="cpu", compute_type="int8")
    return _MODELS[cache_key]


def beam_size(model_key: str) -> int:
    """On CPU, a wide beam isn't worth it on the small models: small with beam 1
    transcribed the same as with beam 5 in 37 % of the time (5.3× vs 2× real
    time). The large ones, which someone picks on purpose for quality, keep
    beam 5."""
    return 1 if "small" in model_key else 5


def transcribe(jid: str, media_path: str, model_key: str,
               duration: float) -> list[dict]:
    """Return segments: {start,end,text,logprob,words:[{w,start,end}],tokens:[...]}"""
    from . import languages
    jobs.set_progress(jid, 0.01, "Cargando modelo… (la primera vez se descarga)",
                      key="job.model")
    model = _model(model_key)
    # the model is already there: what comes now (above all VAD over the whole
    # audio) takes minutes on a long episode, so the message has to reflect it;
    # before, it stayed at "Loading model…" and seemed not to be progressing
    jobs.set_progress(jid, 0.02, "Analizando el audio… (puede tardar unos minutos)",
                      key="job.audio")
    segments, _info = model.transcribe(
        media_path, language=languages.active_code(), beam_size=beam_size(model_key),
        word_timestamps=True, vad_filter=True)
    return _build(segments, 0.0, lambda end: jobs.set_progress(
        jid, min(0.99, end / duration), "Transcribiendo…",
        key="job.transcribing") if duration else None)


def transcribe_window(model_key: str, wav_path: str, offset: float,
                      language: str | None = None, on_seg=lambda end: None) -> list[dict]:
    """The same lines as `transcribe`, from a stretch cut to a wav, with `offset`
    (seconds) added to all the times so that they are those of the video.
    on_seg(end): the second of the video it has listened up to.
    `language`: the session's; if the user changes study language halfway
    through a job, the remaining windows mustn't change with it."""
    from . import languages
    code = language or languages.active_code()
    segments, _info = _model(model_key, code).transcribe(
        wav_path, language=code, beam_size=beam_size(model_key),
        word_timestamps=True, vad_filter=True)
    return _build(segments, offset, on_seg)


_SENTENCE_END = (".", "?", "!", "…", "。", "？", "！")
PAUSE = 0.8          # seconds of silence after a sentence that make another line
SILENCE = 2.0        # and that make it even in the middle of one
LONG_LINE = 7.0      # from here on, the end of a sentence is enough


def _pieces(words: list) -> list[list]:
    """A segment's words, by lines: Whisper sometimes gives as a single one half a
    minute with several people talking in it."""
    out = [[]]
    for i, w in enumerate(words):
        out[-1].append(w)
        if i == len(words) - 1:
            break
        after = words[i + 1]
        gap = after.start - w.end
        ends = w.word.rstrip(" \"'»”)").endswith(_SENTENCE_END)
        if gap >= SILENCE or ends and (gap >= PAUSE or w.end - out[-1][0].start >= LONG_LINE):
            out.append([])
    return out


def _build(segments, offset: float, on_seg=lambda end: None) -> list[dict]:
    """The lines that get saved, from the Whisper segments."""
    out = []
    for seg in segments:
        pieces = _pieces(seg.words or [])
        for ws in pieces:
            whole = len(pieces) == 1
            start, end = (seg.start, seg.end) if whole else (ws[0].start, ws[-1].end)
            text = (seg.text if whole else "".join(w.word for w in ws)).strip()
            out.append({"start": start + offset, "end": end + offset,
                        "text": text,
                        "logprob": seg.avg_logprob,
                        "words": [{"w": w.word.strip(), "start": w.start + offset,
                                   "end": w.end + offset} for w in ws],
                        "tokens": nlp.tokenize(text)})
        on_seg(seg.end + offset)
    return out


def tokens_for_existing(segs: list[dict]) -> list[dict]:
    """Add tokens to segments parsed from an .srt (no word timestamps)."""
    from . import languages
    with languages.held(languages.active_code()):    # not from disk for every word
        for s in segs:
            s["words"] = []
            s["logprob"] = 0.0
            s["tokens"] = nlp.tokenize(s["text"])
    return segs
