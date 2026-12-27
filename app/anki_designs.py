"""The designs of the card that are ours: every one the app has written to Anki.

Whoever changes the front, the back or the styling of the cards in Anki keeps theirs,
so before writing the app has to know whether what is there is still its own. What it
writes, it writes down (anki.py). Whoever comes from a version that didn't has only this
table: a design that is here is ours, and can be brought up to date.

After changing the design in anki.py: python scripts/anki_designs.py, and commit both.
"""
import hashlib


def fingerprint(*texts: str) -> str:
    """The same whatever the line endings and the spaces around the lines: a text
    comes back from Anki without having been changed by anybody and may differ in those."""
    plain = ("\n".join(line.rstrip() for line in t.splitlines()).strip() for t in texts)
    return hashlib.sha256("\0".join(plain).encode("utf-8")).hexdigest()[:16]


# ---------- written by scripts/anki_designs.py ----------
CARDS = {
    "2e8f8318593e3d0f": "2026-07-04 reading",
    "d673b507f39dad27": "2026-07-05 reading",
    "a1a7369c15177ec1": "2026-11-07 listening",
    "efff58ac55a202b6": "2026-11-12 listening",
    "c49a75dde3231c31": "2026-11-12 reading",
    "f38b0df06c7361da": "2026-11-18 listening",
    "930cdc16e15644b8": "2026-11-18 listening",
    "b4d1f65e4537b608": "2026-11-18 listening",
    "b48a88a1c0759aea": "2026-11-18 listening",
    "6052ab9ff6ad6f00": "2026-11-18 listening",
    "a9f6e725a84852e8": "2026-11-18 listening",
    "ff75645cc09ef354": "2026-11-18 reading",
    "8c3eb6f58a3ab226": "2026-11-18 reading",
    "216755c170e9a4e0": "2026-11-18 reading",
    "16c2b1a8f10707e9": "2026-11-18 reading",
    "5a3f5e076c9a0e34": "2026-11-18 reading",
    "96211f64b8507111": "2026-11-18 reading",
}
CSS = {
    "b0344daffd2f032b": "2026-07-04",
    "21a70026d6c4b5af": "2026-11-12",
    "9d432c70fd17e271": "2026-11-18",
}
