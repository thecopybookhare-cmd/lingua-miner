"""Lo que enseñan Palabras y Estadísticas, sacado de la base.

Todo es del idioma que se estudia: con dos idiomas, sumar sus tarjetas daría
un número que no es el de ninguno.
"""
import unicodedata
from datetime import date, timedelta

from . import db, nlp

STATUSES = ("learning", "known", "tracking", "ignored")


def _plain(s: str) -> str:
    """Sin tildes ni mayúsculas, para buscar y ordenar: «avia» encuentra «àvia»."""
    d = unicodedata.normalize("NFD", s.casefold())
    return "".join(c for c in d if not unicodedata.combining(c))


def _meanings(con, lang: str) -> dict[str, dict]:
    """lema -> {"meaning": el de su última tarjeta, "cards": cuántas tiene}."""
    out: dict[str, dict] = {}
    for r in con.execute("SELECT lema, paraula, paraula_es FROM cards WHERE language=? "
                         "ORDER BY created_at", (lang,)).fetchall():
        e = out.setdefault((r["lema"] or r["paraula"]).strip().lower(),
                           {"meaning": "", "cards": 0})
        e["cards"] += 1
        e["meaning"] = (r["paraula_es"] or "").strip() or e["meaning"]
    return out


def words(con, lang: str, *, status: str = "", q: str = "", sort: str = "recent",
          offset: int = 0, limit: int = 100) -> dict:
    """Las palabras con estado, por páginas."""
    rows = con.execute("SELECT lemma, status, substr(updated_at,1,10) date FROM word_status "
                       "WHERE language=? ORDER BY updated_at DESC, lemma", (lang,)).fetchall()
    counts = dict.fromkeys(STATUSES, 0)
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    mined = _meanings(con, lang)
    needle = _plain(q.strip())
    hits = []
    for r in rows:
        if status and r["status"] != status:
            continue
        m = mined.get(r["lemma"], {"meaning": "", "cards": 0})
        if needle and needle not in _plain(r["lemma"]) and needle not in _plain(m["meaning"]):
            continue
        hits.append({"lemma": r["lemma"], "status": r["status"], "date": r["date"], **m})
    if sort == "az":
        hits.sort(key=lambda w: (_plain(w["lemma"]), w["lemma"]))
    elif sort == "freq":
        hits.sort(key=lambda w: -nlp.zipf(w["lemma"]))
    page = hits[offset:offset + limit]
    for w in page:
        w["level"] = nlp.freq_badge(nlp.zipf(w["lemma"]))
    return {"total": len(hits), "counts": counts, "words": page}


def _streaks(days: set[str], today: date) -> tuple[int, int]:
    """(la de ahora, la mejor). Hoy aún sin tarjeta no rompe la racha de ayer."""
    best = run = 0
    prev = None
    for d in sorted(date.fromisoformat(x) for x in days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    alive = prev is not None and (today - prev).days <= 1
    return (run if alive else 0), best


def local_stats(con, lang: str) -> dict:
    """Lo que se sabe sin Anki."""
    today = date.today()
    by_day = {r["d"]: r["n"] for r in con.execute(
        "SELECT substr(created_at,1,10) d, COUNT(*) n FROM cards WHERE language=? "
        "GROUP BY d ORDER BY d", (lang,)).fetchall()}
    by_month: dict[str, int] = {}
    for d, n in by_day.items():
        by_month[d[:7]] = by_month.get(d[:7], 0) + n
    # aproximado: la fecha es la del último cambio de estado
    known_by_day = {r["d"]: r["n"] for r in con.execute(
        "SELECT substr(updated_at,1,10) d, COUNT(*) n FROM word_status "
        "WHERE language=? AND status='known' GROUP BY d ORDER BY d", (lang,)).fetchall()}
    status_counts: dict[str, int] = {}
    for v in db.word_statuses(con, lang).values():
        status_counts[v] = status_counts.get(v, 0) + 1
    sources = [dict(r) for r in con.execute(
        "SELECT c.session_id, s.title, s.source_type, COUNT(*) cards, "
        "MAX(substr(c.created_at,1,10)) last FROM cards c JOIN sessions s ON s.id=c.session_id "
        "WHERE c.language=? GROUP BY c.session_id ORDER BY cards DESC, last DESC LIMIT 5",
        (lang,)).fetchall()]
    streak, best = _streaks(set(by_day), today)
    return {"today": today.isoformat(), "total_cards": sum(by_day.values()),
            "by_month": by_month, "cards_by_day": by_day, "known_by_day": known_by_day,
            "status_counts": status_counts, "streak_days": streak, "best_streak": best,
            "sources": sources}


def cards_of_day(con, lang: str, day: str) -> list[dict]:
    """Las tarjetas hechas ese día, en orden."""
    return [dict(r) for r in con.execute(
        "SELECT c.paraula word, COALESCE(c.paraula_es,'') meaning, c.frase sentence, "
        "c.session_id, COALESCE(s.title,'') title, COALESCE(s.source_type,'') source_type, "
        "c.segment_index FROM cards c LEFT JOIN sessions s ON s.id=c.session_id "
        "WHERE c.language=? AND substr(c.created_at,1,10)=? ORDER BY c.created_at",
        (lang, day)).fetchall()]
