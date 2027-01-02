"""Are the translations right? Compares what the app gives with handwritten answers.

    LINGUAMINER_DIR=/tmp/lm-check python scripts/translation_check/check.py fr
    … check.py fr --new              the sentences not used for tuning
    … check.py fr --save antes.tsv   and later:  check.py fr --against antes.tsv

No network and without DeepL or Apple's translator: what anyone has. See README.md.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FIELDS = ("card", "marked", "top5")
GOOD = ("ok", "form")
_INFINITIVE = re.compile(r"(?:ar|er|ir|rse|arse)$")
_WORDS = re.compile(r"[^\W\d_]+")
_SAME_POS = {"AUX": "VERB", "PROPN": "NOUN"}


def fold(text: str) -> str:
    """Without accents, but keeping the ñ: «ano» and «año» are not the same."""
    out = "".join(c for c in unicodedata.normalize("NFD", (text or "").lower())
                  if not unicodedata.combining(c) or c == "\u0303")
    return unicodedata.normalize("NFC", out)


def pattern(answer: str) -> re.Pattern:
    """«com*» covers «comer» and «comido»; «caro» also covers «caras»."""
    out = []
    for w in fold(answer.strip()).split():
        if w.endswith("*"):
            out.append(re.escape(w[:-1]) + r"\w*")
        elif w.endswith("o"):
            out.append(re.escape(w[:-1]) + r"[oa]s?")
        else:
            out.append(re.escape(w) + (r"(?:e?s)?" if len(w) > 3 else ""))
    return re.compile(r"(?<!\w)" + r"\s+".join(out) + r"(?!\w)")


def judge(text: str, answers: list[str]) -> str:
    """ok, literal (the word yes, but not here: answers with ~) or bad."""
    t = fold(text)
    if any(pattern(a).search(t) for a in answers if not a.startswith("~")):
        return "ok"
    return "literal" if any(pattern(a[1:]).search(t) for a in answers if a.startswith("~")) else "bad"


def same(ours: str, want: str) -> bool:
    """The same lemma, without the German plural or the homograph number."""
    clean = re.sub(r"\s*\(pl.*\)$|\d+$", "", ours.lower())
    return clean.replace("œ", "oe") == want.lower().replace("œ", "oe")


def sentences(lang: str, new: bool) -> list[tuple]:
    out = []
    path = HERE / "sentences" / f"{lang}{'-new' if new else ''}.txt"
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        kind, text, _ref, words = line.split("|")
        rows = [[x.strip() for x in w.strip().split("=")] for w in words.split(";")]
        out.append((n, kind, text, [(w, lem, pos, a.split("/")) for w, lem, pos, a in rows]))
    return out


# ---------- what the app does with each word ----------

def _no_spacy_english(rows: list) -> None:
    """Without the English model: its tokenizer, and lemma and category from the answers."""
    import spacy

    from app import nlp
    blank = spacy.blank("en")
    known = {text: {w.lower(): (lem.lower(), pos) for w, lem, pos, _ in ws} for _, _, text, ws in rows}
    small: dict[str, tuple[str, str]] = {}
    for pos, ws in {
            "PRON": "i you he she it we they me him her them this that what who yourself there none some my your his",
            "DET": "a an the all", "PART": "to n't not na ta", "CCONJ": "and or but", "SCONJ": "if",
            "ADP": "of in on at for as about until with from up out off", "ADV": "so how just",
            "AUX": "do have has had"}.items():
        small.update({w: (w, pos) for w in ws.split()})
    for lem, ws in {"be": "am is are was were be been 'm 're 's", "will": "'ll", "have": "'ve 'd",
                    "do": "does did", "can": "ca", "would": "would"}.items():
        small.update({w: (lem, "AUX") for w in ws.split()})
    small["n't"] = ("not", "PART")

    def tokenize(text: str) -> list[dict]:
        out = []
        for t in blank(text):
            word, k = not t.is_punct and nlp.is_wordlike(t.text), t.text.lower()
            lem, pos = known.get(text, {}).get(k) or small.get(k) or (k, "")
            out.append({"t": t.text, "lemma": lem if word else "", "pos": pos if word else "", "is_word": word,
                        "zipf": nlp._zipf_of(t.text, lem) if word else 0.0, "ws": t.whitespace_})
        return out
    nlp.tokenize = tokenize


def measure(lang: str, new: bool, part: int, parts: int) -> list[dict]:
    from app import apple_translate, deepl
    apple_translate.translate = lambda t: ""
    deepl.translate = lambda *a, **k: ""
    import app.main as m
    rows = sentences(lang, new)
    if lang == "en":
        _no_spacy_english(rows)
    out = []
    for n, kind, text, words in rows[part::parts]:
        line = m._sentence_es(text)
        for w, lem, pos, answers in words:
            info = m._word_info(w, text)
            senses, word_es, _ = m._word_senses(w, info, line)
            at = m._active(senses, info, line, word_es)
            x = m._expression(w, text, senses, line, info.get("by_line", ""), shown=senses[at][0] if at >= 0 else "")
            card, marked = word_es, senses[at][0] if senses and at >= 0 else word_es
            top = [es for es, _ in senses[:5]] or [word_es]
            if x and x["first"]:
                card = marked = x["es"]
            if x:
                top.append(x["es"])
            seen = re.sub(r"^(?:der|die|das)(?:/(?:der|die|das))* ", "", info["headword"] or info["gloss_key"])
            out.append({
                "n": n, "kind": kind, "text": text, "line": line, "word": w, "answers": "/".join(answers),
                "lemma": info["lemma"], "pos": info["pos"], "card": card, "marked": marked, "top5": " | ".join(top),
                "want_pos": pos, "j_card": judge(card, answers), "j_marked": judge(marked, answers),
                "j_top5": min((judge(t, answers) for t in top), key=("ok", "literal", "bad").index),
                "lemma_ok": int(same(info["lemma"], lem)), "seen_ok": int(same(seen, lem)),
                "pos_ok": int(_SAME_POS.get(info["pos"], info["pos"]) == _SAME_POS.get(pos, pos))})
    return out


# ---------- the count ----------

def by_hand(lang: str, rows: list[dict]) -> None:
    """The hand decisions (decisions.txt), and odd forms: «Olvidado» for «oublier»."""
    decided = [x.split("|") for x in (HERE / "decisions.txt").read_text(encoding="utf-8").splitlines()
               if x and not x.startswith("#")]
    for r in rows:
        for f in ("card", "marked"):
            w = fold(r[f]).strip(" .!¡¿?")
            if (r[f"j_{f}"] == "ok" and r["want_pos"] in ("VERB", "AUX") and _WORDS.fullmatch(w)
                    and not _INFINITIVE.search(w) and w not in _WORDS.findall(fold(r["line"]))):
                r[f"j_{f}"] = "form"
        for la, n, word, fields, has, verdict in decided:
            if (la, int(n), word) == (lang, int(r["n"]), r["word"]):
                for f in fields.split(","):
                    if fold(has) in fold(r[f]):
                        r[f"j_{f}"] = verdict


def percent(rows: list[dict], good) -> str:
    return f"{100 * sum(map(good, rows)) / len(rows):.0f} %"


def report(rows: list[dict]) -> None:
    kinds = {k: [r for r in rows if r["kind"] == k] for k in dict.fromkeys(r["kind"] for r in rows)}
    print(f"{'':14}{'palabras':>9}{'tarjeta':>9}{'normal':>8}{'marcada':>9}{'entre 5':>9}{'lema':>7}{'visto':>7}{'categ.':>8}")
    for name, rs in [("todas", rows), *kinds.items()]:
        print(f"{name:14}{len(rs):>9}{percent(rs, lambda r: r['j_card'] in GOOD):>9}"
              f"{percent(rs, lambda r: r['j_card'] == 'ok'):>8}"
              f"{percent(rs, lambda r: r['j_marked'] in GOOD):>9}{percent(rs, lambda r: r['j_top5'] in GOOD):>9}"
              f"{percent(rs, lambda r: int(r['lemma_ok'])):>7}{percent(rs, lambda r: int(r['seen_ok'])):>7}"
              f"{percent(rs, lambda r: int(r['pos_ok'])):>8}")


def show(r: dict) -> str:
    return (f"{r['card'][:26]} ({r['j_card']}), marcada {r['marked'][:22]} ({r['j_marked']}), "
            f"entre 5: {r['j_top5']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lang", choices=("fr", "de", "ca", "en"))
    ap.add_argument("--new", action="store_true")
    ap.add_argument("--save", type=Path)
    ap.add_argument("--against", type=Path)
    ap.add_argument("--bad", action="store_true", help="enseña las palabras que fallan")
    ap.add_argument("--part", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if not os.environ.get("LINGUAMINER_DIR"):
        sys.exit("Pon LINGUAMINER_DIR: escribe ajustes y no debe tocar los tuyos (ver README.md).")
    sys.path.insert(0, str(ROOT))
    if a.part:
        part, parts = map(int, a.part.split("/"))
        json.dump(measure(a.lang, a.new, part, parts), sys.stdout)
        return
    from app import config, db
    config.write_settings({"language": a.lang, "base_language": "es", "ui_lang": "es"})
    db.connect(config.DB_PATH).close()        # before: three processes creating it at once deadlock
    # A folder with no dictionaries would have the app download them: no way out
    shut = dict.fromkeys(("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"), "http://127.0.0.1:9")
    env = {**os.environ, **shut, "OMP_NUM_THREADS": "3", "HF_HUB_OFFLINE": "1"}
    cmd = [sys.executable, __file__, a.lang, *(["--new"] if a.new else []), "--part"]
    jobs = [subprocess.Popen([*cmd, f"{i}/3"], stdout=subprocess.PIPE, env=env) for i in range(3)]
    rows = [r for j in jobs for r in json.loads(j.communicate()[0].splitlines()[-1])]
    rows.sort(key=lambda r: r["n"])
    if not a.new:
        by_hand(a.lang, rows)
    report(rows)
    if a.save:
        with a.save.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(rows[0]), delimiter="\t")
            w.writeheader()
            w.writerows(rows)
    if a.against:
        with a.against.open(encoding="utf-8") as f:
            old = {(r["n"], r["word"]): r for r in csv.DictReader(f, delimiter="\t")}
        for r in rows:
            o = old[(str(r["n"]), r["word"])]
            if any(o[k] != str(r[k]) for k in ("card", "marked", "j_top5", "lemma")):
                print(f"\n{r['n']} {r['word']}: «{r['line'][:60]}»\n   antes  {show(o)}  [{o['lemma']}]"
                      f"\n   ahora  {show(r)}  [{r['lemma']}]")
    if a.bad:
        for r in rows:
            if r["j_card"] not in GOOD or r["j_marked"] not in GOOD:
                print(f"{r['n']} {r['word']} [{r['pos']}/{r['want_pos']}] «{r['line'][:50]}» {show(r)} | {r['top5'][:70]}")


if __name__ == "__main__":
    main()
