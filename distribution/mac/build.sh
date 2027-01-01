#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
work=${MERCURY_BUILD:-"$PWD/.build"}
target=${1:?pass arm64 or x86_64}
case "$target" in
    arm64) name=arm; libs="$work/mac/armnative/.ocr-build"; sub=tbuild;py="$PWD/.venv/bin/python" ;;
    x86_64) name=x64; libs="$work/mac/.ocr-build"; sub=tintel;py="$work/intel/bin/python" ;;
    *) exit 2;;
esac
py=${PYTHON_FOR_BUILD:-$py}
out="$work/dist-$target"
app="$out/Mercury.app"
res="$app/Contents/Resources"
mkdir -p "$res" "$app/Contents/MacOS" "$out/Modules" "$work/release"
export PATH="$work/wrappers:$PATH"
arch -"$target" "$py" -m PyInstaller --noconfirm --onedir --console --target-arch "$target" --name MercuryCore --workpath "$out/work" --distpath "$out/bin" --specpath "$out" --paths "$PWD" --paths "$PWD/Mercury源码" --paths "$PWD/MercuryAPI" --collect-binaries onnxruntime --collect-data reportlab --collect-data pypdfium2_raw --exclude-module pymupdf --exclude-module cv2 --exclude-module fitz --exclude-module matplotlib --exclude-module sympy --exclude-module pandas --exclude-module tkinter --exclude-module onnxruntime.transformers --exclude-module onnxruntime.tools --exclude-module torch --exclude-module playwright.async_api --exclude-module pytest --exclude-module IPython --exclude-module PyQt5 --exclude-module fontTools --hidden-import uvicorn.logging --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl --hidden-import uvicorn.lifespan.on --hidden-import playwright.sync_api Mercury源码/core.py
ditto "$out/bin/MercuryCore" "$res/Core"
ditto "$work/mac/$name/chrome-mac/Chromium.app" "$res/Chromium.app"
cp Mercury源码/Info.plist "$app/Contents/"
cp treaty.json "$res/"
ditto Mercury源码/Models "$res/Models"
ditto "$work/tessdata" "$res/tessdata"
mkdir -p "$res/MercuryAPI"
cp MercuryAPI/{config.json,index.html,reader.css,reader.js} "$res/MercuryAPI/"
cp "$libs/tesseract-5.5.2/LICENSE" "$res/Apache-2.0.txt"
cp "$libs/leptonica-1.85.0/leptonica-license.txt" "$res/"
cp "$work/Mercury.icns" DEPENDENCIES.md "$res/"
arch -"$target" "$py" distribution/notices.py "$res/ThirdParty"
export MACOSX_DEPLOYMENT_TARGET=14.0
swiftc -target "$target-apple-macos14.0" -module-cache-path "$out/Modules" -O -whole-module-optimization -import-objc-header Mercury源码/Scan.h Mercury源码/Languages.swift Mercury源码/Native.swift "$libs/$sub/libtesseract.a" "$libs/libs/lib/libleptonica.a" -lc++ -o "$res/NativeScan"
clang -arch "$target" -O2 -c 网页助手源码/Gesture.c -o "$out/gesture.o"
swiftc -target "$target-apple-macos14.0" -module-cache-path "$out/Modules" -O -whole-module-optimization -import-objc-header 网页助手源码/Gesture.h Mercury源码/{Languages,State,Views,Import,main}.swift "$out/gesture.o" -framework Carbon -o "$app/Contents/MacOS/Mercury"
codesign --force --sign - "$res/NativeScan"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent --sequesterRsrc "$app" "$work/release/Mercury-macOS-$target.zip"
