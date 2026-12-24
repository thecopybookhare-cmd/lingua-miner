#!/bin/bash
# Instala, usa, actualiza y desinstala de verdad, como lo haría una persona:
#   installer/mac/test.sh dist CARPETA-NUEVA
# Lo ejecuta mac-app.yml en un Mac limpio. También sirve en el tuyo: todo queda
# en la carpeta que le des (HOME incluido) y la app de prueba usa otro puerto.
# Compílala entonces con otro BUNDLE_ID (build.sh), o macOS la confundirá con la
# LinguaMiner que tengas abierta.
#   SEED=carpeta   sin internet: de ahí copia `uv-cache` y `python`
set -euo pipefail
DIST="$(cd "$1" && pwd)"
[ ! -e "$2" ] || { echo "$2 already exists: give me a new folder"; exit 1; }
mkdir -p "$2/shots" "$2/www" "$2/home" "$2/bin"
WORK="$(cd "$2" && pwd)"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

export HOME="$WORK/home"
APP="$HOME/Applications/LinguaMiner.app"
PROGRAM="$HOME/Library/Application Support/LinguaMinerProgram"
DATA="$HOME/Library/Application Support/LinguaMiner"
export LINGUAMINER_DIR="$DATA" LINGUAMINER_PORT="${LINGUAMINER_PORT:-8983}"
URL="http://127.0.0.1:$LINGUAMINER_PORT"
LAUNCHER="$APP/Contents/MacOS/LinguaMiner"
SERVER=""

ok() { echo "OK    $1"; }
fail() {
  echo "FAIL  $1"
  shot failure
  for f in "$PROGRAM/install.log" "$DATA/desktop.log" "$WORK/bootstrap.log"; do
    [ ! -f "$f" ] || { echo "--- $f"; tail -30 "$f"; }
  done
  exit 1
}
# La pantalla entera, solo en CI: en tu Mac saldría lo que tengas abierto
shot() { [ -z "${CI:-}" ] || screencapture -x "$WORK/shots/$1.png" || true; }
health() { curl -sf --noproxy '*' --max-time 3 -o /dev/null "$URL/api/health"; }
wait_app() { for _ in $(seq "$1"); do health && return 0; sleep 1; done; return 1; }
wait_closed() { for _ in $(seq "$1"); do health || return 0; sleep 1; done; return 1; }
installed() { cat "$PROGRAM/code/.mac-app" 2>/dev/null || echo nothing; }
# Solo lo que ha abierto esta prueba: lo delata la carpeta
stop_all() {
  local pid
  for pid in $(pgrep -f "$WORK/home" || true); do
    [ "$pid" = "$$" ] || kill "$pid" 2>/dev/null || true
  done
}
finish() {
  stop_all
  [ -z "$SERVER" ] || kill "$SERVER" 2>/dev/null || true
  /System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister \
    -u "$APP" >/dev/null 2>&1 || true
}
trap finish EXIT

# publish VERSIÓN [línea para app/main.py]: una versión nueva de mentira
publish() {
  local d="$WORK/src-$1"
  mkdir "$d"
  tar xzf "$DIST/LinguaMiner-src.tar.gz" -C "$d"
  sed -i '' "s/^version = .*/version = \"$1\"/" "$d/pyproject.toml"
  [ -z "${2:-}" ] || { printf '%s\n' "$2" | cat - "$d/app/main.py" > "$d/m"; mv "$d/m" "$d/app/main.py"; }
  tar czf "$WORK/www/LinguaMiner-src.tar.gz" -C "$d" .
  (cd "$WORK/www" && { echo "# LinguaMiner $1"; shasum -a 256 LinguaMiner-mac.zip LinguaMiner-src.tar.gz; } > SHA256SUMS)
}

cp "$DIST"/LinguaMiner-mac.zip "$DIST"/LinguaMiner-src.tar.gz "$DIST"/SHA256SUMS "$WORK/www"
python3 -u -m http.server 0 --bind 127.0.0.1 --directory "$WORK/www" > "$WORK/server.log" 2>&1 &
SERVER=$!
for _ in $(seq 50); do grep -q "port" "$WORK/server.log" && break; sleep 0.2; done
LINGUAMINER_RELEASE="http://127.0.0.1:$(sed -n 's/.* port \([0-9]*\) .*/\1/p' "$WORK/server.log")"
export LINGUAMINER_RELEASE

# Un Mac sin las herramientas de Apple: git, cc… existen y solo sirven para pedir
# que se instalen. DEVELOPER_DIR estropea también los de /usr/bin.
for tool in git cc c++ gcc clang clang++ make xcrun swiftc ld; do
  printf '#!/bin/bash\necho "%s $*" >> "%s/tools.log"\nexit 1\n' "$tool" "$WORK" > "$WORK/bin/$tool"
  chmod +x "$WORK/bin/$tool"
done
export PATH="$WORK/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/does-not-exist

echo "-- What the one-line install downloads --"
mkdir "$WORK/zip"
ditto -x -k "$WORK/www/LinguaMiner-mac.zip" "$WORK/zip"
codesign --verify --deep --strict "$WORK/zip/LinguaMiner.app" || fail "signature"
ok "the signature survives zipping and unzipping"

echo "-- No internet: it says so and leaves nothing half done --"
code=0
HOME="$WORK/offline" HTTPS_PROXY=http://127.0.0.1:9 \
  "$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --install > "$WORK/shots/offline.log" || code=$?
