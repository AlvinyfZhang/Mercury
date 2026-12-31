#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
app='网页采集助手.app/Contents'
mkdir -p .web-build "$app/MacOS" "$app/Resources"
icons=.web-build/WebCollector.iconset
mkdir -p "$icons"
for size in 16 32 128 256 512; do
    for scale in 1 2; do
        suffix=""
        if [ "$scale" = 2 ]; then suffix="@2x"; fi
        pixels=$((size*scale))
        sips -z "$pixels" "$pixels" "网页助手源码/图标/网页采集助手.png" \
          --out "$icons/icon_${size}x${size}${suffix}.png" >/dev/null
    done
done
iconutil -c icns "$icons" -o .web-build/WebCollector.icns
clang -mmacosx-version-min=14.0 -O2 -c 网页助手源码/Gesture.c -o .web-build/g.o
swiftc -target arm64-apple-macos14.0 -O -module-cache-path "$PWD/.web-build/Modules" -import-objc-header 网页助手源码/Gesture.h 网页助手源码/main.swift .web-build/g.o -framework Carbon -o .web-build/WebCollector
mv .web-build/WebCollector "$app/MacOS/WebCollector"
cp .web-build/WebCollector.icns "$app/Resources/"
cp 网页助手源码/Info.plist "$app/"
codesign --force --sign - "网页采集助手.app"
codesign --verify --strict "网页采集助手.app"
touch "网页采集助手.app"
