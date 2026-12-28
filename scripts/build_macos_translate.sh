#!/bin/sh
# Builds app/bin/macos-translate (Apple Silicon and Intel). It needs Xcode with
# the macOS 26 SDK or later; whoever uses the app doesn't need to build anything.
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
