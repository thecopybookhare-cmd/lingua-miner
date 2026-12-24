#!/bin/bash
# LinguaMiner — ONE-command install (macOS / Linux). Usage:
#   curl -LsSf https://raw.githubusercontent.com/thecopybookhare-cmd/lingua-miner/main/bootstrap.sh | bash
#
# On a Mac it downloads LinguaMiner.app from the latest version, checks its hash,
# puts it in ~/Applications and opens it: the app itself downloads what it is
# missing, with its window. No Git, no Apple tools and no administrator
# permissions needed. If the latest version doesn't bring the Mac app, it does
# what it does on Linux: clones the repo and runs install.sh.
set -euo pipefail

REPO="${LINGUAMINER_REPO:-https://github.com/thecopybookhare-cmd/lingua-miner.git}"
DEST="${LINGUAMINER_HOME:-$HOME/LinguaMiner}"
RELEASE="${LINGUAMINER_RELEASE:-https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download}"
APP="$HOME/Applications/LinguaMiner.app"
MARK="$HOME/Library/Application Support/LinguaMinerProgram/code/.mac-app"
IDIOMA=es        # the usual one on Linux; on a Mac, the system's
TMP=""

# say "español" "català" "english"
say() {
  case "$IDIOMA" in ca) printf '%s\n' "$2" ;; en) printf '%s\n' "$3" ;; *) printf '%s\n' "$1" ;; esac
}
die() { echo >&2; say "$@" >&2; exit 1; }

# The Mac's first language that we have; if there is none, English.
mac_language() {
  local l
  IDIOMA=en
  for l in $(defaults read -g AppleLanguages 2>/dev/null | tr -d '(),"'); do
    case "$l" in es|es-*|ca|ca-*|en|en-*) IDIOMA="${l%%-*}"; return ;; esac
  done
}

# Before downloading anything: onnxruntime, needed to transcribe, doesn't exist
# for Intel or for macOS 13. A Terminal with Rosetta says x86_64 on an M1.
check_mac() {
  local macos
  if [ "$(uname -m)" != arm64 ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
    die "LinguaMiner necesita un Mac con chip de Apple (M1 o posterior), y este es Intel. No se ha instalado nada." \
        "LinguaMiner necessita un Mac amb xip d'Apple (M1 o posterior), i aquest és Intel. No s'ha instal·lat res." \
        "LinguaMiner needs a Mac with Apple silicon (M1 or later), and this one is Intel. Nothing was installed."
  fi
  macos="$(sw_vers -productVersion)"
  if [ "${macos%%.*}" -lt 14 ]; then
    die "LinguaMiner necesita macOS 14 o posterior, y este Mac tiene macOS $macos. Actualízalo en Ajustes del Sistema → General → Actualización de software, y pega la línea otra vez. No se ha instalado nada." \
        "LinguaMiner necessita macOS 14 o posterior, i aquest Mac té macOS $macos. Actualitza'l a Configuració del Sistema → General → Actualització de programari, i torna a enganxar la línia. No s'ha instal·lat res." \
        "LinguaMiner needs macOS 14 or later, and this Mac has macOS $macos. Update it in System Settings → General → Software Update, then paste the line again. Nothing was installed."
  fi
}

# fetch FILE [curl options]: downloads it to $TMP. 1 if the version doesn't bring
# it; any other failure is the connection's or GitHub's, and it stops.
fetch() {
  local name="$1" code
  shift
  code="$(curl -LS --proto-redir =https --connect-timeout 20 --retry 3 "$@" \
    -o "$TMP/$name" -w '%{http_code}' "$RELEASE/$name")" || code="000"
  case "$code" in
    200) return 0 ;;
    404) return 1 ;;
  esac
  die "No se pudo descargar LinguaMiner (código $code). Comprueba la conexión a internet y pega la línea otra vez." \
      "No s'ha pogut baixar LinguaMiner (codi $code). Comprova la connexió a internet i torna a enganxar la línia." \
      "LinguaMiner couldn't be downloaded (code $code). Check your internet connection and paste the line again."
}

app_is_open() {
  curl -sf --noproxy '*' --max-time 3 -o /dev/null "http://127.0.0.1:${LINGUAMINER_PORT:-8977}/api/health"
}

# Downloads the app and checks its hash. 1 if the latest version doesn't bring it.
download_mac_app() {
  local want got
  fetch SHA256SUMS -s || return 1
  want="$(awk '$2 == "LinguaMiner-mac.zip" { print $1 }' "$TMP/SHA256SUMS")"
  [ -n "$want" ] || return 1
  say "Descargando LinguaMiner…" "Baixant LinguaMiner…" "Downloading LinguaMiner…"
  fetch LinguaMiner-mac.zip --progress-bar || return 1

  got="$(shasum -a 256 "$TMP/LinguaMiner-mac.zip" | cut -d' ' -f1)"
  if [ "$got" != "$want" ]; then
    die "La descarga llegó dañada y no se ha instalado nada. Pega la línea otra vez." \
        "La baixada ha arribat malmesa i no s'ha instal·lat res. Torna a enganxar la línia." \
        "The download arrived damaged, so nothing was installed. Paste the line again."
  fi
}

