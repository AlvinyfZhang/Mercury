#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
app="纸页 OCR.app/Contents"
swift -module-cache-path "$PWD/.ocr-build/Modules" OCR源码/Icon.swift
iconutil -c icns .ocr-build/Paper.iconset -o .ocr-build/Paper.icns
mkdir -p "$app/MacOS" "$app/Resources"
swiftc -target arm64-apple-macos14.0 -O -whole-module-optimization -module-cache-path "$PWD/.ocr-build/Modules" -import-objc-header OCR源码/bridge.h OCR源码/Engine.swift OCR源码/Desk.swift OCR源码/main.swift .ocr-build/tbuild/libtesseract.a .ocr-build/libs/lib/libleptonica.a -lc++ -o .ocr-build/PaperOCR
cp .ocr-build/PaperOCR "$app/MacOS/"
cp OCR源码/Info.plist "$app/"
cp -R .ocr-build/tessdata "$app/Resources/"
cp .ocr-build/tesseract-5.5.2/LICENSE "$app/Resources/Apache-2.0.txt"
cp .ocr-build/leptonica-1.85.0/leptonica-license.txt "$app/Resources/"
cp OCR源码/NOTICE.txt "$app/Resources/"
if [ -f .ocr-build/Paper.icns ]; then cp .ocr-build/Paper.icns "$app/Resources/"; fi
codesign --force --sign - "纸页 OCR.app"
codesign --verify --strict "纸页 OCR.app"
