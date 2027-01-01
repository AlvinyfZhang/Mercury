"""Collect installed notices from the same interpreter used to freeze the app."""
from pathlib import Path
import sys,shutil
from importlib import metadata
dest=Path(sys.argv[1]);dest.mkdir(parents=True,exist_ok=True)
packages='pymysql pyinstaller numpy pillow pypdfium2 reportlab scipy onnxruntime defusedxml beautifulsoup4 requests certifi charset-normalizer idna lxml urllib3 soupsieve playwright greenlet typing-extensions geonamescache fastapi uvicorn pydantic pydantic-core anyio starlette h11 click coloredlogs protobuf flatbuffers packaging humanfriendly annotated-types annotated-doc typing-inspection opentelemetry-api psutil PyYAML setuptools'
for package in packages.split():
    try:dist=metadata.distribution(package)
    except metadata.PackageNotFoundError:continue
    parts=[f'{package} {dist.version}']
    for f in dist.files or []:
        if f.name.lower().startswith(('license','notice','copying','authors','thirdpartynotices')) or '/licenses/' in str(f).lower():
            src=dist.locate_file(f)
            if src.is_file() and src.suffix not in ('.pyc','.so'):
                parts.extend([str(f),src.read_text(errors='replace')])
    (dest/(package+'.txt')).write_text('\n'.join(parts))
for f in [Path(sys.base_prefix)/'LICENSE',Path(sys.base_prefix)/'lib/python3.12/LICENSE.txt',Path(sys.base_prefix)/'Resources/English.lproj/License.rtf']:
    if f.is_file():shutil.copy2(f,dest/('Python-'+f.name));break
