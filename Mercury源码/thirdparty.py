from pathlib import Path
import importlib.metadata as md
dest=Path("Mercury.app/Contents/Resources/ThirdParty")
dest.mkdir(parents=True,exist_ok=True)
for lib in ("pymysql","pyinstaller","pypdfium2","reportlab","pillow","scipy","numpy","onnxruntime","defusedxml","beautifulsoup4","requests","certifi","charset-normalizer","idna","lxml","urllib3","soupsieve","playwright","greenlet","typing-extensions","geonamescache"):
    dist=md.distribution(lib)
    items=[f for f in dist.files if ".dist-info/" in str(f) and f.name.lower().startswith(("license","notice","copying","authors"))]
    with (dest/(lib+".txt")).open("w") as out:
        print(lib,dist.version,dist.metadata.get("Home-page",""),file=out)
        for file in items:
            print(dist.locate_file(file).read_text(errors="replace"),file=out)
