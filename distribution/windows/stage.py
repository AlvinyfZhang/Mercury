"""Stage x64 CPython, runtime wheels and assets. No user workspace or database binaries."""
import shutil,sys,zipfile,re,hashlib
from pathlib import Path
from PIL import Image
root=Path(__file__).resolve().parents[2]
b=Path(sys.argv[1]).resolve()
out=b/'win/runtime'
out.mkdir(parents=True,exist_ok=True)
lib=out/'Lib/site-packages'
lib.mkdir(parents=True,exist_ok=True)
def unpack(z,dest,wheel=False):
    with zipfile.ZipFile(z) as archive:
        for member in archive.infolist():
            n=member.filename
            if member.is_dir() or '/tests/' in n or '/test/' in n or '__pycache__' in n:continue
            if Path(n).name.lower() in ('interactive_ui_tests.exe','setup.exe','elevated_tracing_service.exe','d3dcompiler_47.dll','dxcompiler.dll','dxil.dll','elevation_service.exe'):continue
            if wheel:
                n=re.sub(r'^.*?\.data/(?:purelib|platlib)/','',n)
                if '.data/' in n:continue
            f=(dest/n).resolve()
            assert f.is_relative_to(dest)
            f.parent.mkdir(exist_ok=True,parents=True)
            with archive.open(member) as src,f.open('wb') as dst:shutil.copyfileobj(src,dst)
if '--app-only' not in sys.argv:
    unpack(b/'tmp/py.zip',out)
    unpack(b/'tmp/chromium-Win_x64.zip',out)
    wheels=[]
    for z in sorted((b/'win/wheels').glob('*.whl')):
        if z.name.startswith(('pymupdf-','opencv_','numpy-2.4','cffi-','cryptography-','pycparser-')):continue
        unpack(z,lib,True)
        wheels.append(hashlib.sha256(z.read_bytes()).hexdigest()+'  '+z.name)
    (out/'wheel-sha256.txt').write_text('\n'.join(wheels)+'\n')
    shutil.copytree(b/'tessdata',out/'tessdata',dirs_exist_ok=True)
    shutil.copytree(root/'Mercury源码/Models',out/'Models',dirs_exist_ok=True)
    Image.open(root/'Mercury源码/Mercury.png').convert('RGBA').save(out/'Mercury.ico',sizes=[(x,x) for x in (16,24,32,48,64,128,256)])
(out/'python312._pth').write_text('python312.zip\n.\nLib/site-packages\napp\nMercuryAPI\nimport site\n')
for arch in ('x86_64','aarch64'):
    import pefile
    binary=b/f'win/Mercury-{arch}.exe'
    pe=pefile.PE(str(binary))
    pe.OPTIONAL_HEADER.Subsystem=2
    pe.OPTIONAL_HEADER.CheckSum=pe.generate_checksum()
    data=pe.write()
    pe.close()
    binary.write_bytes(data)
for name in ('app','MercuryAPI'):(out/name).mkdir(exist_ok=True)
for n in 'config.json index.html reader.css reader.js server.py'.split():shutil.copy2(root/'MercuryAPI'/n,out/'MercuryAPI')
for n in 'auto_config auto_ocr browser_reader data_reader public_crawler web_advice web_rules'.split():shutil.copy2(root/(n+'.py'),out/'app')
for n in 'credentials mysql_local core document image_ops import_plan pdf_engine portable_ocr publication recognize structure'.split():shutil.copy2(root/'Mercury源码'/(n+'.py'),out/'app')
shutil.copy2(root/'treaty.json',out)
for n in 'preflight.py desktop.py gestures.py desktop.html desktop.js desktop.css'.split():
    if (Path(__file__).parent/n).is_file():shutil.copy2(Path(__file__).parent/n,out)
shutil.copy2(b/'tmp/makensis/3.13/share/nsis/COPYING',out/'NSIS-Notice.txt')
shutil.copy2(b/'mac/armnative/.ocr-build/tesseract-5.5.2/LICENSE',out/'Tesseract-Apache-2.0.txt')
shutil.copy2(b/'mac/armnative/.ocr-build/leptonica-1.85.0/leptonica-license.txt',out/'leptonica-license.txt')
for n in ['DEPENDENCIES.md']:
    if (root/n).exists():shutil.copy2(root/n,out)
assert not any(p.name.lower() in {'pymupdf','mysql.exe','mysqld.exe','my.ini','connection.json','app.cnf','db.sock'} for p in out.rglob('*'))
