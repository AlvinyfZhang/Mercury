#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p .ocr-build/tessdata
cd .ocr-build/tessdata
for lang in ell fas aze aze_cyrl bos hrv isl kir mkd mon srp srp_latn tgk ara chi_sim eng fra rus spa por dan nld nor jpn kor chi_tra deu ita; do
 if [ ! -s "$lang.traineddata" ]; then
  curl --retry 3 --max-time 90 -fsSL "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/$lang.traineddata" -o "$lang.tmp"
  mv "$lang.tmp" "$lang.traineddata"
 fi
done
