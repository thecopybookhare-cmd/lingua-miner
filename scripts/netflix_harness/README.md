# Harness for the Netflix overlay

The extension in `extension/` only runs on netflix.com, and testing it there
needs an account, DRM and a real episode. This harness fakes the parts that
matter, so the overlay can be tested in any browser tab:

| Piece | Stands in for |
|---|---|
| `fake-netflix.html` (served at `/watch/<id>`) | Netflix's watch page: a `<video>`, the bit of `window.netflix` that `page.js` uses to seek, a search box, a fullscreen button, Netflix's subtitle element and a "next episode" button. It also stubs the few `chrome.*` calls `content.js` makes. |
| `serve.py` | netflix.com, plus `/ext/` (the extension folder) and two test videos, with Range support. |
| `fake_asb.py` | asbplayer's WebSocket client: two episodes of Catalan subtitles, seeking, and "export card" captures sent to `/ankiconnect`. |

The page records what reaches "Netflix" in `window.__netflixKeys`,
`window.__netflixClicks` and `window.__seeks`. That is how you check that
LinguaMiner's keys and clicks don't leak through.

## Run it

Use a separate data folder and a fake Anki port. Never point this at your
real LinguaMiner (8977) or your real Anki.

```bash
# two 60 s test videos
mkdir -p /tmp/lm-harness/videos
ffmpeg -f lavfi -i testsrc=size=640x360:rate=25:duration=60 -f lavfi -i sine=frequency=440:duration=60 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest /tmp/lm-harness/videos/video1.mp4
ffmpeg -f lavfi -i testsrc2=size=640x360:rate=25:duration=60 -f lavfi -i sine=frequency=660:duration=60 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest /tmp/lm-harness/videos/video2.mp4

# an isolated LinguaMiner on 8978 that lets the harness page frame it
mkdir -p /tmp/lm-harness/data
echo '{"language": "ca", "anki_port": 65010}' > /tmp/lm-harness/data/settings.json
LINGUAMINER_DIR=/tmp/lm-harness/data LINGUAMINER_EMBED_ORIGINS=http://127.0.0.1:8990 \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8978

# in two more terminals
python scripts/netflix_harness/fake_asb.py --lm 8978 --audio some.mp3 --image some.jpeg
python scripts/netflix_harness/serve.py --videos /tmp/lm-harness/videos --port 8990
```

The isolated LinguaMiner needs the Catalan models. Symlink `models` from your
usual data folder into `/tmp/lm-harness/data`, or let it download them.

Then open `http://127.0.0.1:8990/watch/81234567?port=8978`.

## What to check

- The LinguaMiner line follows the video, with the app's colours. Netflix's
  own subtitle is hidden.
- Hovering or clicking a word opens the app's popup. A click outside closes
  it, and the next click reaches the video.
- The player keys (Space, A/D, arrows, S, W, E, P, G, `?`, Esc, Q, Shift+Q)
  never show up in `__netflixKeys`. Typing in the search box still works.
- Q makes a card with the line's audio and image. Shift+Q opens the editor
  with them once the capture arrives.
- While the capture runs (about 1.6 s here), nothing of LinguaMiner is on
  screen: take a screenshot right after Q. asbplayer records the tab as it
  looks, so anything visible ends up in the card's image.
- "Siguiente episodio" switches the session.
- Stop LinguaMiner and reload: after about 8 s a note says to open it, and
  Netflix's subtitle comes back. Start it again and the overlay returns by
  itself within 15 s.

Fullscreen can't be checked here: the app's built-in browser pane doesn't go
fullscreen. Check it on real Netflix.
