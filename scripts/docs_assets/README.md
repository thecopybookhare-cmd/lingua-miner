# The images in the README and the tutorial

Every clip and screenshot in `docs/screenshots` and `docs/tutorial` is made from
here, with the real app, except `film-subtitles.webp`: that one is a recording of the
extension over *Tears of Steel*, a film with a free licence that asks to be credited
([credits](../../THIRD_PARTY_NOTICES.md#pictures-in-the-documentation)). Nothing else comes
from a real show: the film is drawn
([`scene.svg`](../store_assets/scene.svg)), its lines were written for this and
the app's own voice reads them. The book is the Grimms' *Der Froschkönig*, in the
public domain.

| File | What it does |
|---|---|
| `film.py` | Makes the two episodes, with their subtitles. |
| `seed.py` | Fills an empty app: episodes, a book and some known words. |
| `fake_anki.py` | Pretends to be Anki, and shows the last card with the app's template. |
| `card.html` | The Anki window around that card. |
| `clips.js` | Moves a drawn mouse through the app and saves the frames. |
| `to_webp.py` | Turns each folder of frames into an animated WebP. |
| `social.html` | The image people see when the link is shared. |

Never point this at your real LinguaMiner (8977) or your real Anki: it marks
words and creates cards.

## 1. A separate app

German into English, with its dictionary, translator and voice downloaded (the
app's guide does it the first time).

```bash
mkdir -p /tmp/lm-docs/data /tmp/lm-docs/frames
echo '{"language": "de", "base_language": "en", "ui_lang": "en", "anki_port": 65010}' > /tmp/lm-docs/data/settings.json
export LINGUAMINER_DIR=/tmp/lm-docs/data
uv run python scripts/docs_assets/fake_anki.py --port 65010 --out /tmp/lm-docs/anki &
uv run uvicorn app.main:app --port 8979 &
```

## 2. The film and the words

Save `scripts/store_assets/scene.svg` as `/tmp/lm-docs/scene.png`, 3840 pixels
wide (a browser at 1280×800 with a scale of 3 does it). Then:

```bash
uv run python scripts/docs_assets/film.py --scene /tmp/lm-docs/scene.png --out /tmp/lm-docs
uv run python scripts/docs_assets/seed.py --app http://127.0.0.1:8979 --films /tmp/lm-docs
```

## 3. Record

Run `clips.js` in Playwright. It is one function that takes the page: paste it in
the *run code* tool of its MCP server, or call it from a script. `WANT` at the top
picks some clips; empty records them all.

## 4. Pack

```bash
python scripts/docs_assets/to_webp.py /tmp/lm-docs/frames docs/screenshots demo demo-light anki-card reader reader-sentence
python scripts/docs_assets/to_webp.py /tmp/lm-docs/frames docs/tutorial 00-guide 01-library 02-colors 03-mining 04-transcript 05-words 06-settings
```

The still picture of the two sides, `anki-card-sides`, is `card.html?side=both` on the
fake Anki after making a card, at 900×660 with a scale of 2. Save it as
`/tmp/lm-docs/frames/anki-card-sides.png` and pack it with the others.

It needs `img2webp` and `cwebp` (`brew install webp`, `apt install webp`).
Look at every clip before committing it.

## The sharing image

`python3 -m http.server 8997` in the root of the repository, open
`http://127.0.0.1:8997/scripts/docs_assets/social.html` at 1280×640 and save it as
`docs/screenshots/social.png`. The website uses it on its own; on GitHub it is
uploaded by hand, in *Settings → General → Social preview*.
