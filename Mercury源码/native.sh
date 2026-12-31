#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p .mercury
swiftc -module-cache-path "$PWD/.mercury/Modules" -O -whole-module-optimization -import-objc-header Mercury源码/Scan.h Mercury源码/Languages.swift Mercury源码/Native.swift .ocr-build/tbuild/libtesseract.a .ocr-build/libs/lib/libleptonica.a -lc++ -o .mercury/NativeScan
