#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .mercury
app='Mercury.app/Contents'
clang -O2 -c 网页助手源码/Gesture.c -o .mercury/gesture.o
swiftc -O -whole-module-optimization -module-cache-path "$PWD/.mercury/Modules" -import-objc-header 网页助手源码/Gesture.h Mercury源码/{Languages,State,Views,Import,main}.swift .mercury/gesture.o -framework Carbon -o .mercury/Mercury
mv .mercury/Mercury "$app/MacOS/Mercury"
.venv/bin/python Mercury源码/thirdparty.py
codesign --force --sign - Mercury.app
codesign --verify --strict Mercury.app
touch Mercury.app
