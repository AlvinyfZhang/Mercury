#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
swift -module-cache-path "$PWD/.ocr-build/Modules" OCR源码/Fixtures.swift
swiftc -O -module-cache-path "$PWD/.ocr-build/Modules" -import-objc-header OCR源码/bridge.h OCR源码/Engine.swift OCR源码/Tests.swift .ocr-build/tbuild/libtesseract.a .ocr-build/libs/lib/libleptonica.a -lc++ -o .ocr-build/tests
.ocr-build/tests
