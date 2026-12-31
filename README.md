# Mercury

macOS desktop application for public web collection, local PDF OCR, layout-aware review and approved MySQL imports.

## Components

- SwiftUI desktop app and native Vision / Tesseract scanner in Mercury源码
- Python collection, OCR, schema proposals and import pipeline
- MercuryAPI read-only FastAPI reader with HTML table rendering
- Local PP-OCR model and vocabulary in Mercury源码/Models, with attribution in NOTICE.txt

## Build

Apple Silicon macOS 14 or newer, Python 3.12, Xcode command-line tools and internet access are required. Create a virtual environment with python3.12 -m venv .venv. Run bash Mercury源码/rebuild.sh from this directory to build Mercury.app. The build downloads Chromium, Tesseract and Leptonica dependencies. Review third-party licenses in the generated application resources.

## Database

MySQL Community Server is a separate dependency. The adapter in Mercury源码/mysql_local.py expects a local server under .mercury-mysql with private client configuration files. Configure your own instance before importing. See MercuryAPI/接入指南.md for API integration. The read-only API binds to 127.0.0.1:8765 by default. Install MercuryAPI/requirements.txt and run MercuryAPI/启动网页接口.command to start it.

## Workflow

Analyze a public HTTPS page, confirm collection scope and start collection. PDFs enter the OCR queue. After processing, review proposed fields, attachment inclusion and cleaning rules. Preview and explicitly confirm the MySQL import. Structured body_json preserves paragraphs and table spans for custom frontend rendering.

Downloaded documents, database data, credentials, virtual environments and local application bundles are excluded. Configure authentication and HTTPS before making the API publicly accessible.
