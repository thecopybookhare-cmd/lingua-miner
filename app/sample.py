"""Sample video generated locally, to try the loop in the first minute.

A new user has to search for content, paste it and wait several minutes for
Whisper before seeing a single card. This gives them a short video with
subtitles already made: they open it, click a word, see the card. Thirty
seconds instead of ten minutes.

It is generated here and not downloaded: the voice is Piper (which the app
already uses for pronunciation) and the image comes from ffmpeg. Zero weight in
the repo, zero third-party licences, and it comes out in the language each
person studies.

**Only the languages whose sentences I can vouch for as correct.** Writing
sample Japanese or Korean without being able to judge the result would be
slipping doubtful text into the product's first impression. Adding a language
is adding its entry below; and `tests/test_sample.py` checks that the words
really exist in the frequency lists.
"""
import subprocess
from pathlib import Path

from . import config, failures

# Short everyday sentences, with deliberately mixed vocabulary: almost all
# frequent (so it shows grey/known) and a less common word here and there to
# trigger the recommendation highlight, which is what has to be shown.
SENTENCES: dict[str, list[str]] = {
    "ca": [
        "Ahir a la nit vaig veure una pel·lícula molt bona.",
        "No trobo les claus de casa.",
        "Què vols fer demà al matí?",
        "Aquest llibre me'l van regalar quan feia divuit anys.",
        "Fa molt de fred, agafa la jaqueta.",
    ],
    "es": [
        "Anoche vi una película muy buena.",
        "No encuentro las llaves de casa.",
        "¿Qué quieres hacer mañana por la mañana?",
        "Este libro me lo regalaron cuando cumplí dieciocho años.",
        "Hace mucho frío, coge la chaqueta.",
    ],
    "en": [
        "Last night I watched a really good film.",
        "I can't find the keys to the house.",
        "What do you want to do tomorrow morning?",
        "Someone gave me this book when I turned eighteen.",
        "It's freezing outside, take your jacket.",
    ],
    "fr": [
        "Hier soir j'ai vu un très bon film.",
        "Je ne trouve pas les clés de la maison.",
        "Qu'est-ce que tu veux faire demain matin ?",
        "On m'a offert ce livre quand j'ai eu dix-huit ans.",
        "Il fait très froid, prends ta veste.",
    ],
    "it": [
        "Ieri sera ho visto un film molto bello.",
        "Non trovo le chiavi di casa.",
        "Cosa vuoi fare domani mattina?",
        "Mi hanno regalato questo libro quando ho compiuto diciotto anni.",
        "Fa molto freddo, prendi la giacca.",
    ],
    "pt": [
        "Ontem à noite vi um filme muito bom.",
        "Não encontro as chaves de casa.",
        "O que queres fazer amanhã de manhã?",
        "Deram-me este livro quando fiz dezoito anos.",
        "Está muito frio, leva o casaco.",
    ],
    "de": [
        "Gestern Abend habe ich einen sehr guten Film gesehen.",
        "Ich finde die Schlüssel nicht.",
        "Was willst du morgen früh machen?",
        "Dieses Buch habe ich bekommen, als ich achtzehn wurde.",
        "Es ist sehr kalt, nimm deine Jacke mit.",
    ],
    "nl": [
        "Gisteravond heb ik een hele goede film gezien.",
        "Ik kan de sleutels niet vinden.",
        "Wat wil je morgenochtend doen?",
        "Ik heb dit boek gekregen toen ik achttien werd.",
        "Het is heel koud, neem je jas mee.",
    ],
}

GAP = 0.45          # silence between sentences, so they separate when read
W, H = 960, 540


def available(code: str) -> bool:
    return code in SENTENCES


def _voice_wav(text: str, dest: Path) -> float:
    """Synthesizes a sentence with Piper. Returns its duration in seconds."""
    from . import piper_tts
    name = piper_tts.speak(text)
    if not name:
        raise RuntimeError("sin voz Piper para este idioma")
    src = config.MEDIA_DIR / name.rsplit("/", 1)[-1]
    dest.write_bytes(src.read_bytes())
    import wave
    with wave.open(str(dest)) as w:
        return w.getnframes() / float(w.getframerate())


def _build_video(audio: Path, out: Path, total: float):
    """A background with the app's gradient and the audio on top.

    It carries no text: the subtitle is already drawn over the video, and
    duplicating it would make the card's screenshot show the sentence twice.
    """
    from . import media
    ff = media._exe("ffmpeg")
    fondo = (f"color=c=0x151827:s={W}x{H}:d={total:.2f},"
             f"geq=r='24+30*(Y/{H})':g='22+26*(Y/{H})':b='45+70*(Y/{H})'")
    icono = Path(__file__).resolve().parent.parent / "static" / "favicon.png"
    cmd = [ff, "-y", "-f", "lavfi", "-i", fondo]
    if icono.exists():
        # the mark centred and faint: without it the card's screenshot is just a
        # flat gradient, which is a poor calling card
        cmd += ["-i", str(icono), "-i", str(audio),
                "-filter_complex",
                "[1:v]scale=190:-1,format=rgba,colorchannelmixer=aa=0.20[m];"
                "[0:v][m]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]",
                "-map", "[v]", "-map", "2:a"]
    else:
        cmd += ["-i", str(audio), "-vf", "format=yuv420p"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
            "-c:a", "aac", "-b:a", "128k", "-shortest", str(out)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=180)


def build(code: str) -> dict:
    """Generates the video and returns {path, duration, segments}.

    The segments come with their times already computed, so the session is born
    transcribed: no waiting for Whisper to try the app.
    """
    frases = SENTENCES.get(code)
    if not frases:
        raise ValueError(f"no hay ejemplo para «{code}»")
    out_dir = config.MEDIA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"sample-{code}.mp4"

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        trozos, segs, t = [], [], 0.0
        for i, frase in enumerate(frases):
            w = tdp / f"{i}.wav"
            dur = _voice_wav(frase, w)
            trozos.append(w)
            segs.append({"start": round(t, 2), "end": round(t + dur, 2),
                         "text": frase, "text_es": "", "words": [],
                         "logprob": 0.0})
            t += dur + GAP
        # concatenate with the silence in between
        lista = tdp / "lista.txt"
        silencio = tdp / "gap.wav"
        from . import media
        ff = media._exe("ffmpeg")
        subprocess.run([ff, "-y", "-f", "lavfi", "-i",
                        f"anullsrc=r=22050:cl=mono:d={GAP}", str(silencio)],
                       check=True, capture_output=True, timeout=60)
        partes = []
        for w in trozos:
            partes += [w, silencio]
        lista.write_text("".join(f"file '{p}'\n" for p in partes), encoding="utf-8")
        juntos = tdp / "voz.wav"
        subprocess.run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-c", "copy", str(juntos)],
                       check=True, capture_output=True, timeout=120)
        _build_video(juntos, dest, t)

    return {"path": str(dest), "duration": round(t, 2), "segments": segs}


def build_safe(code: str) -> dict | None:
    """Like build(), but leaves a trace instead of breaking the first launch."""
    try:
        return build(code)
    except Exception as e:                            # noqa: BLE001
        failures.warn_once("sample-build",
                           "no pude generar el vídeo de ejemplo", e)
        return None
