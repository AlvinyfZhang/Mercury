#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
mkdir -p .ocr-build
cd .ocr-build
export PREFIX="$PWD/libs"
if [ ! -d leptonica-1.85.0 ]; then
 curl -fsSL --retry 3 'https://codeload.github.com/DanBloomberg/leptonica/tar.gz/refs/tags/1.85.0' -o lept.tar.gz
 tar xzf lept.tar.gz
fi
if [ ! -d tesseract-5.5.2 ]; then
 curl -fsSL --retry 3 'https://codeload.github.com/tesseract-ocr/tesseract/tar.gz/refs/tags/5.5.2' -o tess.tar.gz
 tar xzf tess.tar.gz
fi
common=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" -DBUILD_SHARED_LIBS=OFF -DCMAKE_OSX_DEPLOYMENT_TARGET=14.0)
cmake -S leptonica-1.85.0 -B lbuild "${common[@]}" -DENABLE_PNG=OFF -DENABLE_JPEG=OFF -DENABLE_TIFF=OFF -DENABLE_GIF=OFF -DENABLE_WEBP=OFF -DENABLE_OPENJPEG=OFF -DENABLE_ZLIB=OFF
cmake --build lbuild --target install -j 7
cmake -S tesseract-5.5.2 -B tbuild "${common[@]}" -DCMAKE_PREFIX_PATH="$PREFIX" -DDISABLE_CURL=ON -DDISABLE_ARCHIVE=ON -DDISABLE_TIFF=ON -DGRAPHICS_DISABLED=ON -DBUILD_TRAINING_TOOLS=OFF -DDISABLED_LEGACY_ENGINE=OFF -DENABLE_NATIVE=OFF
cmake --build tbuild --target libtesseract -j 7
