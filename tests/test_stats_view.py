"""La vista de estadísticas, pintada por la página (fakebrowser) con las
respuestas del servidor de verdad."""
import re

import pytest

from tests.fakebrowser import needs_node, run_page, server

FIG = re.compile(r'<div class="fig"><div class="fig-v">(.*?)</div>'
                 r'<div class="fig-l">(.*?)</div></div>')


def _stats(tmp_path, cards: int) -> dict:
    """/api/stats de una biblioteca con una sesión y `cards` tarjetas."""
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
    """Con la primera tarjeta se leía «1 tarjetas» y «1 días seguidos»."""
    stats = dict(_stats(tmp_path, n), streak_days=n)
    assert stats["total_cards"] == n
    figs = FIG.findall(_stats_html(tmp_path, stats, lang))
    assert figs[:2] == [(str(n), cards[n != 1]), (str(n), days[n != 1])]
