"""Fotogramas de clips.js → un WebP animado por carpeta, y uno quieto por captura.

    python scripts/docs_assets/to_webp.py /tmp/lm-docs/frames docs/screenshots [nombre…]

Usa img2webp y cwebp (`brew install webp`, `apt install webp`). WebP y no GIF: los
degradados salen limpios y pesa la cuarta parte. GitHub los muestra igual.
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def pack(src: Path, out: Path) -> str:
    dest = out / f"{src.stem}.webp"
    if src.is_file():
        args = ["cwebp", "-quiet", "-q", "90", str(src)]
    else:
        args = ["img2webp", "-loop", "0", "-lossy", "-q", "80", "-m", "4", "-min_size"]
        for f in sorted(src.glob("*.png")):
            args += ["-d", f.stem.split("_")[1], str(f)]
    subprocess.run([*args, "-o", str(dest)], check=True, capture_output=True, timeout=300)
    return f"{dest} {dest.stat().st_size // 1024} KB"


if __name__ == "__main__":
    frames, out, *want = sys.argv[1:]
    found = [d for d in sorted(Path(frames).iterdir())
             if (d.is_dir() or d.suffix == ".png") and (not want or d.stem in want)]
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda d: pack(d, Path(out)), found):
            print(line)
