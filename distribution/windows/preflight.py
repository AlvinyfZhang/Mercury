"""Run from the installer so missing module and model failures are visible."""
import os,sys
from pathlib import Path
here=Path(__file__).resolve().parent
os.environ.update(MERCURY_RESOURCES=str(here),MERCURY_TESS=str(here/'tessdata'))
import onnxruntime, tesserocr, pypdfium2, reportlab, scipy.ndimage, fastapi, uvicorn, pymysql
import playwright.sync_api, document, import_plan, public_crawler, server, desktop
from portable_ocr import Detector
document.LocalLines()
Detector(here)
assert (here/'chrome-win/chrome.exe').is_file()
assert (here/'Lib/site-packages/playwright/driver/node.exe').is_file()
assert (here/'tessdata/eng.traineddata').is_file()
