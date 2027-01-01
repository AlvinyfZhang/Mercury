import pefile,sys,collections
from pathlib import Path
base=Path(sys.argv[1])
modules={p.name.lower():p for p in base.rglob('*') if p.suffix.lower() in ('.pyd','.dll','.exe')}
missing=collections.defaultdict(set)
for name,p in modules.items():
    pe=pefile.PE(str(p),fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
    for entry in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]):
        dep=entry.dll.decode().lower()
        if dep not in modules and not dep.startswith(('api-ms','ext-ms')):missing[dep].add(name)
    pe.close()
print(len(modules),'binaries')
for dep,files in sorted(missing.items()):print(dep,','.join(sorted(files)[:3]))
print('MS runtime files',[(x,str(y.relative_to(base))) for x,y in modules.items() if 'msvc' in x or 'vcrun' in x])
