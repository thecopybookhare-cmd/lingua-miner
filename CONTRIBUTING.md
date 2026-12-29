# Contributing to LinguaMiner

LinguaMiner is a free app looked after by one person, and it teaches thirteen
languages. Nobody speaks them all, so a good part of what is wrong with it can only
be seen by somebody else. This page is for that somebody.

## Without writing code

**Tell us when a meaning is wrong.** If you speak or study one of the languages,
you will run into a word whose translation doesn't fit the sentence. Send us
[the word, the sentence and what it should say](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=wrong_meaning.yml).
One word is enough. French, German, Catalan and English have been checked against
a list of sentences; the other nine have not.

**Try it on Windows or Linux.** It is developed on a Mac. GitHub installs it on
clean machines with all three systems, but a machine doesn't notice that a window
opens too small or that a message makes no sense. If the installation goes badly,
or just oddly, [say so](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=bug_report.yml).

**Report a site that doesn't work.** Video sites change without warning.
[A link and what happened](https://github.com/thecopybookhare-cmd/lingua-miner/issues/new?template=site.yml)
is all we need.

**Translate.** The interface is in Spanish, Catalan and English, and its texts are
all in one file, `static/i18n.js`. The [install guide](docs/es/install-guide.md),
the [Netflix guide](docs/es/netflix.md) and the [tutorial](docs/es/tutorial.md) are
also in Spanish; none of them is in Catalan yet. If you'd rather not use git, say
which one you want to do and we'll sort out the rest.

Questions, ideas and things you made with it go in the
[discussions](https://github.com/thecopybookhare-cmd/lingua-miner/discussions).

## What happens after you write

The maintainer reads everything and answers, usually within a week. A pull request
can take two, because it gets tried in the app before it goes in. If you've heard
nothing after that, write again in the same place: it was missed, not ignored.

When something is fixed, the issue says in which version. If it was your report or
your code, the release notes say so too.

Please write issues, commits and code comments in English, so that anybody can
follow them. If a report comes more easily in Spanish or Catalan, send it like
that; it's as welcome. Security problems go [in private](SECURITY.md), and
everybody follows the [code of conduct](CODE_OF_CONDUCT.md).

## Setting up the code

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/), which
brings the right Python with it.

```bash
git clone https://github.com/thecopybookhare-cmd/lingua-miner.git
cd lingua-miner
uv sync
uv run ruff check app/ tests/
uv run pytest tests/
```

`uv sync` takes a little under 1 GB of disk. With
[Node](https://nodejs.org/) and ffmpeg installed, the tests for the interface and
for cutting audio run too; without them they are skipped.

The tests use a data folder of their own, so they never touch your words or your
cards. If LinguaMiner isn't installed on this computer, a few of them download the
Catalan translator and dictionary, about 80 MB, every time you run them. To avoid
that, download Catalan once in the app as shown below, and put the same
`LINGUAMINER_DIR` in front of `pytest`: the tests take the models from there and
nothing else.

To run the app from the code:

```bash
LINGUAMINER_DIR=/tmp/lm-dev LINGUAMINER_ANKI_HOST=127.0.0.2 uv run uvicorn app.main:app --port 8979
```

In PowerShell:

```powershell
$env:LINGUAMINER_DIR = "$env:TEMP\lm-dev"
$env:LINGUAMINER_ANKI_HOST = "127.0.0.2"
uv run uvicorn app.main:app --port 8979
```

Then open <http://127.0.0.1:8979>. The first setting keeps its words apart from
those of an installed LinguaMiner. The second is an address where there is no Anki:
without it, the cards you make while testing go into your real collection. Leave it
out when Anki is what you want to test, with another Anki profile open.

[How it is built](docs/architecture.md) shows you around the code.
[Adding a language](docs/adding-a-language.md) is mostly one entry in a file, when
the pieces for that language exist. Issues marked
[good first issue](https://github.com/thecopybookhare-cmd/lingua-miner/labels/good%20first%20issue)
can be done without knowing the rest of the app.

## Before a pull request

If it's a big change, ask first, so you don't spend a weekend on something that
won't go in.

- `ruff` and `pytest` pass. GitHub runs them again.
- A change in behaviour comes with a test that failed before it.
- Follow the style around your change. Please don't run `ruff format` on the
  whole repository: the layout is by hand on purpose.
- Anything the user reads goes in `static/i18n.js`, in the three languages. If you
  don't speak one of them, write it in English and say so in the pull request.
- One thing per commit, and a message that says why.

The maintainer writes much of the code with an AI assistant, and reviews it and
tries it before it goes out. You can use one too, as long as you understand what
you send and have tried it yourself.

## The extension and the Chrome store

The app and the extension update separately: the app from GitHub, the extension
from the Chrome Web Store, when Google approves it. So:

- **The app understands any extension from `EXT_MIN`** (`static/embed.js`), and
  the extension any app from 1.44.0. Each ignores the messages it doesn't know.
- **`EXT_MIN` only goes up to a version the store has already published.** The
  release that changes the extension never raises it at the same time: people
  would be waiting for an extension that doesn't exist yet. Until the store has its
  first one, everybody loads the folder that comes with the app, so it can ask for
  that same version.
- **A published number always means the same files.** If you touch `extension/`
  after an upload, raise its version too. pytest reminds you.
- To know whether the extension changed since the one in the store:
  `python scripts/build_extension.py --changed`.
- If it did, once it reaches `main` the `extension-zip.yml` workflow publishes a
  separate release, `extension-v<version>`, with the .zip to upload. It never
  becomes the latest one, because the Windows installer hangs from
  `releases/latest`.
- When Google publishes that version, the maintainer fills in
  `EXTENSION_STORE_VERSION` and `EXTENSION_STORE_FINGERPRINT` in `app/config.py`
  (the fingerprint is in the notes of that release) and, the first time,
  `EXTENSION_STORE_URL`, in a commit to `main`.

The steps in Google's dashboard, with every text: `docs/store/README.md`.
