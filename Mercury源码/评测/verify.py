from pathlib import Path
from collections import Counter
import hashlib,json,csv,re,unicodedata,sys
import pypdfium2 as pdf
base=Path(__file__).resolve().parents[2]/'条约数据'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def key(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
items={Path(r['本地文件']).name:r['SHA256'] for r in csv.DictReader((base/'附件清单.csv').open(encoding='utf-8-sig'))}
stats=Counter(); flags=Counter(); text_coverage=[]; rows=[]
for report in sorted((base/'附件/Mercury OCR').glob('*/质检.json')):
    r=json.loads(report.read_text())
    src=base/'附件'/r['source']
    assert items.pop(src.name)==sha(src)==r['sourceSHA256']
    stats['documents']+=1
    for filename,h in r['hashes'].items():assert sha(report.parent/filename)==h
    actual=(report.parent/'正文.txt').read_text().split('\f')
    stats['needsReview']+=int(not r['accepted'] and any(p['warnings'] for p in r['pages']))
    with pdf.PdfDocument(src) as a, pdf.PdfDocument(report.parent/'原版可检索.pdf') as b, pdf.PdfDocument(report.parent/'文字排版.pdf') as c:
        assert len(a)==len(b)==len(c)==len(r['pages'])==len(actual)
        for i,info in enumerate(r['pages']):
            stats['pages']+=1
            assert all(abs(x-y)<1 for d in (b,c) for x,y in zip(d[i].get_size(),a[i].get_size()))
            for typ,doc in [('facsimile',b),('layout',c)]:
                page=doc[i]
                img=page.render(scale=144/page.get_height())
                text=key(page.get_textpage().get_text_bounded())
                if not text:print('EMPTY',src.name,i+1,typ)
                stats[typ]+=bool(text)
            stats['nonempty']+=bool(key(actual[i]))
            stats['reviewPages']+=bool(info['warnings'])
            stats['corrected']+=bool(info['revised'])
            flags.update(info['warnings'])
            if info['warnings']:
                rows.append([src.name,i+1,' | '.join(info['warnings']),'; '.join(a['date']+' '+a['place'] for a in info['fields']),r['reference'].get('date',''),r['reference'].get('place','')])
with (base/'Mercury验收'/'首轮复核索引.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['文件名','页码','复核原因','日期与地点候选','网站签署时间','网站签署地点']);w.writerows(rows)
print(stats);print(flags);print('unmatched',len(items));assert not items
