"""Card media generation: the clip for streams comes from a locally downloaded
window (otherwise, decoding HD from the stream runs out the timeout and the
card falls back to image only)."""
import json
from unittest.mock import patch

import app.main as main


def _session(tmp_path, source_type):
    main.CON = main.db.connect(tmp_path / "t.db")
    segs = [{"start": 2000.0, "end": 2003.0, "text": "Aquesta és una prova",
             "words": [], "tokens": main.nlp.naive_tokenize("Aquesta és una prova")}]
    return main.db.create_session(
        main.CON, title="s", source_type=source_type,
        media_path="http://x/v.mp4" if source_type == "stream" else "/local/v.mp4",
        srt_source="whisper", model_size="small", duration_secs=3000,
        transcript_json=json.dumps(segs))


def test_stream_card_uses_local_window_for_gif(tmp_path):
    sid = _session(tmp_path, "stream")
    s = main.db.get_session(main.CON, sid)
    calls = {}
    with patch.object(main.media, "download_window",
                      side_effect=lambda *a, **k: calls.setdefault("win", a)), \
         patch.object(main.media, "cut_audio"), \
         patch.object(main.media, "snapshot",
                      side_effect=lambda *a, **k: calls.setdefault("snap", a)), \
         patch.object(main.media, "animated_clip",
                      side_effect=lambda *a, **k: calls.setdefault("gif", a)), \
         patch.object(main.stream, "stream_url", return_value=(None, [], False)):
        p = main._build_preview(s, 0, "Aquesta")
    # the window was downloaded and the GIF comes from it with relative times
    # (start=0)
    assert "win" in calls, "no se descargó la ventana del stream"
    gif_src, gif_start, gif_end = calls["gif"][0], calls["gif"][1], calls["gif"][2]
    assert gif_src.endswith("-win.mp4")
    assert gif_start == 0.0 and 0 < gif_end <= 6.5
    assert p["clip_file"].endswith(".webp")


def test_local_card_does_not_download_window(tmp_path):
    sid = _session(tmp_path, "local")
    s = main.db.get_session(main.CON, sid)
    calls = {}
    with patch.object(main.media, "download_window",
                      side_effect=AssertionError("no debería descargar ventana en local")), \
         patch.object(main.media, "cut_audio"), \
         patch.object(main.media, "snapshot"), \
         patch.object(main.media, "animated_clip",
                      side_effect=lambda *a, **k: calls.setdefault("gif", a)):
        main._build_preview(s, 0, "Aquesta")
    # the GIF uses the original source and times
    gif_src, gif_start = calls["gif"][0], calls["gif"][1]
    assert gif_src == "/local/v.mp4"
    assert gif_start == 2000.0


# ---------- condensed audio (passive listening) ----------

def test_merge_ranges_joins_close_and_pads():
    from app import media
    # nearby spans (gap 0.3 < 0.6) are merged; the far one stays separate
    assert media.merge_ranges([(0, 2), (2.3, 4), (10, 11)]) == [(0.0, 4.15),
                                                               (9.85, 11.15)]
    assert media.merge_ranges([]) == []
    # out of order and with empty spans
    assert media.merge_ranges([(5, 6), (1, 2), (3, 3)]) == [(0.85, 2.15),
                                                           (4.85, 6.15)]


def test_condensed_endpoint_needs_transcript(tmp_path):
    sid = _session(tmp_path, "local")
    main.db.update_transcript(main.CON, sid, "[]", "-", "none", 0)
    r = main.__dict__  # noqa: F841  (silencia linters sobre import no usado)
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    assert c.post(f"/api/sessions/{sid}/condensed").status_code == 400


def test_condensed_endpoint_passes_dialogue_ranges(tmp_path):
    sid = _session(tmp_path, "local")
    s = main.db.get_session(main.CON, sid)
    calls = {}
    with patch.object(main.media, "condensed_audio",
                      side_effect=lambda src, rng, out, **k: (
                          calls.setdefault("ranges", list(rng)), 3.0)[1]):
        from fastapi.testclient import TestClient
        c = TestClient(main.app)
        r = c.post(f"/api/sessions/{sid}/condensed").json()
        # the job runs in the background: wait for it to finish
        import time
        t0 = time.time()
        while time.time() - t0 < 10:
            j = main.jobs.get(r["job_id"])
            if j["status"] in ("done", "error"):
                break
            time.sleep(0.05)
    assert j["status"] == "done", j.get("message")
    assert calls["ranges"] == [(2000.0, 2003.0)]      # the fixture's segment
    assert j["result"]["name"] == f"condensed-{sid}.mp3"
    assert s["duration_secs"] == 3000


def test_transcribe_does_not_start_a_second_job(tmp_path):
    """Pressing Transcribe twice doesn't launch two Whispers (they fought over
    the CPU and it looked hung): the second call returns the job in progress."""
    from unittest.mock import patch as _p

    from fastapi.testclient import TestClient
    sid = _session(tmp_path, "local")
    c = TestClient(main.app)
    with _p.object(main.jobs, "running_with_label", return_value="job123"):
        r = c.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"}).json()
    assert r == {"job_id": "job123", "already_running": True}
