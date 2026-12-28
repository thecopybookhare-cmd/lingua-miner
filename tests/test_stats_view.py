"""The statistics view, painted by the page (fakebrowser) with the real
server's responses."""
import re

import pytest

from tests.fakebrowser import needs_node, run_page, server

FIG = re.compile(r'<div class="fig"><div class="fig-v">(.*?)</div>'
                 r'<div class="fig-l">(.*?)</div>(?:<div class="fig-s">(.*?)</div>)?</div>')
ANKI = {"retention": 91.5, "due_today": 3, "due_7d": 20, "due_30d": 60, "mature": 4,
        "forecast": [3, 2, 1] + [0] * 27}


def _stats(tmp_path, cards: int) -> dict:
    """/api/stats of a library with one session and `cards` cards."""
    import app.main as main
    main.CON = main.db.connect(tmp_path / "t.db")
    sid = main.db.create_session(
        main.CON, language="ca", title="vídeo", source_type="local",
        media_path="/v.mp4", srt_source="srt", model_size="-",
        duration_secs=10.0, transcript_json="[]")
    for i in range(cards):
        main.db.create_card(
            main.CON, session_id=sid, segment_index=i, paraula="casa",
            lema="casa", pos="NOUN", paraula_es="casa", frase="La casa.",
            frase_es="La casa.", freq_rank="common", audio_file="",
            image_file="", font="srt")
    return server(tmp_path).get("/api/stats").json()


def _stats_html(tmp_path, stats: dict, lang: str) -> str:
    out = run_page(tmp_path, responses={"/api/stats": stats}, steps=[{"eval": (
        f'setUILang("{lang}"); await openStats(); return $("stats-body").innerHTML;')}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
@pytest.mark.parametrize("lang, cards, days", [
    ("es", ("tarjeta", "tarjetas"), ("día seguido", "días seguidos")),
    ("ca", ("targeta", "targetes"), ("dia seguit", "dies seguits")),
    ("en", ("card", "cards"), ("day in a row", "days in a row")),
])
@pytest.mark.parametrize("n", [0, 1, 2])
def test_figures_agree_with_their_numbers(tmp_path, lang, cards, days, n):
    """With the first card it read "1 tarjetas" and "1 días seguidos"."""
    stats = dict(_stats(tmp_path, n), streak_days=n)
    assert stats["total_cards"] == n
    figs = FIG.findall(_stats_html(tmp_path, stats, lang))
    assert [f[:2] for f in figs[:2]] == [(str(n), cards[n != 1]), (str(n), days[n != 1])]
    assert len(figs) == 4
    assert str(n) in figs[0][2]                        # this week's


@needs_node
def test_retention_says_what_it_is(tmp_path):
    """"Retention" alone wasn't understood: underneath it says what it counts.
    Without Anki or without reviews "—" is shown, never "null %"."""
    stats = _stats(tmp_path, 1)
    def ret(anki):
        return FIG.findall(_stats_html(tmp_path, dict(stats, anki=anki), "es"))[3]
    assert ret(ANKI) == ("91,5 %", "retención en Anki", "Repasos que aciertas")
    assert ret(dict(ANKI, retention=None))[0] == "—"
    assert ret(None) == ("—", "retención en Anki", "Anki está cerrado")


@needs_node
def test_cards_per_day_sums_up_and_opens_a_day(tmp_path):
    """Not just the bars: how many, on how many days and, on picking one, which."""
    stats = _stats(tmp_path, 2)
    cards = server(tmp_path).get("/api/cards/day?date=" + stats["today"]).json()
    assert len(cards["cards"]) == 2
    out = run_page(tmp_path, responses={"/api/stats": stats, "/api/cards/day": cards}, steps=[{"eval": (
        'setUILang("es"); await openStats();'
        ' const sum = $("daily-sum").textContent, bars = $("daily-chart").innerHTML;'
        ' ST.range = 90; renderStats(); const wide = $("daily-chart").innerHTML;'
        f' await showDay("{stats["today"]}");'
        ' return [sum, bars, wide, $("day-cards").innerHTML];')}])
    assert out["errors"] == [], out["errors"]
    total, bars, wide, day = out["results"][0]
    assert total.startswith("2 tarjetas en las últimas 2 semanas. Todas el mismo día.")
    assert bars.count('class="bar') == wide.count('class="bar') == 1
    assert bars != wide
    assert day.count("casa") >= 2


def _day_html(tmp_path, *cards):
    """The day's cards, painted. Of each: no_voice, at, source_type."""
    stats = _stats(tmp_path, 1)
    base = {"word": "clau", "meaning": "llave", "sentence": "Les claus.", "session_id": "s",
            "title": "Merlí", "segment_index": 0}
    cards = [base | {"id": f"c{i}", "no_voice": v, "at": at, "source_type": src}
             for i, (v, at, src) in enumerate(cards)]
    out = run_page(tmp_path, responses={"/api/stats": stats, "/api/cards/day": {"cards": cards}}, steps=[
        {"eval": f'setUILang("es"); await openStats(); await showDay("{stats["today"]}");'
                 ' return $("day-cards").innerHTML;'}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
def test_a_card_without_voice_says_so_and_offers_the_way_back(tmp_path):
    html = _day_html(tmp_path, (False, None, "asbplayer"))
    assert "Sin voz" not in html and "Volver a grabar" not in html
    html = _day_html(tmp_path, (True, 544.0, "asbplayer"))
    assert "Sin voz" in html and "Ir a la frase (9:04)" in html and "no se crea otra" in html
    html = _day_html(tmp_path, (True, None, "local"))
    assert "Sin voz" in html and "Volver a grabar" in html and "no se crea otra" not in html
    # from asbplayer, which doesn't say which episode it was: only the mark
    html = _day_html(tmp_path, (True, None, "asbplayer"))
    assert "Sin voz" in html and "Ir a la frase" not in html and "Volver a grabar" not in html


@needs_node
def test_charts_have_a_name_and_a_table(tmp_path):
    html = _stats_html(tmp_path, dict(_stats(tmp_path, 1), anki=ANKI), "es")
    assert "Repasos en Anki" in html and "Próximos 7 días" in html
    out = run_page(tmp_path, responses={"/api/stats": _stats(tmp_path, 1)}, steps=[{"eval": (
        'setUILang("es"); await openStats();'
        ' return [$("known-chart").innerHTML, $("daily-chart").innerHTML,'
        ' chartTable(LMCharts.perDay(ST.data.cards_by_day, ST.data.today, 14), [["Día", (d) => d.date]])];')}])
    known, daily, table = out["results"][0]
    assert 'role="img"' in daily and "Tarjetas hechas cada día" in daily
    assert table.startswith("<details") and table.count("<tr>") == 15
    assert "Marca más palabras como conocidas" in known      # there are none yet


@needs_node
def test_stats_that_do_not_load_say_so(tmp_path):
    for bad in ({"error": "x"}, {}):
        assert "No se pudieron cargar las estadísticas." in _stats_html(tmp_path, bad, "es")
