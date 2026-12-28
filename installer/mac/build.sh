#!/bin/bash
# Builds the Mac app. It needs a Mac with Apple silicon and Apple's tools;
# whoever installs the app needs none of this.
#   installer/mac/build.sh
# It leaves in dist/:
#   LinguaMiner-mac.zip         LinguaMiner.app, what bootstrap.sh downloads
#   LinguaMiner-src.tar.gz      only the code, what app/update.py downloads
#   SHA256SUMS                  their hashes, and the version
# SIGN_ID: the "Developer ID Application" certificate, if there is one some day.
# Without it the signature is local (ad hoc): complete, because with a broken one
# macOS says "damaged".
# For tests without internet: UV_BIN, an already installed uv; BUNDLE_ID, another
# name for macOS, which otherwise confuses it with the LinguaMiner already open.
set -euo pipefail
cd "$(dirname "$0")/../.."

# uv goes inside the app: pinned version and hash, like the libraries in uv.lock.
# To bump it: https://github.com/astral-sh/uv/releases
UV_VERSION="0.14.0"
UV_SHA256="9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1"

VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
echo "== LinguaMiner $VERSION =="

APP=build/mac/LinguaMiner.app
rm -rf build/mac
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" dist

# Only what is in git, and only what the app uses
git archive --format=tar HEAD app static extension assets/AppIcon.icns pyproject.toml \
  uv.lock LICENSE THIRD_PARTY_NOTICES.md README.md | gzip -n > dist/LinguaMiner-src.tar.gz
cp dist/LinguaMiner-src.tar.gz "$APP/Contents/Resources/src.tar.gz"
cp assets/AppIcon.icns "$APP/Contents/Resources/"

if [ -z "${UV_BIN:-}" ]; then
  TGZ="build/uv-$UV_VERSION.tar.gz"
  [ -f "$TGZ" ] || curl -fLsS -o "$TGZ" \
    "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz"
  GOT="$(shasum -a 256 "$TGZ" | cut -d' ' -f1)"
  [ "$GOT" = "$UV_SHA256" ] || { echo "unexpected uv: $GOT" >&2; exit 1; }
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

# From the inside out: first uv, then the whole app
SIGN=(codesign --force --sign "${SIGN_ID:--}")
[ -z "${SIGN_ID:-}" ] || SIGN+=(--options runtime --timestamp)
"${SIGN[@]}" "$APP/Contents/MacOS/uv"
"${SIGN[@]}" "$APP"
codesign --verify --deep --strict "$APP"

# Without macOS attributes: they would leave "._" files inside the zip
rm -f dist/LinguaMiner-mac.zip
ditto -c -k --norsrc --noextattr --noqtn --noacl --keepParent "$APP" dist/LinguaMiner-mac.zip
cd dist
{ echo "# LinguaMiner $VERSION"; shasum -a 256 LinguaMiner-mac.zip LinguaMiner-src.tar.gz; } > SHA256SUMS
cat SHA256SUMS
ls -l LinguaMiner-mac.zip LinguaMiner-src.tar.gz