place_mac_app() {
  ditto -x -k "$TMP/LinguaMiner-mac.zip" "$TMP/nueva"
  if app_is_open; then
    say "LinguaMiner está abierta. Ciérrala y esto sigue solo…" \
        "LinguaMiner és oberta. Tanca-la i això continua sol…" \
        "LinguaMiner is open. Quit it and this continues by itself…"
    while app_is_open; do sleep 1; done
  fi
  mkdir -p "$HOME/Applications"
  if ! { rm -rf "$APP" && mv "$TMP/nueva/LinguaMiner.app" "$APP"; }; then
    die "No se pudo poner la app en $APP. Si ya está ahí, llévala a la papelera y pega la línea otra vez." \
        "No s'ha pogut posar l'app a $APP. Si ja hi és, porta-la a la paperera i torna a enganxar la línia." \
        "The app couldn't be placed in $APP. If it is already there, move it to the Trash and paste the line again."
  fi
  open "$APP"
  echo
  say "Listo. LinguaMiner se está abriendo: su ventana dice cómo va, y ya puedes cerrar la Terminal." \
      "Fet. LinguaMiner s'està obrint: la seva finestra diu com va, i ja pots tancar el Terminal." \
      "Done. LinguaMiner is opening: its window shows the progress, and you can close Terminal."
  say "Para abrirla otro día: ⌘ Espacio, escribe LinguaMiner y pulsa Intro." \
      "Per obrir-la un altre dia: ⌘ Espai, escriu LinguaMiner i prem Retorn." \
      "To open it another day: ⌘ Space, type LinguaMiner and press Enter."
  if [ -d "$DEST/.git" ]; then
    say "Usa las mismas palabras y tarjetas que la copia de $DEST, que ya no hace falta." \
        "Fa servir les mateixes paraules i targetes que la còpia de $DEST, que ja no cal." \
        "It uses the same words and cards as the copy in $DEST, which is no longer needed."
  fi
}

install_with_git() {
  say "== LinguaMiner — instalación de un comando ==" \
      "== LinguaMiner — instal·lació d'una ordre ==" \
      "== LinguaMiner — one-command install =="
  if ! command -v git >/dev/null 2>&1; then
    say "Necesitas 'git'. macOS: se instala con 'xcode-select --install'. Linux: 'sudo apt install git'." \
        "Necessites 'git'. macOS: s'instal·la amb 'xcode-select --install'. Linux: 'sudo apt install git'." \
        "You need 'git'. macOS: install it with 'xcode-select --install'. Linux: 'sudo apt install git'." >&2
    exit 1
  fi

  if [ -d "$DEST/.git" ]; then
    say "-- Actualizando copia en $DEST --" "-- Actualitzant la còpia a $DEST --" "-- Updating the copy in $DEST --"
    git -C "$DEST" pull --ff-only || say "(no pude actualizar; sigo con lo que hay)" \
      "(no s'ha pogut actualitzar; continuo amb el que hi ha)" "(couldn't update; continuing with what is there)"
  else
    say "-- Clonando en $DEST --" "-- Clonant a $DEST --" "-- Cloning into $DEST --"
    git clone --depth 1 "$REPO" "$DEST"
  fi

  cd "$DEST"
  exec ./install.sh
}

# Everything in functions and the call at the end: if the download of this file
# is cut off, bash doesn't run half an installer.
main() {
  if [ "$(uname)" = Darwin ]; then
    mac_language
    check_mac
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    if download_mac_app; then
      place_mac_app
      exit 0
    fi
    rm -rf "$TMP"
    if [ -f "$MARK" ]; then
      die "Ya tienes LinguaMiner, y la app de la última versión todavía se está preparando. Prueba en unos minutos." \
          "Ja tens LinguaMiner, i l'app de l'última versió encara s'està preparant. Prova-ho d'aquí a uns minuts." \
          "You already have LinguaMiner, and the app for the latest version is still being prepared. Try again in a few minutes."
    fi
    # `git` is on every Mac, but on those without Apple's tools it only serves to ask
    # for them to be installed.
    if ! xcode-select -p >/dev/null 2>&1; then
      say "macOS te va a pedir instalar las «herramientas de línea de comandos»: acepta y, cuando termine, pega la línea otra vez." \
          "macOS et demanarà instal·lar les «eines de línia d'ordres»: accepta-ho i, quan acabi, torna a enganxar la línia." \
          "macOS will ask to install the \"command line developer tools\": accept and, when it finishes, paste the line again."
    fi
  fi
  install_with_git
}
main
