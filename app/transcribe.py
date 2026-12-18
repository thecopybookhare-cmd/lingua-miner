"""faster-whisper transcription with word timestamps + spaCy tokens."""
from . import jobs, nlp

_MODELS: dict[str, object] = {}


def _model(key: str, language: str | None = None):
    from faster_whisper import WhisperModel

    from . import languages
    code = language or languages.active_code()
    models = languages.PROFILES[code]["whisper_models"]
    cache_key = (code, key)
    if cache_key not in _MODELS:
        _MODELS[cache_key] = WhisperModel(models.get(key) or key,
                                          device="cpu", compute_type="int8")
    return _MODELS[cache_key]


def beam_size(model_key: str) -> int:
    """En CPU, el haz ancho no compensa en los modelos pequeños: small con haz 1
    transcribió lo mismo que con haz 5 en un 37 % del tiempo (5,3× frente a 2×
    tiempo real). Los grandes, que alguien elige a propósito por la calidad,
    mantienen el haz 5."""
    return 1 if "small" in model_key else 5


def transcribe(jid: str, media_path: str, model_key: str,
               duration: float) -> list[dict]:
    """Return segments: {start,end,text,logprob,words:[{w,start,end}],tokens:[...]}"""
    from . import languages
    jobs.set_progress(jid, 0.01, "Cargando modelo… (la primera vez se descarga)",
                      key="job.model")
    model = _model(model_key)
    # el modelo ya está: lo que viene ahora (VAD sobre todo el audio) tarda
    # minutos en un capítulo largo, así que el mensaje debe reflejarlo — antes
    # se quedaba en «Cargando modelo…» y parecía que no avanzaba
    jobs.set_progress(jid, 0.02, "Analizando el audio… (puede tardar unos minutos)",
                      key="job.audio")
    segments, _info = model.transcribe(
        media_path, language=languages.active_code(), beam_size=beam_size(model_key),
        word_timestamps=True, vad_filter=True)
    return _build(segments, 0.0, lambda end: jobs.set_progress(
        jid, min(0.99, end / duration), "Transcribiendo…",
        key="job.transcribing") if duration else None)


def transcribe_window(model_key: str, wav_path: str, offset: float,
                      language: str | None = None) -> list[dict]:
    """Las mismas líneas que `transcribe`, de un tramo cortado a un wav, con
    `offset` (segundos) sumado a todos los tiempos para que sean los del vídeo.
    `language`: el de la sesión; si el usuario cambia de idioma de estudio a
    mitad de un trabajo, las ventanas que quedan no deben cambiar con él."""
    from . import languages
    code = language or languages.active_code()
    segments, _info = _model(model_key, code).transcribe(
        wav_path, language=code, beam_size=beam_size(model_key),
        word_timestamps=True, vad_filter=True)
    return _build(segments, offset)


def _build(segments, offset: float, on_seg=lambda end: None) -> list[dict]:
    """Las líneas que se guardan, a partir de los segmentos de Whisper."""
    out = []
    for seg in segments:
        words = [{"w": w.word.strip(), "start": w.start + offset,
                  "end": w.end + offset} for w in (seg.words or [])]
        out.append({"start": seg.start + offset, "end": seg.end + offset,
                    "text": seg.text.strip(),
                    "logprob": seg.avg_logprob,
                    "words": words,
                    "tokens": nlp.tokenize(seg.text.strip())})
        on_seg(seg.end + offset)
    return out


def tokens_for_existing(segs: list[dict]) -> list[dict]:
    """Add tokens to segments parsed from an .srt (no word timestamps)."""
    for s in segs:
        s["words"] = []
        s["logprob"] = 0.0
        s["tokens"] = nlp.tokenize(s["text"])
    return segs
