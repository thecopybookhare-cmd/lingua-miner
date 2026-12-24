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
- Move the mouse to the top of the video: the comprehension bar slides down
  under where asbplayer's toolbar sits, and hides about a second after the
  mouse leaves. A click in a top corner still reaches the page
  (`__netflixClicks` grows).
- With `&oldext=1` on the watch URL the overlay acts like an extension older
  than 1.44.0, and a note asks to reload it. (`serve.py` gives `overlay.html`
  the manifest's version through a stand-in `chrome.runtime.getManifest`;
  outside the real extension there is no `chrome.runtime`.)
- `&oldext=1&store=1` does the same for an extension installed from the store:
  the note says Chrome will update it, instead of asking for a reload. With
  `store=err`, Chrome can't tell how it was installed, and the note is the
  folder's one.
- `&dup=1` loads `content.js` and `page.js` twice, as if the store's copy and the
  folder's were both installed. There must be a single LinguaMiner line, and each
  jump must show up once in `__seeks`.
- `&clean=1` hides the test bar and the fake Netflix subtitle. It's for the
  store's screenshots ([store_assets](../store_assets/README.md)).
- The **Netflix** page in the sidebar of the isolated app (`http://127.0.0.1:8978/`) opens
  the guide. With `fake_asb.py` connected, the asbplayer step ticks; after a
  Q in the overlay, so do the settings and extension steps. Don't click
  **Open the folder** here: it opens Finder on this Mac. pytest covers it.

## Without timing: the simulated parent

Some things depend on a few milliseconds (the hover popup opens 180 ms
after entering a word, and only then pauses). Tools can't hover that
precisely, so load the overlay page on its own, where the app is its own
parent, and drive the video by hand:

```js
// in a tab at http://127.0.0.1:8978/?embed=netflix (fake_asb.py connected)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const send = (m) => window.postMessage(m, location.origin);
send({ type: "hello", ext: "1.44.0" }); await sleep(150);
send({ type: "episode", id: "81234567", title: "Harness S01E01" });
while (!(SESSION && SEGS.length)) await sleep(100);
// line 0 runs from 1.0 to 3.4 s; the pause lands in the gap after it
send({ type: "state", t: 3.3, paused: false, dur: 60, rate: 1 }); await sleep(200);
document.querySelector("#overlay-ca .t").dispatchEvent(new MouseEvent("mouseenter"));
await sleep(250);
send({ type: "state", t: 3.6, paused: true, dur: 60, rate: 1 }); await sleep(400);
document.getElementById("overlay-ca").textContent;   // still line 0, popup open
send({ type: "top", on: true });                     // the comprehension bar comes down
```

## Disney+

`fake-disney.html` has the shape of Disney+'s player, as seen on 24 Dec 2026: an
empty `<video>` before the real one, the film's time only in
`<disney-web-player>.mediaPlayer`, seeks that take 1.5 s (`&slow=4000` for more)
and move the `<video>`'s own clock, and subtitles and ad badge in shadow roots.

Start `fake_asb.py` with `--title "Harness | Disney+"` and open
`http://127.0.0.1:8990/es-419/play/abc-1?port=8978`. On top of the list above:

- The time next to the search box is the film's. LinguaMiner's line must follow
  it, not the `<video>`'s.
- "anuncio sí/no" fakes an ad: the layer disappears whole, the keys reach the
  page (`__siteKeys`) and Disney's own subtitle comes back. Press it again and
  everything returns.
