# How LinguaMiner is built

FastAPI + SQLite + vanilla JS (no build step). Pieces:
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) with
[projecte-aina/faster-whisper-large-v3-ca-3catparla](https://huggingface.co/projecte-aina/faster-whisper-large-v3-ca-3catparla),
[softcatala/translate-cat-spa](https://huggingface.co/softcatala/translate-cat-spa)
and OPUS-MT CTranslate2 models per language, Apertium bilingual dictionaries,
spaCy, wordfreq, yt-dlp, Piper TTS, AnkiConnect. Word definitions come from
Wiktionary via [kaikki.org](https://kaikki.org/) and
[WikDict](https://www.wikdict.com/), except for Chinese and Cantonese:
[CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cc-cedict) (CC BY-SA 4.0) and
[CC-Canto](https://cantonese.org/) (Pleco, CC BY-SA 3.0). German noun genders and plurals from
[german-nouns](https://github.com/gambolputty/german-nouns) (Wiktionary,
CC BY-SA 4.0).

Language profiles live in [`app/languages.py`](../app/languages.py) — adding a
language is mostly adding one entry there.

## Working on it

```bash
uv sync                              # exact versions from uv.lock, dev tools included
uv run ruff check app/ tests/        # lint
uv run pytest tests/                 # tests
```

Dependencies are pinned in `uv.lock`, and the installers, the updater, Docker
and CI all install exactly those versions. To move them forward, run
`uv lock --upgrade` (or `uv lock --upgrade-package yt-dlp`) and let CI and the
install test run. The weekly YouTube check also tries the newest yt-dlp, so
you hear about a breaking release before it reaches the lock.

CI runs lint + tests on Linux/macOS/Windows on every push, and a separate
workflow runs the real installers on all three every week.
