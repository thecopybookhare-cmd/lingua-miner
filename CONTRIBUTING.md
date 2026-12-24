# Contributing to LinguaMiner

Thank you for your interest. This is a small MIT project, looked after by one
person. English, Spanish and Catalan are all fine, in issues, pull requests and
commits.

Found a bug, or have an idea? An [issue](https://github.com/thecopybookhare-cmd/lingua-miner/issues)
or a [discussion](https://github.com/thecopybookhare-cmd/lingua-miner/discussions)
is already a contribution. For a big change, ask before writing it.
Security problems go [in private](SECURITY.md). Everybody follows the
[code of conduct](CODE_OF_CONDUCT.md).

## Setting it up

You need [uv](https://docs.astral.sh/uv/), ffmpeg, and Node for the interface
tests.

```bash
git clone https://github.com/thecopybookhare-cmd/lingua-miner.git
cd lingua-miner
uv sync
uv run ruff check app/ tests/
uv run pytest tests/
```

The tests download nothing and don't touch your words: they use their own data
folder. To run the app with a separate one too:

```bash
LINGUAMINER_DIR=/tmp/lm-dev uv run uvicorn app.main:app --port 8979
```

[How it is built](docs/architecture.md) explains the pieces, and
[adding a language](docs/adding-a-language.md) is mostly one entry in a file.

## Before a pull request

- `ruff` and `pytest` pass. GitHub runs them again.
- A change in behaviour comes with a test that failed before it.
- Follow the style around your change. Please don't run `ruff format` on the
  whole repository: the layout is by hand on purpose.
- Anything the user reads goes in `static/i18n.js`, in the three languages.
- One thing per commit, and a message that says why.

## The extension and the Chrome store

The app and the extension update separately: the app from GitHub, the extension
from the Chrome Web Store, when Google approves it. So:

- **The app understands any extension from `EXT_MIN`** (`static/embed.js`), and
  the extension any app from 1.44.0. Each ignores the messages it doesn't know.
- **`EXT_MIN` only goes up to a version the store has already published.** The
  release that changes the extension never raises it at the same time: people
  would be waiting for an extension that doesn't exist yet.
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
