#!/bin/sh
# Compila app/bin/macos-translate (Apple Silicon e Intel). Hace falta Xcode con
# el SDK de macOS 26 o posterior; quien usa la app no necesita compilar nada.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for arch in arm64 x86_64; do
  xcrun --sdk macosx swiftc -parse-as-library -Osize -target "$arch-apple-macos26.0" \
    scripts/macos_translate.swift -o "$tmp/$arch"
  strip -x "$tmp/$arch"
done
mkdir -p app/bin
lipo -create "$tmp/arm64" "$tmp/x86_64" -output app/bin/macos-translate
codesign --force --sign - app/bin/macos-translate
ls -l app/bin/macos-translate
