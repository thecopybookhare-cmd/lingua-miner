"""The moving picture of a card: an animated WebP, at the size chosen in Settings."""
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import main, media
from tests.fakebrowser import run_page
from tests.test_cards import _session

EXT = Path(__file__).resolve().parent.parent / "extension"
client = TestClient(main.app)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="no node")


def animation(path) -> dict:
    """What the file says of itself: https://developers.google.com/speed/webp/docs/riff_container"""
    b = Path(path).read_bytes()
    assert b[:4] == b"RIFF" and b[8:12] == b"WEBP"
    def num(at, n):
        return int.from_bytes(b[at:at + n], "little")
    out, at = {"ms": []}, 12
    while at + 8 <= len(b):
        name, size, body = b[at:at + 4], num(at + 4, 4), at + 8
        if name == b"VP8X":
            out["size"] = (num(body + 4, 3) + 1, num(body + 7, 3) + 1)
        elif name == b"ANIM":
            out["loops"] = num(body + 4, 2)
        elif name == b"ANMF":
            out["ms"].append(num(body + 12, 3))
        at = body + size + size % 2
    return out


@pytest.fixture(autouse=True)
def as_it_comes():
    yield
    client.post("/api/settings", json={"card_picture": "light"})


def _film(tmp_path, size="1920x1080"):
    src = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=24:d=8",
                    "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(src)], check=True)
    return str(src)


@needs_ffmpeg
def test_it_moves_for_as_long_as_its_line(tmp_path):
    out = tmp_path / "cm-1.webp"
    media.animated_clip(_film(tmp_path), 2.0, 4.5, str(out))
    a = animation(out)
    assert a["size"] == (420, 236) and a["loops"] == 0, "it repeats for ever"
    assert sum(a["ms"]) == pytest.approx(2500, abs=100) and len(a["ms"]) == pytest.approx(30, abs=1)
    assert sorted(f.name for f in tmp_path.glob("*.*")) == ["cm-1.webp", "film.mp4"], "nothing left behind"


@needs_ffmpeg
def test_a_long_line_keeps_its_first_seconds(tmp_path):
    out = tmp_path / "o.webp"
    media.animated_clip(_film(tmp_path, "320x180"), 0.0, 8.0, str(out))
    assert sum(animation(out)["ms"]) == pytest.approx(6000, abs=100)


@needs_ffmpeg
@pytest.mark.parametrize("film, width, size", [
    ("1920x1080", 720, (720, 404)), ("1920x1080", 1280, (1280, 720)),
    ("642x360", 1280, (642, 360)),           # never bigger than the film
])
def test_it_is_as_big_as_asked_for(tmp_path, film, width, size):
    out, still = tmp_path / "o.webp", tmp_path / "o.jpg"
    src = _film(tmp_path, film)
    media.animated_clip(src, 1.0, 1.5, str(out), width=width)
    assert animation(out)["size"] == pytest.approx(size, abs=2)
    media.snapshot(src, 1.0, str(still), width=width)
    from app import imgsize
    assert imgsize.dimensions(still.read_bytes())[0] == size[0]


@needs_ffmpeg
def test_if_it_fails_nothing_is_left(tmp_path):
    src = _film(tmp_path, "320x180")
    with patch.object(media, "_animated_webp", side_effect=OSError("no codec")), pytest.raises(OSError):
        media.animated_clip(src, 0.0, 1.0, str(tmp_path / "o.webp"))
    assert [f.name for f in tmp_path.glob("*.*")] == ["film.mp4"]


@pytest.mark.parametrize("chosen, width, still", [(None, 420, 640), ("sharp", 720, 720), ("hd", 1280, 1280)])
def test_the_cards_follow_the_setting(tmp_path, chosen, width, still):
    if chosen:
        assert client.post("/api/settings", json={"card_picture": chosen}).status_code == 200
    sid = _session(tmp_path, "local")
    s = main.db.get_session(main.CON, sid)
    asked = {}
    with patch.object(media, "cut_audio"), \
         patch.object(media, "snapshot", lambda *a, **k: asked.update(still=k["width"])), \
         patch.object(media, "animated_clip", lambda *a, **k: asked.update(clip=k["width"])):
        p = main._build_preview(s, 0, "Aquesta")
    assert asked == {"still": still, "clip": width} and p["clip_file"].endswith(".webp")
    assert client.get("/api/settings").json()["picture_width"] == width


def test_only_the_three_sizes():
    assert client.post("/api/settings", json={"card_picture": "huge"}).status_code == 400


