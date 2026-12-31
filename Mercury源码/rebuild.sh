#!/bin/bash
# Rebuild from the checked-in sources and models on Apple Silicon with the local Python 3.12 environment.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .mercury
.venv/bin/python -m pip install -r requirements.txt -r Mercury源码/requirements-build.txt
PLAYWRIGHT_BROWSERS_PATH="$PWD/.browsers" .venv/bin/playwright install chromium
bash OCR源码/prepare.sh
bash OCR源码/languages.sh
ditto .ocr-build/tessdata .mercury/tessdata
bash Mercury源码/native.sh
bash Mercury源码/freeze.sh
bash Mercury源码/pack.sh
bash Mercury源码/build.sh
codesign --verify --deep --strict Mercury.app
ditto -c -k --keepParent --sequesterRsrc Mercury.app Mercury-macOS-arm64.zip
