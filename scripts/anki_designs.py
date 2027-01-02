#!/usr/bin/env python3
"""The table of card designs in app/anki_designs.py.

    python scripts/anki_designs.py

Run it after changing the design of the card (CARD_CSS and the templates in
app/anki.py). It reads that file as it is now and in every commit before, and writes
down the fingerprint of each design it could have put in Anki: by layout and by the
fields the note type had. The ones already in the table stay, so it also works in a
copy of the repository without its history.
"""
import ast
import contextlib
import datetime
import itertools
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.anki_designs import CARDS, CSS, fingerprint  # noqa: E402

SOURCE = "app/anki.py"
TABLE = ROOT / "app" / "anki_designs.py"
MARK = "# ---------- written by scripts/anki_designs.py ----------\n"


def designs(source: str) -> tuple[dict[str, str], list[str]]:
    """({fingerprint of a front and back: its layout}, fingerprints of the stylings) that
    this version of anki.py writes. Only its texts and `templates` are run."""
    env: dict = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) or getattr(node, "name", "") == "templates":
            with contextlib.suppress(NameError):          # it needs something else: not a text
                exec(compile(ast.Module([node], []), SOURCE, "exec"), env)
    cards = {}
    # The first versions had a single template, and until 18 Nov 2026 `templates` didn't
    # take the fields. What those wrote is also what a later one writes without them.
    for layout in env.get("CARD_LAYOUTS", ("reading",)):
        if "OPTIONAL" in env:
            fields = env["OPTIONAL"]
            every = [env["templates"](layout, some) for n in range(len(fields) + 1)
                     for some in itertools.combinations(fields, n)]
            if "READINGS" in env:                              # the one of Japanese has two more
                every.append(env["templates"](layout, [*fields, *env["READINGS"]]))
        else:
            every = [env["templates"](layout) if "templates" in env
                     else (env["FRONT"], env["BACK"])]
        cards |= {fingerprint(*c): layout for c in every}
        for kind in env.get("CARD_KINDS", ("word",))[1:]:          # and the cards of a sentence
            cards |= {fingerprint(*env["templates"](layout, some, kind)): f"{kind} {layout}"
                      for some in [*(some for n in range(len(env["OPTIONAL"]) + 1)
                                     for some in itertools.combinations(env["OPTIONAL"], n)),
                                   *([[*env["OPTIONAL"], *env["READINGS"]]] if "READINGS" in env else [])]}
    return cards, [fingerprint(env[css]) for css in ("CARD_CSS", "SENTENCE_CSS") if css in env]


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else ""


def versions():
    """(day, text) of anki.py in each commit, from the first, and as it is now."""
    for line in _git("log", "--reverse", "--format=%H %as", "--", SOURCE).splitlines():
        commit, day = line.split()
        yield day, _git("show", f"{commit}:{SOURCE}")
    yield datetime.date.today().isoformat(), (ROOT / SOURCE).read_text(encoding="utf-8")


def written(text: str, cards: dict[str, str], css: dict[str, str]) -> str:
    """The text of app/anki_designs.py with these tables."""
    out = [text.split(MARK)[0] + MARK]
    for name, table in (("CARDS", cards), ("CSS", css)):
        rows = sorted(table.items(), key=lambda row: row[1])        # by day; then as they came
        out.append(f"{name} = {{\n" + "".join(f'    "{f}": "{since}",\n' for f, since in rows) + "}\n")
    return "".join(out)


def main() -> None:
    cards: dict[str, str] = {}
    css: dict[str, str] = {}
    for day, source in versions():
        found, styles = designs(source)
        for f, layout in found.items():
            cards.setdefault(f, f"{day} {layout}")
        for style in styles:
            css.setdefault(style, day)
    new = len(cards.keys() - CARDS.keys()) + len(css.keys() - CSS.keys())
    text = written(TABLE.read_text(encoding="utf-8"), CARDS | cards, CSS | css)
    TABLE.write_text(text, encoding="utf-8", newline="\n")
    print(f"{new} new. {len(CARDS | cards)} fronts and backs, and {len(CSS | css)} stylings.")


if __name__ == "__main__":
    main()
