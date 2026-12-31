from pathlib import Path
from rapidfuzz.distance import Levenshtein
import json,re,unicodedata
here=Path(__file__).resolve().parent
base=here.parents[1]/'条约数据/附件'
def norm(t):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def results(folder):
    data={}
    for fp in (base/folder).glob('*/质检.json'):
        r=json.loads(fp.read_text())
        data[r['source'].rsplit('_',1)[1][:8]]=(fp.parent/'正文.txt').read_text().split('\f')
    return data
old,new=results('OCR结果'),results('Mercury OCR')
scores=[]
for section in (base.parent/'Mercury验收'/'人工对照.txt').read_text().strip().split('\n---\n'):
    key,text=section.split('\n',1)
    part,page=key.split()
    text=norm(text)
    values=[norm(r[part][int(page)-1]) for r in (old,new)]
    a,b=[Levenshtein.distance(text,t) for t in values]
    scores.append((part,page,len(text),a,b))
    print(part,page,len(text),a,b)
    if b:print('diff',[(op.tag,text[op.src_pos:op.src_pos+1],values[1][op.dest_pos:op.dest_pos+1]) for op in Levenshtein.editops(text,values[1])][:30])
for subset in [scores[:5],scores[5:9],scores[9:],scores]:
    n,a,b=[sum(q[i] for q in subset) for i in [2,3,4]]
    print(len(subset),n,a,b,round(a/n*100,3),round(b/n*100,3),round(a/b,2) if b else 'n/a')
