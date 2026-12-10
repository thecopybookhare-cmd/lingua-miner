"""La vista de estadísticas, pintada por la página (fakebrowser) con las
respuestas del servidor de verdad."""
import json
import math
import re

import pytest

from tests.fakebrowser import needs_node, run_page, server


def _stats(tmp_path, cards: int, sessions: int) -> dict:
    """/api/stats de una biblioteca con `sessions` sesiones y `cards` tarjetas."""
    import app.main as main
    main.CON = main.db.connect(tmp_path / "t.db")
    sids = [main.db.create_session(
        main.CON, language="ca", title=f"vídeo {i}", source_type="local",
        media_path=f"/v{i}.mp4", srt_source="srt", model_size="-",
        duration_secs=10.0, transcript_json="[]") for i in range(sessions)]
    for i in range(cards):
        main.db.create_card(
            main.CON, session_id=sids[0], segment_index=i, paraula="casa",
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
@pytest.mark.parametrize("lang, cards, sessions, line", [
    ("es", 2, 1, "2 tarjetas en 1 sesión"),
    ("es", 1, 2, "1 tarjeta en 2 sesiones"),
    ("ca", 2, 1, "2 targetes en 1 sessió"),
    ("ca", 1, 2, "1 targeta en 2 sessions"),
    ("en", 2, 1, "2 cards in 1 session"),
    ("en", 1, 2, "1 card in 2 sessions"),
])
def test_cards_and_sessions_line_agrees_with_its_numbers(tmp_path, lang, cards,
                                                        sessions, line):
    """«2 tarjetas en 1 sesiones»: la frase iba escrita a mano, en plural y en
    español, fueran cuales fueran los números y el idioma de la interfaz."""
    stats = _stats(tmp_path, cards, sessions)
    assert (stats["total_cards"], stats["sessions"]) == (cards, sessions)
    assert f">{line}</p>" in _stats_html(tmp_path, stats, lang)


# ---------- «Palabras por estado»: el donut ----------

def _arcs(svg: str) -> list[float]:
    """Lo que dibuja cada trazo del donut, en radianes alrededor de (60, 60).

    Un arco cuyos extremos coinciden no se dibuja: SVG lo omite. Y el
    navegador pinta en coma flotante de 32 bits, así que dos extremos a 1e-14
    (lo que da el coseno de -π/2 y el de 3π/2) son el mismo punto."""
    out = []
    for d in re.findall(r'<path d="([^"]+)"', svg):
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", d)]
        x, y, rest, swept = nums[0], nums[1], nums[2:], 0.0
        while rest:
            rx, ry, _rot, large, _sweep, nx, ny = rest[:7]
            rest = rest[7:]
            assert (rx, ry) == (46, 46)
            if math.hypot(nx - x, ny - y) > 1e-6:
                a = (math.atan2(ny - 60, nx - 60) - math.atan2(y - 60, x - 60)) % (2 * math.pi)
                if abs(a - math.pi) > 1e-9:          # media vuelta: vale cualquier bandera
                    assert (a > math.pi) == bool(large), "el arco no gira alrededor del centro"
                swept += a
            x, y = nx, ny
        out.append(swept)
    return out


def _donut(tmp_path, counts: dict) -> str:
    out = run_page(tmp_path, steps=[{"eval": f"return svgDonut({json.dumps(counts)});"}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
@pytest.mark.parametrize("counts", [{"known": 7}, {"learning": 1}])
def test_donut_with_a_single_state_is_a_full_ring(tmp_path, counts):
    """Con un solo estado, el arco iba de un punto al mismo punto: SVG no lo
    dibuja y el remate redondo dejaba un punto en vez del anillo."""
    assert sum(_arcs(_donut(tmp_path, counts))) == pytest.approx(2 * math.pi, abs=1e-6)


@needs_node
def test_donut_with_several_states_keeps_its_gaps(tmp_path):
    """Con dos estados no cambia nada: 3/4 y 1/4 del anillo, con un hueco de
    0,06 rad a cada lado de cada trazo."""
    arcs = _arcs(_donut(tmp_path, {"known": 3, "learning": 1}))
    assert arcs == pytest.approx([1.5 * math.pi - 0.12, 0.5 * math.pi - 0.12], abs=1e-6)
