# Images for the Chrome Web Store

Everything in `docs/store/*.png` is made from here, with the
[Netflix harness](../netflix_harness/README.md). Nothing comes from Netflix or
from anyone else: the "video" is `scene.svg`, drawn for this.

| File | What it is |
|---|---|
| `scene.svg` | The scene behind the subtitles, 1280×800. |
| `shots.js` | Takes the four screenshots. |
| `promo.html` | The 440×280 tile. Open it through the harness, which serves the icon. |

Use a separate data folder and a fake Anki port. Never point this at your real
LinguaMiner (8977) or your real Anki.

## 1. The icon

```bash
ffmpeg -y -i assets/AppIcon-1024.png \
  -vf "scale=96:96:flags=lanczos,format=rgba,pad=128:128:16:16:color=0x00000000" \
  extension/icons/128.png
cp extension/icons/128.png docs/store/icon-128.png
```

The store asks for a 96×96 drawing with 16 transparent pixels on each side.

## 2. The video, the card's image and its audio

Start `serve.py` (step 3), open `http://127.0.0.1:8990/store/scene.svg` in
Playwright at 1280×800 and save it as `/tmp/lm-store/scene.png`. Then:

```bash
mkdir -p /tmp/lm-store/videos /tmp/lm-store/data
cd /tmp/lm-store
for n in 1 2; do
  ffmpeg -y -loop 1 -i scene.png -f lavfi -i sine=frequency=440:duration=60 \
    -t 60 -r 25 -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest videos/video$n.mp4
done
ffmpeg -y -i scene.png -vf scale=640:-2 card.jpeg
ffmpeg -y -f lavfi -i sine=frequency=440:duration=3 card.mp3
```

## 3. The isolated app and the harness

Write `settings.json` **before** starting the app. `ui_lang` is the language of
the listing, and `base_language` the one words are translated into.

```bash
echo '{"language": "ca", "anki_port": 65010, "base_language": "es", "ui_lang": "es"}' \
  > /tmp/lm-store/data/settings.json
LINGUAMINER_DIR=/tmp/lm-store/data LINGUAMINER_EMBED_ORIGINS=http://127.0.0.1:8990 \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8978

# in two more terminals
python scripts/netflix_harness/fake_asb.py --lm 8978 \
  --audio /tmp/lm-store/card.mp3 --image /tmp/lm-store/card.jpeg
python scripts/netflix_harness/serve.py --videos /tmp/lm-store/videos --port 8990
```

Copy `models/spacy/ca_core_news_sm`, `translate-cat-spa` and
`translate-cat-eng` from your usual data folder into
`/tmp/lm-store/data/models/`. Without spaCy's model, the app shows a notice
over the video and the word has no type or frequency.

A new learner knows nothing, so the comprehension bar would say «Difícil». Mark
some words as known first:

```bash
for w in voler venir bon dir meu dia anar on viure casa pare porta veure bé; do
  curl -s -X POST 127.0.0.1:8978/api/words/status \
    -H 'content-type: application/json' -d "{\"lemma\":\"$w\",\"status\":\"known\"}"
done
```

## 4. The screenshots

Run `shots.js` in Playwright. It opens the harness with `&clean=1`, which hides
the test bar and the fake Netflix subtitle, and saves:

1. the line with a word's popup;
2. the card editor (Shift+Q);
3. the comprehension bar, with the mouse at the top;
4. the list of lines (G).

Then stop the app, set `ui_lang` and `base_language` to `en`, start it again and
run `shots.js` with `LANG = "en"`.

Look at each one before committing it. There must be no Netflix logo or
content, no test bar and no notice on screen, and the popup must already show
its translation.

## 5. The tile

Open `http://127.0.0.1:8990/store/promo.html` at 440×280 and save it as
`docs/store/promo-440x280.png`.

## When the app's look changes

Do steps 4 and 5 again and replace the images in the store's dashboard.
[`docs/store/README.md`](../../docs/store/README.md) says where each one goes.
