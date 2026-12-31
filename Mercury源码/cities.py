"""Compile a local Chinese–Latin name index, derived from GeoNames via geonamescache."""
from pathlib import Path
import re,json,geonamescache
gc=geonamescache.GeonamesCache()
data={}
for city in sorted(gc.get_cities().values(), key=lambda c:c['population']):
    for a in city['alternatenames']:
        if re.fullmatch('[一-龥·]{2,14}',a):
            data[a]=city['name']
(Path(__file__).parent/'Models/cities.json').write_text(json.dumps(data,ensure_ascii=False))
print(len(data))
