#!/bin/bash
# LinguaMiner — install from a copy of the code: Linux, and on a Mac whoever
# works on it (everyone else installs the app with bootstrap.sh). No Homebrew or
# manual ffmpeg needed: uv installs itself and static-ffmpeg provides ffmpeg if
# missing.
set -euo pipefail
cd "$(dirname "$0")"
echo "== LinguaMiner install =="

# 0) on a Mac, the same thing bootstrap.sh checks: without this it failed halfway,
# with an onnxruntime error, as there is none for Intel or for macOS 13
if [ "$(uname)" = "Darwin" ]; then
  if [ "$(uname -m)" != arm64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
    echo "LinguaMiner needs a Mac with Apple silicon (M1 or later)."; exit 1
  fi
  if [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 14 ]; then
    echo "LinguaMiner needs macOS 14 or later."; exit 1
  fi
fi

# 1) uv (Python manager; installed by itself if missing, without sudo)
if ! command -v uv >/dev/null 2>&1; then
  echo "-- Installing uv --"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || { echo "Could not install uv. See https://docs.astral.sh/uv/"; exit 1; }

# 2) espeak-ng (optional: the main voice is Piper; this only adds IPA)
if ! command -v espeak-ng >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install espeak-ng || true
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y espeak-ng || true
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y espeak-ng || true
  elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --needed --noconfirm espeak-ng || true
  fi
fi

# 3) environment and dependencies, with the exact versions of uv.lock: the same
# combination that passed the tests, not the latest released today. That is how
# PyAV 19, which broke Transcribe (#8), and the yt-dlp with the 403 (#9) slipped
# in. --inexact: don't delete the packages the app installs in the venv (the ones
# the Japanese, Chinese and Russian spaCy models ask for, or old models).
echo "-- Installing dependencies --"
uv sync --frozen --inexact --no-dev --python 3.12

# Models are no longer downloaded here: the first-run wizard first asks which
# language you study. Before, everyone downloaded the Catalan ones.

# 4) startup check
# If the app can't even be imported, the desktop window came up blank and the
# user had no way of knowing why. Better to fail here, with the error in front,
# than on the first double click.
echo "-- Checking that the app starts --"
LOG="$(mktemp)"
if ! .venv/bin/python -c "from app.main import app" 2>"$LOG"; then
  echo
  echo "ERROR: the install finished but the app doesn't start."
  echo "This is what failed:"
  echo
  sed 's/^/    /' "$LOG"
  rm -f "$LOG"
  echo
  echo "Please paste those lines in https://github.com/thecopybookhare-cmd/lingua-miner/issues"
  exit 1
fi
rm -f "$LOG"
echo "   ok"

# 5) launcher
if [ "$(uname)" = "Darwin" ]; then
  ./make-app.sh || echo "WARNING: could not create LinguaMiner.app"
  echo
  echo "Done! Open LinguaMiner (press Command-Space and type its name) or run ./run.sh"
else
  # desktop launcher on Linux (applications menu)
  APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$APPS_DIR"
  cat > "$APPS_DIR/linguaminer.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=LinguaMiner
Comment=Mine languages from video — Anki cards in one click
Exec=$(pwd)/run.sh
Path=$(pwd)
Icon=$(pwd)/static/icons/icon-512.png
Terminal=false
Categories=Education;Languages;
DESK
  chmod +x "$APPS_DIR/linguaminer.desktop" 2>/dev/null || true
  echo
  echo "Done! Start it with:  ./run.sh    or from your applications menu (LinguaMiner)"
fi
echo "Optional: install Anki (https://apps.ankiweb.net) + the AnkiConnect add-on (2055492159)."
echo "When the app opens, pick the language you're learning: it downloads what that language needs."
