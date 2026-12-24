#!/bin/bash
# Compila la app de Mac. Necesita un Mac con Apple silicon y las herramientas de
# Apple; quien instala la app no necesita nada de esto.
#   installer/mac/build.sh
# Deja en dist/:
#   LinguaMiner-mac.zip         LinguaMiner.app, lo que baja bootstrap.sh
#   LinguaMiner-src.tar.gz      solo el código, lo que baja app/update.py
#   SHA256SUMS                  sus huellas, y la versión
# SIGN_ID: el certificado «Developer ID Application», si algún día lo hay. Sin él
# la firma es local (ad hoc): completa, porque con una rota macOS dice «dañada».
# Para pruebas sin internet: UV_BIN, un uv ya instalado; BUNDLE_ID, otro nombre
# para macOS, que si no la confunde con la LinguaMiner que ya esté abierta.
set -euo pipefail
cd "$(dirname "$0")/../.."

# uv va dentro de la app: versión y huella fijadas, como las librerías en
# uv.lock. Para subirlo: https://github.com/astral-sh/uv/releases
UV_VERSION="0.14.0"
UV_SHA256="9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1"

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
echo "== LinguaMiner $VERSION =="

APP=build/mac/LinguaMiner.app
rm -rf build/mac
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" dist

# Solo lo que está en git, y solo lo que la app usa
git archive --format=tar HEAD app static extension assets/AppIcon.icns pyproject.toml \
  uv.lock LICENSE THIRD_PARTY_NOTICES.md README.md | gzip -n > dist/LinguaMiner-src.tar.gz
cp dist/LinguaMiner-src.tar.gz "$APP/Contents/Resources/src.tar.gz"
cp assets/AppIcon.icns "$APP/Contents/Resources/"

if [ -z "${UV_BIN:-}" ]; then
  TGZ="build/uv-$UV_VERSION.tar.gz"
  [ -f "$TGZ" ] || curl -fLsS -o "$TGZ" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz"
  GOT="$(shasum -a 256 "$TGZ" | cut -d' ' -f1)"
  [ "$GOT" = "$UV_SHA256" ] || { echo "uv no es el esperado: $GOT" >&2; exit 1; }
  tar xzf "$TGZ" -C build/mac
  UV_BIN=build/mac/uv-aarch64-apple-darwin/uv
fi
install -m 755 "$UV_BIN" "$APP/Contents/MacOS/uv"

xcrun swiftc -swift-version 5 -O -target arm64-apple-macos14.0 \
  installer/mac/launcher.swift -o "$APP/Contents/MacOS/LinguaMiner"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
 "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>LinguaMiner</string>
  <key>CFBundleDisplayName</key><string>LinguaMiner</string>
  <key>CFBundleIdentifier</key><string>${BUNDLE_ID:-app.linguaminer.desktop}</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>LinguaMiner</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.education</string>
  <key>NSHighResolutionCapable</key><true/>
  <!-- como en make-app.sh: la interfaz se sirve desde http://127.0.0.1 -->
  <key>NSAppTransportSecurity</key>
  <dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST

# De dentro afuera: primero uv, luego la app entera
SIGN=(codesign --force --sign "${SIGN_ID:--}")
[ -z "${SIGN_ID:-}" ] || SIGN+=(--options runtime --timestamp)
"${SIGN[@]}" "$APP/Contents/MacOS/uv"
"${SIGN[@]}" "$APP"
codesign --verify --deep --strict "$APP"

# Sin atributos de macOS: dejarían archivos «._» dentro del zip
rm -f dist/LinguaMiner-mac.zip
ditto -c -k --norsrc --noextattr --noqtn --noacl --keepParent "$APP" dist/LinguaMiner-mac.zip
cd dist
{ echo "# LinguaMiner $VERSION"; shasum -a 256 LinguaMiner-mac.zip LinguaMiner-src.tar.gz; } > SHA256SUMS
cat SHA256SUMS
ls -l LinguaMiner-mac.zip LinguaMiner-src.tar.gz
