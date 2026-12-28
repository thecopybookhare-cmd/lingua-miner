"""The "film" of the images in the README and the tutorial.

A short dialogue in German between the two friends of scripts/store_assets/scene.svg,
with shot cuts and the Piper voice. Everything is ours: not one frame or sentence
from anyone else.

    LINGUAMINER_DIR=/tmp/lm-docs/data python scripts/docs_assets/film.py \\
        --scene /tmp/lm-docs/scene.png --out /tmp/lm-docs

It writes film1.mp4, film2.mp4 and their .srt. scene.png is scene.svg at 3840×2400
(see README.md).
"""
import argparse
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app import media, sample  # noqa: E402

# Crops in the units of scene.svg (1280×800): width, height, x, y. All 16:9
SHOTS = {
    "wide": (1280, 720, 0, 80),
    "two": (896, 504, 210, 280),
    "her": (576, 324, 210, 320),
    "him": (576, 324, 540, 320),
    "boat": (400, 225, 16, 300),
    "town": (336, 189, 944, 270),
}
EPISODES = {"1": [
    ("wide", "Schön, dass du da bist."),
    ("her", "Kommst du morgen mit an den Strand?"),
    ("him", "Morgen kann ich leider nicht, ich muss arbeiten."),
    ("two", "Schade. Das Wasser ist endlich warm genug."),
    ("wide", "Weißt du noch, wie wir hier als Kinder geschwommen sind?"),
    ("two", "Natürlich. Du hattest Angst vor den Wellen."),
    ("him", "Das stimmt überhaupt nicht!"),
    ("her", "Doch. Dein Bruder hat dich an der Hand gehalten."),
    ("town", "Wir sollten ihn öfter besuchen."),
    ("two", "Dann fahren wir am Sonntag zusammen hin."),
    ("him", "Abgemacht. Ich bringe den Kuchen mit."),
    ("wide", "Und vergiss den Schlüssel nicht, so wie letztes Mal."),
], "2": [
    ("town", "Heute ist das Dorf ganz leer."),
    ("boat", "Alle sind mit dem Boot draußen."),
    ("him", "Hast du den Kuchen mitgebracht?"),
    ("her", "Klar, er steht schon auf dem Tisch."),
    ("two", "Dann fangen wir endlich an."),
]}
GAP = 0.6


def _stamp(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def build(episode: str, scene: Path, out: Path) -> None:
    ff = media._exe("ffmpeg")
    srt, t = [], 0.0
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for i, (shot, text) in enumerate(EPISODES[episode]):
            wav, part = Path(td) / f"{i}.wav", Path(td) / f"{i}.mp4"
            dur = sample._voice_wav(text, wav)
            w, h, x, y = SHOTS[shot]
            subprocess.run(
                [ff, "-y", "-loop", "1", "-i", str(scene), "-i", str(wav),
                 "-vf", f"crop=iw*{w / 1280}:iw*{h / 1280}:iw*{x / 1280}:iw*{y / 1280},scale=1920:1080:flags=lanczos,format=yuv420p",
                 "-af", "apad", "-t", f"{dur + GAP:.3f}", "-r", "25",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                 "-c:a", "aac", "-ar", "44100", str(part)],
                check=True, capture_output=True, timeout=120)
            real = media.duration(str(part))
            srt.append(f"{i + 1}\n{_stamp(t)} --> {_stamp(t + dur)}\n{text}\n")
            parts.append(part)
            t += real
        listing = Path(td) / "list.txt"
        listing.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        # consecutive keyframes: the screenshots jump to an exact instant
        subprocess.run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-g", "5",
                        "-c:a", "aac", "-movflags", "+faststart", str(out / f"film{episode}.mp4")],
                       check=True, capture_output=True, timeout=300)
    (out / f"film{episode}.srt").write_text("\n".join(srt), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--scene", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    # two ffmpeg at once: each episode is independent
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda e: build(e, a.scene, a.out), EPISODES))
