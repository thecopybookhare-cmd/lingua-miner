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
[ ! -e "$2" ] || { echo "$2 ya existe: dame una carpeta nueva"; exit 1; }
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
  shot fallo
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
installed() { cat "$PROGRAM/code/.mac-app" 2>/dev/null || echo nada; }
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
  printf '#!/bin/bash\necho "%s $*" >> "%s/herramientas.log"\nexit 1\n' "$tool" "$WORK" > "$WORK/bin/$tool"
  chmod +x "$WORK/bin/$tool"
done
export PATH="$WORK/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/no-existe

echo "-- Lo que baja la línea --"
mkdir "$WORK/zip"
ditto -x -k "$WORK/www/LinguaMiner-mac.zip" "$WORK/zip"
codesign --verify --deep --strict "$WORK/zip/LinguaMiner.app" || fail "firma"
ok "la firma está completa después de comprimir y descomprimir"

echo "-- Sin internet: avisa, y no deja nada a medias --"
code=0
HOME="$WORK/sin-internet" HTTPS_PROXY=http://127.0.0.1:9 \
  "$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --install > "$WORK/shots/sin-internet.log" || code=$?
tail -2 "$WORK/shots/sin-internet.log"
[ "$code" = 20 ] || fail "código de salida 20 (dio $code)"
[ ! -e "$WORK/sin-internet/Library/Application Support/LinguaMinerProgram/code" ] || fail "no deja una app que no abre"
ok "código de salida 20, y nada a medias"
"$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --snapshot "$WORK/shots/ventana.png"
"$WORK/zip/LinguaMiner.app/Contents/MacOS/LinguaMiner" --snapshot "$WORK/shots/ventana-error.png" error

if [ -n "${SEED:-}" ]; then
  mkdir -p "$PROGRAM"
  cp -c -R "$SEED/uv-cache" "$SEED/python" "$PROGRAM/"
  export UV_OFFLINE=1 HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY=127.0.0.1,localhost
fi

echo "-- Instalar con la línea --"
mkdir -p "$DATA"
echo '{"anki_port": 65023}' > "$DATA/settings.json"        # nunca un Anki de verdad
start=$SECONDS
bash < "$ROOT/bootstrap.sh" | tee "$WORK/bootstrap.log" || fail "bootstrap.sh"
for n in $(seq 900); do
  health && break
  case "$n" in 5|15|40) shot "1-instalando-$n" ;; esac
  sleep 1
done
health || fail "la app se abre sola y responde"
ok "la app se abre sola y responde, a los $((SECONDS - start)) s"
for n in 1 2 3; do sleep 1; shot "2-abriendo-$n"; done
sleep 5
# cuánto está en blanco la ventana: de que arranca a que pide la página y los datos
for what in "starting LinguaMiner" "GET /style.css" "GET /api/setup-status"; do
  grep -m1 "$what" "$DATA/desktop.log" | cut -c1-110 || true
done
shot 2-la-app
ps -axo command= | grep "^$PROGRAM/code/.venv/bin/python -m app.desktop" >/dev/null || fail "con su propio Python"
grep -q "clean shutdown\|browser mode\|webview unavailable" "$DATA/desktop.log" && fail "en su propia ventana"
[ ! -e "$WORK/herramientas.log" ] || { cat "$WORK/herramientas.log"; fail "sin Git ni compilador"; }
ok "en su propia ventana, sin Git ni compilador"
[ ! -e "$PROGRAM/uv-cache" ] && [ ! -e "$PROGRAM/code.new" ] || fail "no deja restos"
[ -z "$(xattr -r "$APP" "$PROGRAM" 2>/dev/null | grep quarantine || true)" ] || fail "sin marca de cuarentena"
echo "ocupa $(du -sm "$PROGRAM" | cut -f1) MB"

echo "-- Actualizar desde la app --"
OLD="$(installed)"
publish 99.0.0
curl -sf --noproxy '*' "$URL/api/update/check" | tee "$WORK/check.json"; echo
grep -q '"behind":1,"latest":"99.0.0"' "$WORK/check.json" || fail "ofrece la versión nueva"
curl -sf --noproxy '*' --max-time 90 -X POST "$URL/api/update/apply" | grep -q '"closing":true' || fail "la baja"
wait_closed 30 || fail "se cierra"
wait_app 300 || fail "vuelve a abrirse"
[ "$(installed)" = 99.0.0 ] || fail "con la versión nueva (hay $(installed))"
ok "de $OLD a 99.0.0: se cierra y vuelve a abrirse sola"

echo "-- Una versión que no arranca no sustituye a la que hay --"
publish 99.1.0 'raise RuntimeError("version rota")'
curl -sf --noproxy '*' --max-time 90 -X POST "$URL/api/update/apply" | grep -q '"closing":true' || fail "la baja"
wait_closed 30 || fail "se cierra"
for _ in $(seq 60); do grep -q "version rota" "$PROGRAM/install.log" && break; sleep 1; done
sleep 2
shot 3-no-arranca
grep -q "version rota" "$PROGRAM/install.log" || fail "lo comprueba"
[ "$(installed)" = 99.0.0 ] || fail "conserva la anterior"
pgrep -f "$LAUNCHER" >/dev/null || fail "y lo dice en su ventana"
pkill -f "$LAUNCHER"; sleep 1
open -n "$APP" --args --open                             # el botón «Abrir la versión que tengo»
wait_app 60 || fail "la anterior sigue abriéndose"
ok "la anterior sigue funcionando"

echo "-- Pegar la línea otra vez, con la app abierta --"
bash < "$ROOT/bootstrap.sh" > "$WORK/bootstrap.log" 2>&1 &
again=$!
sleep 8
kill -0 "$again" 2>/dev/null || fail "espera a que se cierre"
stop_app="$(pgrep -f "^$PROGRAM/code/.venv/bin/python -m app.desktop")"
kill "$stop_app"
wait "$again" || fail "termina"
wait_app 60 || fail "la abre"
[ "$(installed)" = 99.0.0 ] || fail "no cambia código nuevo por el de la .app, más viejo"
codesign --verify --deep --strict "$APP" || fail "firma"
ok "espera, la cambia, y no vuelve a la versión vieja"
stop_all
wait_closed 20 || fail "se cierra"

if [ -n "${CI:-}" ]; then
  echo "-- El primer minuto de uso --"
  mkdir "$PROGRAM/code/scripts"
  cp "$ROOT/scripts/smoke_install.py" "$ROOT/scripts/youtube_canary.py" "$PROGRAM/code/scripts"
  (cd "$PROGRAM/code" && LINGUAMINER_DIR="$WORK/lm-data" .venv/bin/python scripts/smoke_install.py) \
    || fail "voz, transcripción y YouTube"
  rm -rf "$PROGRAM/code/scripts"
fi

echo "-- Desinstalar, como dice la guía --"
rm -rf "$APP" "$PROGRAM"
ls "$HOME/Library/Application Support"
[ -f "$DATA/settings.json" ] && [ -f "$DATA/app.db" ] || fail "las palabras y los ajustes se quedan"
ok "las palabras y los ajustes se quedan"
echo "Todo bien. Capturas en $WORK/shots"
