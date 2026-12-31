#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .mercury
export PLAYWRIGHT_BROWSERS_PATH="$PWD/.browsers"
.venv/bin/python -m PyInstaller --noconfirm --onedir --console --name MercuryCore --workpath .mercury/freeze --distpath .mercury/dist --specpath .mercury --paths "$PWD" --paths "$PWD/Mercury源码" --exclude-module tkinter --exclude-module sympy --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --exclude-module torch --exclude-module IPython --exclude-module onnx --exclude-module tensorflow --exclude-module pytest --exclude-module sklearn --exclude-module jupyter --exclude-module cmake --exclude-module qtpy --exclude-module PIL --exclude-module onnxruntime.transformers --exclude-module onnxruntime.tools --exclude-module playwright.async_api --hidden-import playwright.sync_api --collect-submodules defusedxml --collect-binaries onnxruntime Mercury源码/core.py
