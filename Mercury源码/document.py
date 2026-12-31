"""Versioned per-PDF results. Each write stays in an isolated staging directory."""
from recognize import *
import tempfile, shutil, hashlib, fcntl, time, uuid, html
from contextlib import contextmanager
from urllib.parse import urlsplit

import structure
VERSION=4
NAMES=['正文.txt','原版可检索.pdf','文字排版.pdf','版面.html','质检.json']
def hash_file(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def destination(path):
    key=unicodedata.normalize('NFC',path.name)
    return path.parent/'Mercury OCR'/(key[:-4][:32]+'-'+hashlib.sha256(key.encode()).hexdigest()[:16])

def meta_for(path,source_hash):
    source=path.parent.parent/'详情.json'
    if path.parent.name!='附件' or not source.is_file() or source.stat().st_size>120000000:return {}
    try:
        for row in json.loads(source.read_text(encoding='utf8')):
            if any(f.get('sha256')==source_hash for f in row['attachments']):
                fields=row['fields']
                return {'date':fields.get('我国签署时间','').replace('.','-'),'place':fields.get('签署地点',''),'url':row.get('url','')}
    except (ValueError,KeyError,OSError,TypeError):pass
    return {}

def validate(dest,src,token=None):
    if dest.is_symlink() or dest.parent.is_symlink():raise ValueError('Symlinks not allowed')
    paths=[dest/n for n in NAMES]
    if not dest.exists():
        if token:raise ValueError('Previous job missing')
        return None
    if any(not p.is_file() or p.is_symlink() for p in paths):
        raise ValueError('Incomplete output. Move the existing result folder before retrying.')
    r=json.loads(paths[-1].read_text('utf8'))
    if r['sourceSHA256']!=src or (token and r['run']!=token):raise ValueError('PDF or review version has changed')
    if any(r['hashes'].get(p.name)!=hash_file(p) for p in paths[:-1]):
        raise ValueError('Local edits detected. Move the result folder before retrying.')
    return r

def html_output(rep):
    esc=html.escape
    out=['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mercury</title><style>body{background:#d9e1df;margin:0}svg{display:block;width:min(100%,960px);margin:18px auto;background:white}text{font-family:"Songti SC","Times New Roman",serif;white-space:pre;fill:#171d20}text.heading{font-weight:bold}@media print{body{background:white}svg{width:100%;margin:0;break-after:page}}</style>']
    for p in rep['pages']:
        w=1000;h=1000*p['height']/p['width']
        out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {h:.3f}" role="document">')
        for grid in p.get('grid',[]):
            for cell in grid['cells']:
                x,y,x2,y2=cell['rect']
                out.append(f'<rect x="{x*w}" y="{y*h}" width="{(x2-x)*w}" height="{(y2-y)*h}" fill="none" stroke="currentColor" stroke-width="1"/>')
        for b in p['boxes']:
            x,y,ww,hh=b['x']*w,b['y']*h,b['w']*w,b['h']*h
            size=min(hh*.87,ww/max(1,len(b['t']))*(1.18 if has_cn(b['t']) else 2.55))
            out.append(f'<text x="{x:.3f}" y="{y+hh*.8:.3f}" class="{b["role"]}" font-size="{size:.3f}" textLength="{ww:.3f}" lengthAdjust="spacingAndGlyphs">{esc(b["t"])}</text>')
        out.append('</svg>')
    return ''.join(out)

def same_view(original,target):
    def thumb(p):
        img=raster(p,700)
        return cv.resize(img,(380,520),interpolation=cv.INTER_AREA)
    return round(float(cv.absdiff(thumb(original),thumb(target)).mean()),4)

CJK_FONT=fitz.Font("cjk")
CJK_BYTES=CJK_FONT.buffer

def lettering(target,info,hidden):
    w,h=target.rect.width,target.rect.height
    notes=set()
    hh=statistics.median([b['h'] for b in info['boxes']] or [0.02])*h
    font_added=False
    for b in info['boxes']:
        x,y=b['x']*w,b['y']*h
        width,height=b['w']*w,b['h']*h
        t=b['t']
        if not t or not t.strip():continue
        if width<=0 or height<=0:notes.add('bounds');continue
        is_cn=has_cn(t) or bool(re.search('[ぁ-ヿ가-힣]',t))
        bold=b['role']=='heading'
        style='MercuryCJK' if is_cn else ('tibo' if bold else 'tiro')
        if is_cn and not font_added:
            target.insert_font(fontname=style,fontbuffer=CJK_BYTES)
            font_added=True
        # MuPDF's built-in horizontal CJK Type0 font has an em-width per glyph.
        size=max(.5,min(height*.84,hh*(1.22 if bold else .9),width/max(len(t),1)*(1.12 if is_cn else 2.65)))
        origin=fitz.Point(x,y+height*.5+size*.33)
        if not is_cn and any(ord(c)>255 for c in t):
            writer=fitz.TextWriter(target.rect)
            font=fitz.Font('helv')
            box,last=writer.append(origin,t,font=font,fontsize=size,right_to_left=False)
            scale=width/max(0.1,last.x-x)
            writer.write_text(target,morph=(origin,fitz.Matrix(scale,1)),render_mode=3 if hidden else 0)
        else:
            tw=CJK_FONT.text_length(t,fontsize=size) if is_cn else fitz.get_text_length(t,fontname=style,fontsize=size)
            scale=width/max(.1,tw)
            if scale<.42 or scale>2.15:notes.add('density')
            if scale>1.2 and len(t)<=5 and is_cn:
                # Letterspacing in a centered legal heading or a split signatory label.
                for j,ch in enumerate(t):
                    target.insert_text((x+width*j/len(t)+(width/len(t)-size)/2,origin.y),ch,fontname=style,fontsize=size,render_mode=3 if hidden else 0)
                continue
            target.insert_text(origin,t,fontname=style,fontsize=size,morph=(origin,fitz.Matrix(scale,1)),
                   render_mode=3 if hidden else (2 if bold and is_cn else 0),border_width=.02,
                   color=(0,0,0),fill=(0,0,0))
    return notes

def layout_check(p,info):
    # Compare extracted positions, not just the amount of text on the page.
    observed=native_lines(p)
    w,h=p.rect.width,p.rect.height
    errors=[]
    for i,b in enumerate(info['boxes']):
        x=(b['x']+.5*b['w'])*w;y=(b['y']+.5*b['h'])*h
        if not any(l['x']-.015*w<=x<=l['x']+l['w']+.015*w and abs(l['y']+l['h']/2-y)<max(.007*h,b['h']*.64*h) for l in observed):
            errors.append(i)
    return errors

def export(doc,report,folder):
    facsimile=fitz.open();clean=fitz.open()
    for i,info in enumerate(report['pages']):
        src=doc[i]; w,h=src.rect.width,src.rect.height
        page=facsimile.new_page(width=w,height=h)
        rebuilt=clean.new_page(width=w,height=h)
        notes=set(info['warnings'])-{'visual','offset','roundtrip'}
        native=info['method']=='PDF' and not info['excluded'] and not info['revised']
        if native or (not src.get_text('text').strip() and src.rotation==0 and src.first_annot is None):
            if src.get_contents():page.show_pdf_page(page.rect,doc,i)
        else:
            # Flatten only pages whose old text layer must be suppressed or replaced.
            pix=src.get_pixmap(matrix=fitz.Matrix(2600/max(w,h),2600/max(w,h)),alpha=False)
            page.insert_image(page.rect,stream=pix.tobytes('jpeg',jpg_quality=96),keep_proportion=False)
        if not native:notes.update(lettering(page,info,True))
        for grid in info.get('grid',[]):
            for cell in grid['cells']:
                x,y,x2,y2=cell['rect']
                rebuilt.draw_rect(fitz.Rect(x*w,y*h,x2*w,y2*h),color=(0,0,0),width=max(.4,w/1200))
        notes.update(lettering(rebuilt,info,False))
        info['visualMAE']=same_view(src,page)
        if info['visualMAE']>3.0:notes.add('visual')
        info['offsetLines']=layout_check(rebuilt,info)
        if info['offsetLines']:notes.add('offset')
        expected=norm(plain(info['boxes']))
        got=norm(rebuilt.get_text())
        if expected and abs(len(got)-len(expected))>max(2,.02*len(expected)):notes.add('roundtrip')
        info['warnings']=sorted(notes)
    for output,name in ((facsimile,NAMES[1]),(clean,NAMES[2])):
        output.subset_fonts()
        output.save(str(folder/name),garbage=3,deflate=True)
        output.close()
    (folder/NAMES[0]).write_text('\n\f\n'.join(structure.text(info['blocks']) for info in report['pages']),encoding='utf8')
    (folder/NAMES[3]).write_text(html_output(report),encoding='utf8')
    report['hashes']={name:hash_file(folder/name) for name in NAMES[:-1]}
    (folder/NAMES[-1]).write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf8')

def language(path):
    labels={'中文本':'chi_sim','英文本':'eng','法文本':'fra','西文本':'spa','俄文本':'rus','葡文本':'por',
       '丹麦文本':'dan','荷文本':'nld','挪文本':'nor','希文本':'ell','波斯文本':'fas','波什尼亚克文本':'bos',
       '克罗地亚文本':'hrv','冰岛文本':'isl','吉文本':'kir','马其顿文本':'mkd','蒙文本':'mon',
       '塞尔维亚文本':'srp','塔文本':'tgk','阿文本':'aze' if '阿塞拜疆' in path.name else 'ara'}
    parts=path.stem.split('_')
    return labels.get(parts[-2],'auto') if len(parts)>1 else 'auto'

def atomic_json(out,r):
    fd,name=tempfile.mkstemp(dir=out.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(r,f,ensure_ascii=False,indent=1)
        os.replace(name,out)
    finally:Path(name).unlink(missing_ok=True)

def process(path,lang='auto',action='read',token=None,change=None,notify=lambda *a:None):
    path=Path(path).resolve(strict=True)
    if path.suffix.lower()!='.pdf':raise ValueError('Only PDF files are accepted.')
    dest=destination(path)
    with path.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        started=time.time()
        if action not in ('read','accept','retry','edit') or action!='read' and not token:raise ValueError('Approval required')
        fingerprint=hash_file(path)
        old=validate(dest,fingerprint,token)
        if old and action=='read' and old.get('version')==VERSION:return dest
        if action=='accept':
            old['accepted']=True
            atomic_json(dest/NAMES[-1],old)
            return dest
        doc=fitz.open(path)
        if doc.needs_pass or not doc.page_count:raise ValueError('Encrypted or empty PDF')
        lang=language(path) if lang=='auto' else lang
        if not re.fullmatch(r'[a-z_]{2,12}',lang):raise ValueError('Unknown language')
        attempt=1
        if action=='retry':
            attempt=old['attempt']+1
            for name in NAMES:(dest/name).unlink()
        if old and action=='read':
            r=old
            r['run']=str(uuid.uuid4())
        elif action=='edit':
            r=old
            info=r['pages'][change['page']-1]
            boxes=info['boxes']
            modified=[]
            for item in change['lines']:
                b=dict(boxes[item['index']]) if item['index']>=0 else dict(role='body',c=1.)
                if not item['t'].strip():continue
                b['t']=item['t'].replace('\n',' ').replace('\f',' ')
                for k in 'xywh':b[k]=float(item[k])
                if not(0<=b['x']<1 and 0<=b['y']<1 and 0<b['w']<=1.005-b['x'] and 0<b['h']<=1.005-b['y']):raise ValueError('Coordinates outside page')
                b['role']=item.get('role','body') if item.get('role') in ('body','column','heading') else 'body'
                b.pop('alternative',None)
                modified.append(b)
            if not modified:raise ValueError('Page cannot be empty')
            info['boxes']=[]
            notes={'edited'}
            for j,group in enumerate(groups(modified)):
                for b in group:
                    b['row']=j;info['boxes'].append(b)
            info['revised']=True
            info['fields']=[]
            txt=plain(info['boxes'])
            info['characters']=len(txt)
            for line in txt.splitlines():
                dt,place=field(line)
                if dt or place:info['fields'].append(dict(date=dt,place=place,evidence=line))
            if bad(txt):notes.add('encoding')
            info['warnings']=sorted(notes)
            r['accepted']=False;r['run']=str(uuid.uuid4())
        else:
            r=dict(version=VERSION,run=str(uuid.uuid4()),attempt=attempt,source=path.name,sourceSHA256=fingerprint,
                   language=lang,accepted=False,reference=meta_for(path,fingerprint),pages=[])
            reader=Reader(lang,attempt)
            try:
                for i in range(len(doc)):
                    notify(i+1,len(doc))
                    info=reader.read(doc[i],i,i+1==len(doc))
                    ref=r['reference']
                    if ref and i+1==len(doc) and any((f['date'] and ref['date'] and ref['date']!=f['date']) or
                        (has_cn(f['place']) and ref['place'] and f['place']!=ref['place']) for f in info['fields']):
                        info['warnings'].append('conflict')
                    r['pages'].append(info)
            finally:reader.close()
        dest.parent.mkdir(parents=True,exist_ok=True)
        r['version']=VERSION
        for idx,pg in enumerate(r['pages']):
            if not pg.get('revised'):refine(pg,r['reference'],idx==len(r['pages'])-1)
            structure.annotate(pg,doc[idx])
            if any(x['type']=='footnote' for x in pg['excluded']):
                pg['fields'],extra=read_fields(pg['boxes'],idx==len(r['pages'])-1,r['reference'],pg['method'])
                pg['warnings']=sorted(set(pg['warnings'])|extra)

        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.writing-') as folder:
            tmp=Path(folder)
            export(doc,r,tmp)
            r['seconds']=round(time.time()-started,2)
            r['created']=datetime.datetime.now().astimezone().isoformat()
            atomic_json(tmp/NAMES[-1],r)
            if hash_file(path)!=fingerprint:raise ValueError('Original changed during processing')
            if dest.is_symlink() or dest.parent.is_symlink():raise ValueError('Unsafe output')
            if action=='edit':validate(dest,fingerprint,token)
            dest.mkdir(exist_ok=True)
            for name in NAMES:os.replace(tmp/name,dest/name)
        doc.close()
        return dest
