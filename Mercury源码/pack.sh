#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app='Mercury.app/Contents'
dest="$app/Resources"
mkdir -p "$app/MacOS" "$dest" .mercury/Mercury.iconset
cp Mercury源码/Info.plist "$app"
for n in 16 32 128 256 512; do
  for k in 1 2; do
    suffix=""
    if [ "$k" = 2 ]; then suffix="@2x"; fi
    sips -z $((n*k)) $((n*k)) Mercury源码/Mercury.png --out ".mercury/Mercury.iconset/icon_${n}x${n}${suffix}.png" >/dev/null
  done
done
iconutil -c icns .mercury/Mercury.iconset -o "$dest/Mercury.icns"
cp .mercury/NativeScan treaty.json "$dest/"
cp .ocr-build/tesseract-5.5.2/LICENSE "$dest/Apache-2.0.txt"
cp .ocr-build/leptonica-1.85.0/leptonica-license.txt OCR源码/NOTICE.txt "$dest/"
ditto .mercury/tessdata "$dest/tessdata"
ditto Mercury源码/Models "$dest/Models"
ditto .mercury/dist/MercuryCore "$dest/Core"
for browser in .browsers/chromium-* .browsers/chromium_headless_shell-* .browsers/ffmpeg-*; do
  ditto "$browser" "$dest/browsers/$(basename "$browser")"
done