tail -2 "$WORK/shots/offline.log"
[ "$code" = 20 ] || fail "exit code 20 (got $code)"
[ ! -e "$WORK/offline/Library/Application Support/LinguaMinerProgram/code" ] || fail "leaves no app that cannot open"
ok "exit code 20, and nothing half done"
"$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --snapshot "$WORK/shots/window.png"
"$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --snapshot "$WORK/shots/window-error.png" error

if [ -n "${SEED:-}" ]; then
  mkdir -p "$PROGRAM"
  cp -c -R "$SEED/uv-cache" "$SEED/python" "$PROGRAM/"
  export UV_OFFLINE=1 HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY=127.0.0.1,localhost
fi

echo "-- Install with the one-line command --"
mkdir -p "$DATA"
echo '{"anki_port": 65023}' > "$DATA/settings.json"        # nunca un Anki de verdad
start=$SECONDS
bash < "$ROOT/bootstrap.sh" | tee "$WORK/bootstrap.log" || fail "bootstrap.sh"
for n in $(seq 900); do
  health && break
  case "$n" in 5|15|40) shot "1-installing-$n" ;; esac
  sleep 1
done
health || fail "the app opens by itself and answers"
ok "the app opens by itself and answers, after $((SECONDS - start)) s"
for n in 1 2 3; do sleep 1; shot "2-opening-$n"; done
sleep 5
# cuánto está en blanco la ventana: de que arranca a que pide la página y los datos
for what in "starting LinguaMiner" "GET /style.css" "GET /api/setup-status"; do
  grep -m1 "$what" "$DATA/desktop.log" | cut -c1-110 || true
done
shot 2-the-app
ps -axo command= | grep "^$PROGRAM/code/.venv/bin/python -m app.desktop" >/dev/null || fail "with its own Python"
grep -q "clean shutdown\|browser mode\|webview unavailable" "$DATA/desktop.log" && fail "in its own window"
[ ! -e "$WORK/tools.log" ] || { cat "$WORK/tools.log"; fail "without Git or a compiler"; }
ok "in its own window, without Git or a compiler"
[ ! -e "$PROGRAM/uv-cache" ] && [ ! -e "$PROGRAM/code.new" ] || fail "leaves nothing behind"
[ -z "$(xattr -r "$APP" "$PROGRAM" 2>/dev/null | grep quarantine || true)" ] || fail "no quarantine flag"
echo "takes up $(du -sm "$PROGRAM" | cut -f1) MB"

echo "-- Update from the app --"
OLD="$(installed)"
publish 99.0.0
curl -sf --noproxy '*' "$URL/api/update/check" | tee "$WORK/check.json"; echo
grep -q '"behind":1,"latest":"99.0.0"' "$WORK/check.json" || fail "offers the new version"
curl -sf --noproxy '*' --max-time 90 -X POST "$URL/api/update/apply" | grep -q '"closing":true' || fail "downloads it"
wait_closed 30 || fail "closes"
wait_app 300 || fail "opens again"
[ "$(installed)" = 99.0.0 ] || fail "with the new version (found $(installed))"
ok "from $OLD to 99.0.0: it closes and opens again by itself"

echo "-- A version that does not start never replaces the one installed --"
publish 99.1.0 'raise RuntimeError("broken version")'
curl -sf --noproxy '*' --max-time 90 -X POST "$URL/api/update/apply" | grep -q '"closing":true' || fail "downloads it"
wait_closed 30 || fail "closes"
for _ in $(seq 60); do grep -q "broken version" "$PROGRAM/install.log" && break; sleep 1; done
sleep 2
shot 3-does-not-start
grep -q "broken version" "$PROGRAM/install.log" || fail "checks it"
[ "$(installed)" = 99.0.0 ] || fail "keeps the previous one"
pgrep -f "$LAUNCHER" >/dev/null || fail "and says so in its window"
pkill -f "$LAUNCHER"; sleep 1
open -n "$APP" --args --open                             # el botón «Abrir la versión que tengo»
wait_app 60 || fail "the previous one still opens"
ok "the previous one still works"

echo "-- Paste the line again, with the app open --"
bash < "$ROOT/bootstrap.sh" > "$WORK/bootstrap.log" 2>&1 &
again=$!
sleep 8
kill -0 "$again" 2>/dev/null || fail "waits until it closes"
stop_app="$(pgrep -f "^$PROGRAM/code/.venv/bin/python -m app.desktop")"
kill "$stop_app"
wait "$again" || fail "finishes"
wait_app 60 || fail "opens it"
[ "$(installed)" = 99.0.0 ] || fail "does not swap newer code for the older code in the .app"
codesign --verify --deep --strict "$APP" || fail "signature"
ok "it waits, swaps it, and does not go back to the old version"
stop_all
wait_closed 20 || fail "closes"

if [ -n "${CI:-}" ]; then
  echo "-- The first minute of use --"
  mkdir "$PROGRAM/code/scripts"
  cp "$ROOT/scripts/smoke_install.py" "$ROOT/scripts/youtube_canary.py" "$PROGRAM/code/scripts"
  (cd "$PROGRAM/code" && LINGUAMINER_DIR="$WORK/lm-data" .venv/bin/python scripts/smoke_install.py) \
    || fail "voice, transcription and YouTube"
  rm -rf "$PROGRAM/code/scripts"
fi

echo "-- Uninstall, as the guide says --"
rm -rf "$APP" "$PROGRAM"
ls "$HOME/Library/Application Support"
[ -f "$DATA/settings.json" ] && [ -f "$DATA/app.db" ] || fail "words and settings stay"
ok "words and settings stay"
echo "All good. Screenshots in $WORK/shots"
