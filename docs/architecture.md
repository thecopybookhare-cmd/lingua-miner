# How LinguaMiner is built

LinguaMiner is a small web server that runs on your own computer and a page that
talks to it. The server is Python (FastAPI) with a SQLite file. The page is plain
JavaScript, with no framework and no build step: edit a file, reload, and you see
the change. The desktop app is that same page in a window of its own.

This page is for somebody about to change the code. To set it up, start with
[CONTRIBUTING](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/CONTRIBUTING.md).
To use the server from a script of yours, see [the local API](api.md).

- [From a video to a card](#from-a-video-to-a-card)
- [The server](#the-server)
- [The page](#the-page)
- [What is saved, and where](#what-is-saved-and-where)
- [The browser extension](#the-browser-extension)
- [Tests](#tests)
- [Dependencies and CI](#dependencies-and-ci)
- [Models and dictionaries](#models-and-dictionaries)

## From a video to a card

1. A video, a book or a link becomes a **session**. Its text is a list of lines,
   each with its start and end time. They come from the video's own subtitles
   (`subs.py`), from listening to it (`transcribe.py`) or from a book
   (`textimport.py`).
2. `nlp.py` splits each line into **tokens** with their dictionary form, their part
   of speech and how common they are. The page paints them with the status each
   word has.
3. A click on a word goes to `POST /api/lookup`. The dictionaries give the possible
   meanings, the whole line is translated, and that translation decides which
   meaning goes first.
4. Q goes to `POST /api/cards/mine`. `media.py` cuts the audio and the frame with
   ffmpeg, and `anki.py` sends the card. If Anki is closed, the card waits in the
   database and goes out later.

The front, the back and the styling of the cards are in `anki.py`, and reach everybody's
Anki with the next card, except whoever changed them there: theirs stays. To tell them
apart, `anki_designs.py` has the fingerprint of every design the app has written. After
changing the design, run `python scripts/anki_designs.py` and commit the table with it.

The cards of a word and the cards of a sentence are two note types, each with its own
design. Someone can choose a note type of their own for either: `notetypes.py` guesses
which field each thing goes in, and nothing of that note type is ever changed, only
notes added to it.

## The server

`app/main.py` has every route, and most of the glue between the modules below. It
is long. Searching for the path of the route is the quickest way in.

| To change | Look in |
|---|---|
| What a language needs: models, voice, dictionaries | `languages.py` |
| How a line is split into words, and their dictionary form | `nlp.py`, `verbforms.py`, `spanish_verbs.py`, `forms.py`, `nouns.py`, `readings.py` and `japanese_numbers.py` (how Japanese is read, and the readings over the kanji on the card) |
| The table of a verb | `conjugation.py`: Catalan out of the form dictionary, French and Spanish by rule (`french_conjugation.py`, `spanish_conjugation.py`) |
| The meanings of a word | `wikdict.py`, `dictionary.py`, `slang.py`, `slang_es.py`, `userdict.py`, and three lists written by hand that go before them: `basics.py`, `catalan_words.py` and `spanish_words.py` (the most used words) and `little_words.py` (pronouns, articles and particles, by their form) |
| Which meaning the sentence has | `counterpart.py`, `spanish.py` and `english.py` (the grammar of the language the meanings are in), and `_word_senses` in `main.py` |
| Whether a card already made says something else today, and changing it in Anki | `old_cards.py` |
| Expressions of several words | `expressions.py`, `idioms.py`, `spanish_idioms.py` |
| The translation of the line | `translate.py`, `colloquial.py`, `apple_translate.py`, `deepl.py` |
| Why a word is said that way in its line, by an AI model | `explain.py` |
| Opening links and playing them | `stream.py`, `ytdlp.py`, `youtube.py`, `media.py` |
| Listening to the video of any other page | `webaudio.py`, and `door.py`: what a page brings only goes out to the internet, never to this computer or its network |
| Listening to a video and writing its subtitles | `transcribe.py`, `hub.py` (its models, from Hugging Face), `progressive.py`, `feed.py` (the sound, as it comes), `webaudio.py` (the film of a web page) |
| Looking for subtitles on OpenSubtitles | `opensubs.py`. It needs the app's key (`OPENSUBTITLES_KEY` in `config.py`): without it, it isn't offered. Never ask people for a key of their own: OpenSubtitles wants one per app, and blocks those that do. Their credit, in the box, goes as it is: their terms ask for it |
| Noticing that a video's lines are in another language than the one studied | `other_language.py` |
| Cards and Anki | `anki.py`, `anki_designs.py`, `notetypes.py`, `apkg.py` |
| Netflix and Disney+ | `asbws.py`, `ankiproxy.py`, `asbsettings.py` |
| Pronunciation | `piper_tts.py`, `tts.py`, `ipa.py` |
| Word lists from other apps, and your level | `wordlist.py`, `vocab.py` |
| The window, updates, share mode, reports | `desktop.py`, `update.py`, `share.py`, `diagnostics.py` |
| What happens when it is opened twice | `instance.py`, `_who_is_open` in `desktop.py` |

A line is translated by DeepL if the user has put in a key, by the macOS translator
if that Mac has it, and otherwise by the model that comes with the language.

"Explain it" asks whoever the user has set up, and only when it is pressed, or when a card is made if the user wants it in all of
them (`explain_cards`): the page asks once the card is made, so that it doesn't wait. Each one is a
`Provider` in `explain.py`: a name, whether it is ready, and how it is asked. What the
model is told is at the top of that file, and is the same for all of them.

Some things that are easy to trip over:

- **Slow work runs in a job.** `jobs.start` runs it in a thread and returns an id,
  and the page asks `/api/jobs/{id}` until it ends. Jobs live in memory, so they are
  gone when the app closes.
- **One server per data folder.** The server locks `open.lock` in it while it runs,
  and a second one on the same folder refuses to start. Opening the app again brings
  up the window of the one that is open. Importing `app.main` takes no lock.
- **Errors carry a key.** `_err("err.bad_url", …)` in a route and
  `jobs.JobError("err.no_net", …)` in a job. The page translates the key with
  `static/i18n.js`. The text next to it is in Spanish and is only a fallback.
- **Optional pieces fail quietly.** With no voice or no dictionary, the function
  returns an empty value and the app goes on. `failures.py` tells the user once.
- **Fields called `_es` mean "in the language you translate into"**, which can be
  English. The app began as Catalan to Spanish, and card fields still have Catalan
  names: `paraula` is the word, `lema` its dictionary form, `frase` the sentence.
- **Who may call the server is decided in one place**, `guest_gate` in `main.py`. It
  refuses unknown hosts and writes that come from another website, and in share mode
  it keeps guests away from what only the owner may do. A new route that changes
  something needs a thought about guests: see `_ADMIN_POSTS`.

## The page

`static/index.html` loads these scripts in this order, and they share one global
scope:

| File | What it has |
|---|---|
| `i18n.js` | Every text, in Spanish, Catalan and English |
| `embed.js` | What changes when the page is on top of Netflix, Disney+ or another page's video |
| `embed-web.js` | Only for any other page: its subtitles, a file of one's own, or opening the video in LinguaMiner |
| `nav.js`, `segmap.js`, `charts.js`, `compare.js` | Calculations that don't touch the page, so they are easy to test |
| `explain.js` | "Explain it": its button in the word popup and its box in Settings |
| `cards.js` | Cards of a word or of a sentence, and the note type they go to: its buttons and its rows in Settings |
| `best.js` | The best words of a video: which ones and in what order, their list, and all their cards in one go. Over a page it plays the lines again one by one to record them; the rest are a job in the server (`/api/cards/batch`) |
| `old-cards.js` | "My old cards": the cards already in Anki that would say something else today, to change them there and take it back (`/api/old-cards`) |
| `dictation.js` | The dictation: a line is heard, with its text hidden, and written |
| `pages.js` | The order of the library and its "Keep watching", and the Reader, Words and Statistics pages |
| `sync.js` | Putting the subtitles on time: by listening, or by hand |
| `opensubs.js` | The box that looks for subtitles on OpenSubtitles, in the app's player and over a page |
| `other-language.js` | The notice that the lines are in another language than the one studied, and changing the video to it |
| `guide.js` | The setup guide |
| `keys.js` | DeepL's and Gemini's keys, in three drawn steps: from the guide, Tutorials and Settings |
| `lang-menu.js` | The language being studied, with its flag, at the top of the sidebar; and changing it |
| `app.js` | The rest: the library, the player, the word popup, the card editor, the settings |

A new text needs its key in the three languages, or a test fails. The scripts are
loaded with `?v=` and the version, so that an update isn't hidden by the browser's
cache.

## What is saved, and where

Everything is in one folder: `~/Library/Application Support/LinguaMiner` on a Mac,
`%APPDATA%\LinguaMiner` on Windows, `~/.local/share/LinguaMiner` on Linux, or
wherever `LINGUAMINER_DIR` says.

| | |
|---|---|
| `app.db` | SQLite: `sessions`, `cards`, `word_status`, `word_by_hand`, `explanations` |
| `settings.json` | The settings |
| `deepl.json` | The DeepL key, apart from the settings |
| `explain.json` | Who explains the words, with its key, apart from the settings |
| `opensubtitles.key` | Only for developing: another OpenSubtitles key, to use instead of the app's |
| `anki-design.json` | Which card design the app last wrote to Anki |
| `anki-own-design.json` | The person's card design, when they chose LinguaMiner's in Settings |
| `media/` | The audio and pictures of the cards |
| `downloads/` | Imported videos |
| `models/` | Translators, voices, dictionaries and spaCy models |

A word's status belongs to its dictionary form and its language, and is `learning`,
`known`, `ignored` or `tracking`. No row means the word is new. `word_by_hand` lists
the ones the person set, which syncing with Anki leaves alone.

Changes to the tables go in `connect()` in `db.py`, and have to work on the database
of somebody who hasn't updated for months. If you change how lines are split into
words, raise `TOK_VERSION` in `nlp.py`: sessions are split again when they are opened.

## The browser extension

`extension/` puts the page on top of the video on Netflix and Disney+. It reads their
subtitles and records the line of a card, a few seconds of the tab. LinguaMiner never
downloads the video. If it can't read the subtitles, they can still come from
[asbplayer](https://github.com/killergerbah/asbplayer), a separate extension, which also
does the rest for whoever already uses it.

```text
the site's page
  content.js        reads the clock, catches the keys, shows and hides the overlay
  record.js         takes the video to a line and records it
  page.js           seeks through Netflix's own player (page-disney.js for Disney+)
  page-subs.js      finds the subtitles in the language being studied
                    (page-disney-subs.js for Disney+)
  overlay.html      a transparent iframe that belongs to the extension
    LinguaMiner     http://127.0.0.1:8977/?embed=netflix, the same page as always

background.js       the icon, and permission to record the tab. On installing it and when
                    Chrome starts, tells the app it is there (/api/extension/hello)
recorder.html       records, out of sight, and closes when the line ends or the tab goes away

content.js -> overlay -> /api/streaming/open    the subtitles
                         /api/streaming/clip    the recording
asbplayer  -> /ws            LinguaMiner asks it for the subtitles and to record a line
asbplayer  -> /ankiconnect   sends the recording as if LinguaMiner were Anki
```

`overlay.html` is in the middle for two reasons: Netflix doesn't allow an iframe to
`127.0.0.1` in its page, and this way the site never talks to LinguaMiner.

`content.js` sends the time (`state`), the keys and the clicks outside. The page
answers with commands for the player (`cmd`), the areas of the screen it is using
(`zones`) and the keys it wants (`keys`). Outside those areas the overlay lets clicks
through, so the site's own controls keep working. In the page, `RemoteVideo` in
`embed.js` behaves like a `<video>`, and the rest of the code doesn't know the
difference.

### On any other page

The extension from the folder also goes over the video of any page, but only after a click
on its icon. That is what `activeTab` gives: nothing is asked for on installing.

```text
background.js       on the click, puts web-video.js in every frame it can reach, and
                    chooses. For a player of another site it asks Chrome for that site only,
                    and for all of them if the player went on to one Chrome doesn't name
  web-video.js      which <video> is being watched, also inside components
  web-site.js       the same things NETFLIX and DISNEY say in content.js, on the <video> itself
  page-web-subs.js  finds the page's subtitles
```

A film is known by the address of the page or, if the player is another site's, by the
player's: `web:<hash>`. The address goes without what only says where the visit came from.
The address of the page around is kept too (`film_page`): it is the one the library opens.
What isn't told by the brand of the player but by what each `<video>` does: a short one over
the film is an ad, one that repeats without sound is decoration, one inside a link is a
preview.

**Who may show LinguaMiner.** `frame-ancestors` lists Netflix and Disney+, and it can't list
every page: any of them could then put LinguaMiner under a trick to get clicks from it. So
each time the overlay opens, it asks the app for a ticket (`/api/streaming/ticket`,
`app/tickets.py`), which only an extension can do, by its `Origin`. The ticket is good once,
for 30 seconds, and only the pages it names go in the header. The page itself can also open
`overlay.html`, so the overlay first needs a pass that `background.js` only gives to
`content.js`.

**A film without subtitles.** `webFilm()` in `embed-web.js` makes its session, still without
lines, and gives the app the addresses its player had asked for. `webaudio.py` takes from
them the lightest thing that sounds, and only then is yt-dlp asked, once. Those addresses are
never saved nor logged, and one that isn't of the open internet isn't followed.

[scripts/player_bench](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/scripts/player_bench/README.md) has a page for each way of making
a player, and opens them all in a real Chrome.

[extension/README.md](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/extension/README.md) goes file by file. You don't need an
account to work on it:
[scripts/netflix_harness](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/scripts/netflix_harness/README.md) has a pretend Netflix,
a pretend Disney+ and a pretend asbplayer.

## Tests

`tests/conftest.py` gives every run its own data folder and stands in for Anki, so
your words and cards are never touched. Two kinds may look odd at first:

- `tests/fakebrowser.py` runs the real files in `static/` inside Node, on a pretend
  page. `tests/fakestream.js` does the same with the extension.
- `scripts/translation_check` measures how many words get the right meaning on a list
  of sentences. Run it before and after touching the meanings of a language.

## Dependencies and CI

Versions are pinned in `uv.lock`, and the installers, the updater, Docker and CI all
install exactly those. To move them forward, run `uv lock --upgrade`, or
`uv lock --upgrade-package yt-dlp` for one, and let CI and the install test run.

Every pull request runs the linter and the tests on Linux, macOS and Windows. If it
touches the app or the installers, it also installs LinguaMiner on the three. That
test runs every Monday too, along with a check that YouTube links still open, which
also tries the newest yt-dlp.

## Models and dictionaries

- Transcription: [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and for
  Catalan also
  [projecte-aina/faster-whisper-large-v3-ca-3catparla](https://huggingface.co/projecte-aina/faster-whisper-large-v3-ca-3catparla).
- Translation: [softcatala/translate-cat-spa](https://huggingface.co/softcatala/translate-cat-spa)
  for Catalan, OPUS-MT models for most of the others and NLLB for Cantonese, all run
  with CTranslate2.
- Words: spaCy and wordfreq.
- Meanings: Apertium's bilingual dictionaries, and Wiktionary through
  [kaikki.org](https://kaikki.org/) and [WikDict](https://www.wikdict.com/). Chinese
  uses [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cc-cedict)
  (CC BY-SA 4.0), and Cantonese also [CC-Canto](https://cantonese.org/) (Pleco,
  CC BY-SA 3.0).
- German genders and plurals:
  [german-nouns](https://github.com/gambolputty/german-nouns) (Wiktionary,
  CC BY-SA 4.0).
- Video links: yt-dlp. Voices: Piper.

Licences are in
[THIRD_PARTY_NOTICES.md](https://github.com/thecopybookhare-cmd/lingua-miner/blob/main/THIRD_PARTY_NOTICES.md).