@pytest.mark.parametrize("chosen, width", [("light", 420), ("sharp", 720), ("hd", 720)])
def test_asbplayer_gets_it_too_up_to_what_it_can_record(chosen, width):
    """It records the whole window: past 800 it plays at few pictures per second."""
    client.post("/api/settings", json={"card_picture": chosen})
    assert client.get("/api/asbplayer/settings-file").json()["maxImageWidth"] == width


# ---------- what the extension records ----------

def _recorded(crop: dict, frame=(1920, 1080)) -> dict:
    """recorder.js with a fake Chrome: what it asks the tab for, and the size of the picture."""
    js = f"""
      const vm = require("vm"), fs = require("fs"), on = {{ addListener() {{}} }};
      let asked, size; const frames = [{{ displayWidth: {frame[0]}, displayHeight: {frame[1]}, close() {{}} }}];
      const c = vm.createContext({{ chrome: {{ runtime: {{ onMessage: on, onConnect: on }} }}, setTimeout: () => 0, clearTimeout() {{}}, Date,
        navigator: {{ mediaDevices: {{ getUserMedia: async (w) => {{ asked = w.video; return {{ getAudioTracks: () => [], getVideoTracks: () => [1], getTracks: () => [] }}; }} }} }},
        AudioContext: class {{ createMediaStreamSource() {{ return {{ connect() {{}} }}; }} }}, MediaStream: class {{}},
        MediaRecorder: class {{ start() {{ this.onstart(); }} }},
        MediaStreamTrackProcessor: class {{ readable = {{ getReader: () => ({{ read: async () => ({{ value: frames[0], done: !frames.shift() }}) }}) }}; }},
        OffscreenCanvas: class {{ constructor(w, h) {{ size = [w, h]; }} getContext() {{ return {{ drawImage() {{}} }}; }} convertToBlob() {{}} }} }});
      vm.runInContext(fs.readFileSync({json.dumps(str(EXT / 'recorder.js'))}, "utf8"), c);
      c.open({{ streamId: "x", crop: {json.dumps(crop)} }}).then(() => setImmediate(() =>
        console.log(JSON.stringify({{ most: [asked.mandatory.maxWidth, asked.mandatory.maxHeight], size }}))));
    """
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


WHOLE = {"x": 0, "y": 0, "w": 1, "h": 1, "ratio": 16 / 9}


@needs_node
@pytest.mark.parametrize("width, most, size", [
    (None, [1280, 720], [420, 236]),          # an app from before this
    (420, [1280, 720], [420, 236]), (720, [1280, 720], [720, 405]),
    (1280, [1920, 1080], [1280, 720]),        # the tab has to come bigger too
    (99999, [1920, 1080], [1280, 720]), ("x", [1280, 720], [420, 236]),
])
def test_the_extension_records_at_that_size(width, most, size):
    crop = WHOLE if width is None else {**WHOLE, "width": width}
    assert _recorded(crop) == {"most": most, "size": size}


@needs_node
def test_the_page_tells_the_extension(tmp_path):
    from tests.test_embed_web import SETTINGS, page
    got = page(tmp_path, """await start(); nfOwn({ start: 1, end: 2 }, true); await wait();
      return sent.filter((m) => m.op === "record").map((m) => m.width);""",
               **{"/api/settings": {**SETTINGS, "picture_width": 720}})
    assert got == [720]


@needs_node
def test_and_the_extension_its_recorder(tmp_path):
    from tests.test_web_page import over
    got = over(tmp_path, """await w.on(); w.win.LMVideo.sound = () => false; w.win.LMVideo.where = async () => ({ x: 0, y: 0, w: 1280, h: 720 }); const crops = []; w.win.LMRecord = { line: async (io) => { crops.push((await io.crop()).width); return {}; } };
      for (const width of [720, undefined]) { w.app({ type: "cmd", op: "record", id: 1, start: 1, end: 2, width }); for (let i = 0; i < 30; i++) await null; }
      return crops;""")
    assert got == [[720, 0]]


@needs_node
def test_it_is_chosen_in_settings(tmp_path):
    got = run_page(tmp_path, [{"eval": """
      const posts = [], f = fetch; fetch = (u, o) => { if (o && o.method === "POST") posts.push(o.body); return f(u, o); };
      SETTINGS.card_picture = "sharp"; paintCards(); const was = $("set-card-picture").value;
      $("set-card-picture").value = "hd"; await $("set-card-picture").onchange(); return [was, posts];"""}],
                   responses={"POST /api/settings": {"card_picture": "hd"}})
    assert got["results"][0] == ["sharp", ['{"card_picture":"hd"}']]
