"""Local vision and handwriting readers. All processing is local, with no model downloads."""
import json, os, re, struct, subprocess, sys, math
from pathlib import Path
import image_ops as cv
from scipy import ndimage
import numpy as np
from pdf_engine import Document
BASE=Path(__file__).resolve().parent
RES=Path(os.environ.get("MERCURY_RESOURCES", BASE))
NATIVE=Path(os.environ.get("MERCURY_SCAN",BASE.parent/'.mercury/NativeScan'))
DATA=Path(os.environ.get("MERCURY_TESS",BASE.parent/'.mercury/tessdata'))
SPECIAL={'ell','fas','aze','bos','hrv','isl','kir','mkd','mon','srp','srp_latn','tgk'}
def raster(page,edge=2380,gray=True):
    return page.raster(edge,gray)

class Native:
    def __init__(self,lang,retry=False):
        self.p=subprocess.Popen([str(NATIVE),lang,'1' if retry else '0',str(DATA)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def read(self,img):
        h,w=img.shape
        self.p.stdin.write(struct.pack('<II',w,h)+img.tobytes())
        self.p.stdin.flush()
        data=self.p.stdout.readline()
        if not data:raise ValueError('Native recognizer stopped')
        lines=json.loads(data)
        if lines is None:raise ValueError('Tesseract did not return a result')
        return lines
    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=4)
        except Exception:
            self.p.kill()
            self.p.wait()
        self.p.stdout.close()

class LocalLines:
    def __init__(self):
        import onnxruntime as ort
        opts=ort.SessionOptions()
        opts.log_severity_level=3
        opts.intra_op_num_threads=2
        opts.inter_op_num_threads=1
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.model=ort.InferenceSession(str(RES/'Models/inference.onnx'),opts,providers=['CPUExecutionProvider'])
        self.input=self.model.get_inputs()[0].name
        self.keys=json.loads((RES/'Models/vocab.json').read_text('utf8'))
    def predict(self,img):
        if img.size==0:return '',0
        width=max(12,min(1600,round(img.shape[1]*48/img.shape[0])))
        crop=cv.resize(img,(width,48))
        x=np.zeros((1,3,48,max(80,math.ceil(width/16)*16)),np.float32)
        x[0,:,:,:width]=crop/127.5-1.
        data=self.model.run(None,{self.input:x})[0][0]
        idx=np.argmax(data,axis=1)
        active=np.where((idx!=0)&(idx!=np.r_[-1,idx[:-1]]))[0]
        text=''.join(self.keys[idx[i]] for i in active)
        conf=float(np.mean(data[active,idx[active]])) if active.size else 0
        return text.strip(),round(conf,4)

def crop(img,box,pad=0.16):
    x,y,w,h=(box[k] for k in ('x','y','w','h'))
    d=pad*h
    return img[max(0,round(y-d)):round(y+h+d),max(0,round(x-d)):round(x+w+d)]

import datetime, statistics, unicodedata
from difflib import SequenceMatcher
from collections import Counter

CJK=r'[\u3400-\u9fff]'
MONTH=r'January|February|March|April|May|June|July|August|September|October|November|December'
DIGITS='〇零一二三四五六七八九十百两0-9oO○Ｏ'
LEGAL=re.compile(r'^第[\d零〇一二三四五六七八九十百千万]+[编章部分節节條条款项]')
STAMP=re.compile(r'年.{0,14}月.{0,10}[日目]|日[于在]|于.{0,16}签[署订定]|[在於].{0,10}签[订署]|done (at|in)|signed (at|in)|\bon \d{1,2}.{0,5}(?:'+MONTH+r')',re.I)
_FOLIO=re.compile(r'^(?:[—–―─\-－一~·•_]+\s*)?(?:第|page)?\s*(\d{1,4}|[ivxlcdm]{1,6})\s*(?:页|of\s*\d+|/\d+)?(?:\s*[—–―─\-－一~·•_]+)?$',re.I)
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def has_cn(s):return bool(re.search(CJK,s))
def bad(s):return bool(re.search('[�□\u0000-\u0008\ue000-\uf8ff]|锟斤拷|ï¿½|\\(cid:|[?？]{3,}|([^0-9.。…_\\s-])\\1{6,}',s))
def fmt(s):
    s=s.strip()
    if has_cn(s):
        s=re.sub(r'(?<=[\u3400-\u9fff〇])\s+(?=[\u3400-\u9fff〇])','',s)
        s=re.sub(r'(?<=[二一])(?:0|O|○|o)(?=[〇零一二三四五六七八九0]{2}年)','〇',s)
        s=re.sub(r'(日[于在][一-龥·]{2,10})、(?=签[署订])',r'\1',s)
        s=re.sub(r'(第[零〇一二三四五六七八九十百千\d]+条)(?=.{1,8}$)',r'\1　',s) if LEGAL.match(s) else s
    if re.search(MONTH,s,re.I):
        s=re.sub(r'(?i)('+MONTH+r')\s*([12][0-9oO] *[0-9] *[0-9])',lambda m:m[1]+' '+m[2].replace(' ','').replace('o','0').replace('O','0'),s)
        s=re.sub(r'(\d)[\s*+"“”\u2019]+(?=(?:'+MONTH+r'))',r'\1 ',s)
    return s

def script_issue(t,lang):
    letters=[c for c in t if c.isalpha()]
    if len(letters)<32 or lang=='auto':return False
    pattern={'chi_sim':CJK,'chi_tra':CJK,'ara':'[ء-ي]','fas':'[\u0600-\u06ff]','ell':'[\u0370-\u03ff]',
             'rus':'[\u0400-\u052f]','mon':'[\u0400-\u052f]','tgk':'[\u0400-\u052f]','kir':'[\u0400-\u052f]','mkd':'[\u0400-\u052f]'}
    if lang in ('jpn','kor','srp'):return False
    return 3*len(re.findall(pattern.get(lang,'[a-zA-ZÀ-ɏ]'),t))<len(letters)

def glyph_num(s):
    s=norm(s).translate(str.maketrans('〇零一二三四五六七八九两Oo○','001234567892000'))
    if '十' in s:
        a,b=s.split('十',1)
        return int(a or '1')*10+int(b or '0')
    return int(s)

def field(t):
    # Return explicit evidence, never substitute the record's metadata for the visible text.
    dt=place=''
    clean=norm(t)
    m=re.search(f'([{DIGITS}]{{4}})年([{DIGITS}]{{1,3}})月([{DIGITS}]{{1,3}})日',clean)
    if m:
        try:dt=datetime.date(*map(glyph_num,m.groups())).isoformat()
        except ValueError:pass
    else:
        m=re.search(r'(\d{1,2})(?:st|nd|rd|th)?\s*('+MONTH+r')\s*,?\s*(\d{4})',t,re.I)
        if m:
            try:dt=datetime.date(int(m[3]),MONTH.lower().split('|').index(m[2].lower())+1,int(m[1])).isoformat()
            except ValueError:pass
    loc=re.search(r'(?:日[在于於]|[签订署]于|于)([\u3400-\u9fff·]{1,14}?)(?=[、，。,.]|签署|签订|签定|订立|缔结|$)',clean)
    if loc:place=loc[1]
    if not place:
        m=re.search(r'(?:done|signed)(?: in (?:duplicate|triplicate))? (?:at|in) (.{2,40}?)\s*,?\s+on\b',t,re.I)
        if m:place=m[1].strip()
    return dt,place

def native_lines(p):
    return list(p.lines())

def groups(lines):
    bands=[]
    for b in sorted(lines,key=lambda b:b['y']+b['h']/2):
        y=b['y']+b['h']/2
        if bands:
            prev=bands[-1]
            last=prev[0]
            if abs(y-(last['y']+last['h']/2)) < .49*max(last['h'],b['h']):
                prev.append(b);continue
        bands.append([b])
    return [sorted(b,key=lambda l:l['x']) for b in bands]

def seals(img):
    # Contour circularity, foreground density and internal closed regions, including black imprints.
    h,w=img.shape
    scale=min(1,1200/max(h,w))
    small=cv.resize(img,None,fx=scale,fy=scale)
    mask=ndimage.binary_closing(small<150,structure=np.ones((3,3),bool))
    filled=ndimage.binary_fill_holes(mask)
    found=[]
    for x,y,ww,hh in cv.components(filled):
        if not (0.047*small.shape[1]<ww<.47*small.shape[1] and .77<ww/hh<1.26):continue
        area=filled[y:y+hh,x:x+ww].mean()
        if not .61<area<.89:continue
        density=np.mean(mask[y:y+hh,x:x+ww])
        if .08<density<.70:
            center=(x+ww/2)/scale,(y+hh/2)/scale
            if not any(math.dist(center,d[:2])<.035*w for d in found):
                found.append((*center,max(ww,hh)/scale/2))
    return found

def recover_rows(img,lines,model):
    # Horizontal ink bands find short lines skipped by a page-level detector.
    H,W=img.shape
    if len(lines)<4:return [],0
    typical=statistics.median(b['h'] for b in lines)
    mask=(img<145).astype('uint8')
    mask[:,mask.sum(axis=0)>H*.35]=0
    mask[:,:int(.065*W)]=0; mask[:,int(W*.935):]=0
    active=(mask.sum(axis=1)>max(4,int(W*.004))).astype('uint8')
    active=ndimage.grey_closing(active,size=max(2,int(typical*.12)))
    edges=np.diff(np.r_[0,active,0].astype(int))
    recovered=[];suspect=0
    for y,bot in zip(np.where(edges==1)[0],np.where(edges==-1)[0]):
        h=int(bot-y); mid=(bot+y)/2
        if not .4*typical<h<1.45*typical or any(abs(mid-(b['y']+b['h']*.5))<.61*max(h,b['h']) for b in lines):continue
        cols=np.where(mask[y:bot].sum(axis=0)>h*.09)[0]
        if len(cols)<h*.65 or len(cols)>W*.88:continue
        left,right=int(cols[0]),int(cols[-1])
        if right-left<.85*h or right-left>W*.91:continue
        r=dict(x=left,y=int(y),w=right-left+1,h=h)
        t,c=model.predict(crop(img,r,.18))
        if c>.86 and len(t)>=2 and has_cn(t):
            recovered.append(dict(**r,t=t,c=c,recovered=True))
        elif len(cols)>3*h:suspect+=1
        if len(recovered)>10:break
    return recovered,suspect

def classify(lines,H,W,stamps,notes,language):
    if not lines:return [],[]
    kept=[];drops=[]
    typical=statistics.median(l['h'] for l in lines)
    sign_y=None
    for band in groups(lines):
        label=' '.join(l['t'] for l in band)
        if re.search(r'For (?:the )?(?:Government|Republic)|on behalf of|代表|签字|签名|授权代表|全权代表',label,re.I) and len(norm(label))<70 and not STAMP.search(label):
            if len(band)>=2 or 'For ' in label or len(norm(label))<10:
                sign_y=min(l['y'] for l in band)
        if len(band)>=2 and len(norm(label))<=48 and (label.count('政府')>=2 or norm(label).count('代表')>=2):
            sign_y=band[0]['y']
        for b in band:
            t=norm(b['t'])
            x=b['x']+b['w']/2;y=b['y']+b['h']/2
            reason=None
            if _FOLIO.fullmatch(t) and ((y>H*.78 or y<H*.095) and b['w']<W*.22) and (len(band)==1 or y>H*.92):
                reason='folio'
            elif not STAMP.search(t) and not LEGAL.match(t):
                if any(math.hypot(x-sx,y-sy)<radius*.90 and b['w']<2.1*radius for sx,sy,radius in stamps):
                    reason='seal'
                elif sign_y is not None and y>sign_y+typical*2.35 and len(t)<20 and b['w']<W*.35 and not re.search('政府|代表|签字|签名|共和国|Republic|Government|Minister|年月|日期|[0-9]{4}年',t,re.I):
                    if b['h']>typical*1.48 or (b['c']<.65 and not has_cn(t)):
                        reason='signature'
                elif not t:reason='empty'
            if reason:
                drops.append(dict(type=reason,box=[round(b[k],1) for k in 'xywh']))
            else:kept.append(b)
    return kept,drops

def layout(lines,W,H,notes):
    bands=groups(lines)
    if not bands:return []
    result=[]
    bodyH=statistics.median(b['h'] for b in lines)
    for row,band in enumerate(bands):
        segments=[]
        for b in band:
            if segments:
                a=segments[-1]
                gap=b['x']-a['x']-a['w']
                if gap < .42*bodyH or (a['t'].strip()=='代' and b['t'].strip()=='表' and gap<2.6*bodyH):
                    if gap<-.6*min(a['w'],b['w']) and norm(a['t'])==norm(b['t']):continue
                    space='' if has_cn(a['t']+b['t']) else ' '
                    a['t']+=space+b['t']
                    if b.get('fieldCandidate'):a['fieldCandidate']=True
                    if b.get('alternative'):a['alternative']=b['alternative']
                    a['w']=max(a['w'],b['x']+b['w']-a['x'])
                    a['h']=max(a['y']+a['h'],b['y']+b['h'])-min(a['y'],b['y'])
                    a['y']=min(a['y'],b['y'])
                    a['c']=min(a['c'],b['c'])
                    continue
            segments.append(dict(b))
        for b in segments:
            b['t']=fmt(b['t'])
            center=(b['x']+.5*b['w'])/W
            cn=has_cn(b['t'])
            section=LEGAL.match(norm(b['t'])) and len(norm(b['t']))<=20 and abs(center-.5)<.16
            heading=bool(section or b.get('bold') or (row<4 and abs(center-.5)<.04 and b['h']>bodyH*1.12 and not re.search('[（，。、、,]|done in|signed at',b['t'],re.I)))
            b['role']='heading' if heading else ('column' if len(segments)>1 else 'body')
            b['row']=row
            for k,dim in zip('xywh',[W,H,W,H]):b[k]=round(float(b[k])/dim,6)
            b['c']=round(float(b['c']),4)
            if b['x']<-.01 or b['y']<-.01 or b['x']+b['w']>1.01 or b['y']+b['h']>1.01:notes.add('bounds')
            if cn and len(norm(b['t']))>=6:
                ratio=b['w']*W/(b['h']*H*len(norm(b['t'])))
                if ratio<.29 or ratio>1.65:notes.add('density')
            for prev in result[-15:]:
                x=max(0,min(b['x']+b['w'],prev['x']+prev['w'])-max(b['x'],prev['x']))
                y=max(0,min(b['y']+b['h'],prev['y']+prev['h'])-max(b['y'],prev['y']))
                if x*y>.22*min(b['w']*b['h'],prev['w']*prev['h']):notes.add('overlap')
            result.append(b)
    return result

def plain(lines):
    if not lines:return ''
    xs=[l['x'] for l in lines if l['role']=='body']
    left=min(xs or [l['x'] for l in lines])
    hh=statistics.median(b['h'] for b in lines)
    result=[]
    for b in lines:
        t=b['t']
        if result and prev['row']==b['row']:
            result[-1]+= ('　' if b['role']=='heading' or prev['role']=='heading' else '\t')+t
        else:
            if result and (b['role']=='heading' and prev['role']!='heading' or b['y']-prev['y']>2.1*hh):result.append('')
            if b['x']>left+.037 and b['role']=='body' and has_cn(t):t='　　'+t
            result.append(t)
        prev=b
    return '\n'.join(result)

def recover_signing_lines(lines,img,model,stamps,notes):
    """Re-read mixed baseline lines and text at a seal rim. Never use catalogue values."""
    H,W=img.shape
    heights=[b['h'] for b in lines if len(b['t'])>=12]
    typical=statistics.median(heights or [.022*H])
    for b in lines:
        x,y,w,h=[b[k] for k in 'xywh']
        if re.fullmatch(r'[在于於][一-龥·]{1,14}',norm(b['t'])):
            for sx,sy,r in stamps:
                if not (sy+.48*r < y+h/2 < sy+1.4*r and sx < x < sx+2*r):continue
                left=max(0,round(sx-1.45*r));right=min(W,round(x+w))
                center=y+h/2
                if any(a is not b and a['x']+a['w']>left and a['x']<right and abs(a['y']+a['h']/2-center)<h*.55 for a in lines):continue
                notes.add('field')
                candidates=[]
                for margin in (.7,.6,.45,.8):
                    stripe=img[max(0,round(center-margin*h)):round(center+margin*h),left:right]
                    text,score=model.predict(stripe)
                    value=fmt(text)
                    if score>.75 and field(value)[0] and norm(value).endswith(norm(b['t'])):
                        candidates.append((value,score))
                if candidates:
                    value,score=max(candidates,key=lambda v:v[1])
                    b.update(alternative=b['t'],t=value,c=score,fieldCandidate=True,x=left,w=right-left)
                break
        if not (w>.29*W and h>1.5*typical and b['c']<.87 and re.match(r'^(?:D\w{0,5}|Sign\w*)\s+i',b['t'],re.I)):continue
        # Detect whole printed phrases on distinct stripes. Preserve unresolved handwriting.
        detected=[]
        for start in (.19,.24,.30,.12):
            roi=img[round(y)+int(h*start):round(y)+int(.91*h),round(x):round(x+w)]
            text,score=model.predict(roi)
            text=fmt(re.sub(r'\b((?:19|20)\d) (\d)\b',r'\1\2',text))
            if score>=.72 and re.match(r'^(done in (dupli|tripli)cate|signed )',text,re.I):
                detected.append((text,score))
        if not detected:continue
        notes.add('field')
        valid=[v for v in detected if all(field(v[0]))]
        if valid:
            text,score=max(valid,key=lambda item:item[1])
        else:
            # A partial place name must not be expanded to a guessed city.
            text,score=max(detected,key=lambda item:(len(item[0]),item[1]))
            text=re.sub(r'\bin(?=[A-Z])','in ',text)
        if len(text)>len(b['t']):
            b.update(t=text,alternative=b['t'],fieldCandidate=True,c=score)

class Reader:
    def __init__(self,lang,attempt):
        self.lang=lang
        self.attempt=attempt
        self.scanners={}
        self.model=None
    def scan(self,img,lang=None):
        from portable_ocr import Detector,WinTesseract
        code=lang or self.lang
        if code in ('auto','chi_sim','chi_tra','jpn','eng'):
            if self.model is None:self.model=LocalLines()
            if not hasattr(self,'detector'):self.detector=Detector(RES)
            return self.detector.detect(img,self.model)
        code=code.removeprefix('tess:')
        if code not in self.scanners:
            if os.name=='nt':
                self.scanners[code]=WinTesseract(code,self.attempt%2==0,DATA)
            else:
                self.scanners[code]=Native('tess:'+code,self.attempt%2==0)
        return self.scanners[code].read(img)
    def close(self):
        for s in self.scanners.values():s.close()
    def read(self,p,index,last):
        raw=native_lines(p)
        base=' '.join(b['t'] for b in raw)
        notes=set(); fields=[]; drops=[]; stamps=[]
        large=p.large
        good=len(norm(base))>=12 and not bad(base) and not script_issue(base,self.lang)
        if self.attempt==1 and good and not large:
            method='PDF'
            W,H=p.rect.width,p.rect.height
            lines=raw
        else:
            method='PP-OCRv5' if self.lang in ('auto','chi_sim','chi_tra','jpn','eng') else 'Tesseract'
            img=raster(p,2380 if self.attempt==1 else (3120 if self.attempt%2==0 else 2700))
            H,W=img.shape
            from structure import scan_mask
            img,cutoff=scan_mask(img)
            if not cutoff and self.attempt>1:
                _, cutoff=scan_mask(raster(p,2380))
                if cutoff:
                    img=img.copy()
                    img[round(H*cutoff):]=255
            lines=self.scan(img)
            if large and good:notes.add('mixed')
            if bad(base):notes.add('encoding')
            if not lines and self.lang not in SPECIAL:
                fallback=self.lang if (DATA/(self.lang+'.traineddata')).exists() else 'chi_sim'
                lines=self.scan(img,'tess:'+fallback)
                method='Tesseract'
            stamps=seals(img)
            if last and lines and self.model is not None:
                recover_signing_lines(lines,img,self.model,stamps,notes)
            chinese=self.lang=='chi_sim' or (self.lang=='auto' and has_cn(''.join(b['t'] for b in lines)))
            if chinese:
                if self.model is None:self.model=LocalLines()
                method='PP-OCRv5'
                recovered,missing=recover_rows(img,lines,self.model)
                if recovered or missing:notes.add('coverage')
                lines+=recovered
                for b in lines:
                    if b.get('recovered') or b.get('fieldCandidate') or b['w']<.8*b['h']:continue
                    t=b['t']
                    # Large front-page headings can lose an interior glyph at high confidence.
                    # Require an independent second crop to agree and flag the result for review.
                    if index==0 and b['y']<H*.4 and b['h']>H*.022 and len(t)>=8:
                        tight,score=self.model.predict(crop(img,b,-.08))
                        if tight!=t and score>.90:
                            b['alternative']=tight
                            notes.add('disagree')
                            if len(tight)==len(t)+1 and any(tight[:i]+tight[i+1:]==t and has_cn(tight[i]) for i in range(1,len(t))):
                                extra,quality=self.model.predict(crop(img,b,-.12))
                                if extra==tight and quality>.90:
                                    b.update(t=tight,c=min(score,quality),alternative=t)
                                    continue
                    important=bool(STAMP.search(t) or ('年' in t and '月' in t))
                    if not important and b['c']>=.963 and not bad(t) and self.attempt==1:continue
                    alt,c=self.model.predict(crop(img,b))
                    if not alt:continue
                    if norm(alt)==norm(t):
                        b['c']=max(c,b['c']);continue
                    if not important and compare_crops(self.model,img,b,alt,c):
                        notes.add('consensus')
                        continue
                    ratio=SequenceMatcher(None,norm(t),norm(alt)).ratio()
                    if important or ratio<.85:
                        b['alternative']=alt
                        if important:
                            notes.add('field')
                        elif len(t)>4 and ratio<.72:notes.add('disagree')
                    if (c>=.90 and b['c']<.81 or c>=.78 and important and field(alt)[0] and not field(t)[0]) and len(alt)>=len(norm(t))*.7:
                        b['t']=alt;b['c']=c;b['alternative']=t
            if self.lang in ('eng','auto') and not chinese and last:
                lines=english_regions(lines,img,self.scan)
            if stamps:notes.add('seal')
            if self.lang in ('eng','auto') and not chinese:
                for b in lines:
                    if not re.search('done (in|at)|signed (at|in)|'+MONTH,b['t'],re.I):continue
                    if not re.search('done|signed|on [0-9]',b['t'],re.I):continue
                    if b.get('fieldCandidate'):continue
                    roi=crop(img,b,.17)
                    if not roi.size:continue
                    extra=self.scan(roi,'eng')
                    other=fmt(' '.join(a['t'] for a in sorted(extra,key=lambda a:a['x'])))
                    orig=fmt(b['t'])
                    if other and norm(other)!=norm(orig):
                        notes.add('field')
                        if not field(orig)[0] and field(other)[0] and len(other)>=.8*len(orig):
                            b['alternative']=orig;b['t']=other
                        else:b['alternative']=other
            # Never discard a usable text layer just because vision missed a figure.
            if good and self.attempt==1 and sum(len(norm(b['t'])) for b in lines)<len(norm(base))*.84:
                lines=raw;method='PDF';W,H=p.rect.width,p.rect.height;stamps=[];notes.add('mixed')
        kept,drops=classify(lines,H,W,stamps,notes,self.lang)
        if method!="PDF" and cutoff:drops.append(dict(type="footnote",box=[0,cutoff,1,1-cutoff]))
        boxes=layout(kept,W,H,notes)
        text=plain(boxes)
        for line in text.splitlines():
            if not STAMP.search(line):continue
            dt,place=field(line)
            if place or (dt and (last or re.search(r'[Dd]one|[Ss]igned|日[于在]',line))):
                fields.append(dict(date=dt,place=place,evidence=line.strip()))
                if method!='PDF' and (place or last):notes.add('field')
            elif last and ('月' in line or '签署' in line or '签订' in line):notes.add('field')
        if not text.strip():notes.add('empty')
        elif len(norm(text))<12:notes.add('sparse')
        if bad(text):notes.add('encoding')
        if script_issue(text,self.lang):notes.add('script')
        if len(norm(text))>12 and sum(ch.isalnum() for ch in text)<len(norm(text))*.52:notes.add('symbols')
        if any(b['c']<.46 and len(b['t'])>=3 for b in boxes):notes.add('low')
        if any(re.fullmatch('代|表',norm(b['t'])) for b in boxes):notes.add('split')
        if any(b['role']=='column' for b in boxes) and last:notes.add('columns')
        if len(boxes)>50 and len(set(b['row'] for b in boxes))<len(boxes)*.7:notes.add('table')
        return dict(page=index+1,method=method,boxes=boxes,warnings=sorted(notes),fields=fields,excluded=drops,
                    width=p.rect.width,height=p.rect.height,characters=len(text),revised=False)

def english_regions(lines,img,read):
    """Separate handwritten insertions above a printed baseline; re-read the stripe at several scales."""
    H,W=img.shape
    typical=statistics.median([b['h'] for b in lines if len(b['t'])>=10] or [H*.015])
    for b in lines:
        if not re.search(r'\b(?:done|signed)\s+(?:in|at)',b['t'],re.I):continue
        cy=b['y']+b['h']*.5
        neighbors=[v for v in lines if v is not b and abs(v['y']+v['h']/2-cy)<max(b['h'],typical)*1.2]
        if not neighbors or not re.search(r'(?:in|at)\s*$',b['t'],re.I):continue
        hand=[v for v in neighbors if v['h']>1.45*typical and v['x']>b['x']+b['w']*.7 and v['c']<.89]
        if not hand:continue
        y0=max(0,int(min(v['y'] for v in hand+[b])-.68*typical))
        y1=min(H,int(max(v['y']+v['h'] for v in hand+[b])+.62*typical))
        roi=img[y0:y1]
        alternatives=[]
        for scale in (1.,.8,1.23):
            rec=read(cv.resize(roi,None,fx=scale,fy=scale),'eng')
            alternatives.extend(v['t'] for v in rec)
        for v in hand:
            t=v['t']
            date=next((re.search(r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]{0,6}\.?\s*\d{1,2}[., ]+\s*(?:19|20)\d{2}\b',a,re.I) for a in alternatives if re.search(r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]{0,6}\.?\s*\d{1,2}[., ]+\s*(?:19|20)\d{2}\b',a,re.I)),None)
            places=[re.split(r'\bduplicate (?:in|at)\s+',s,flags=re.I)[-1].strip(' ,') for s in alternatives if re.search('duplicate (?:in|at) [A-Z]',s,re.I)]
            v['alternative']=' / '.join(dict.fromkeys([t]+places+([date[0]] if date else [])))[:220]
            v['fieldCandidate']=True
            v['y']=b['y'];v['h']=b['h']
            end=min([p['x'] for p in neighbors if p['x']>v['x']+typical and not re.search(r'\d+[., ]+\s*20\d{2}',p['t'])] or [v['x']+v['w']])
            v['x']=max(b['x']+b['w'],v['x'])
            v['w']=max(typical,end-v['x'])
            if date:
                for side in neighbors:
                    if side is not v and side['x']>v['x'] and side['x']<v['x']+W*.31 and re.search(r'\d+[., ]+\s*20\d{2}',side['t']):
                        v['alternative']+=' / '+side['t']
                        side['t']=''
                place=max(places,key=len,default=t.split(' ')[0])
                v['t']=place+' '+date[0]
                v['c']=.4
    return lines

def read_fields(boxes,last,ref,method):
    found=[];notes=set()
    text=plain(boxes)
    src=[s.strip() for s in text.splitlines() if s.strip()]
    for i,line in enumerate(src):
        if not STAMP.search(line) and not re.search(r'\b(done|signed)\b|[于於].{0,12}年.{0,10}月',line,re.I):continue
        snippet=line
        if has_cn(line):
            if re.search('年.{0,10}月',line) and not re.search('签署|签订|订立|缔结|日[于在].{1,12}$',line):
                snippet+=''.join(src[i+1:i+3])[:25]
            if re.search('日[于在].{0,12}签?$',line):
                rest=''.join(src[i+1:i+3])
                m=re.match(r'^([一-龥·]{0,7}(?:签署|签订|订立|订|署))',rest)
                if m:snippet+=m[1]
            if not re.search('日(?:订|签)?[在于於]|签[订署]于|日[，,]?于|日.{0,10}签[署订]',norm(snippet)):continue
            dt,loc=field(snippet)
            m=re.search(r'(?:日(?:订|签)?[于在於]|[签订署]于)([一-龥·]{1,16}?)(?=签订|签署|缔结|订立|[、，。,.;；]|$)',norm(snippet))
            if m:loc=m[1].rstrip('签')
            if len(loc)<2 or re.search(r'年|月|\d|[零一二三四五六七八九十〇]日|签订|签署',loc):loc=''
            if not loc and not dt:
                if last:notes.add('field')
                continue
        else:
            if not re.search(r'\b(done|signed)\b',line,re.I):continue
            if i+1<len(src):snippet+=' '+src[i+1][:85]
            snippet=re.sub(r'\bon this\s+', 'on ',snippet,flags=re.I)
            snippet=re.sub(r'(\d)(?:st|nd|th|rd|")?\s+(?:day\s+)?of\s+',r'\1 ',snippet,flags=re.I)
            dt,loc=field(snippet.replace('_',' '))
            m=re.search(r'\b(?:in|at)\s+(?!duplicate|triplicate)([A-Za-zÀ-ž.-]+(?: [A-Za-zÀ-ž.-]+){0,2})[, _]+on\b',snippet,re.I)
            if m:loc=m[1]
            if not dt:
                for pat in [r'\b('+MONTH+r'|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+(\d{1,2})[., ]+\s*(\d{4})',r'\b(\d{4})[./-](\d{1,2})[./-](\d{1,2})']:
                    m=re.search(pat,snippet,re.I)
                    if m:
                        try:
                            if m[1].isdigit():dt=datetime.date(*map(int,m.groups())).isoformat()
                            else:dt=datetime.date(int(m[3]),[k[:3].lower() for k in MONTH.split('|')].index(m[1][:3].lower())+1,int(m[2])).isoformat()
                        except ValueError:pass
                        if dt:break
            if 'duplicate' in loc or len(loc)>25:loc=''
            if not dt or not loc:notes.add('field')
        if any(f['date']==dt and f['place']==loc for f in found):continue
        if not dt and not loc:continue
        found.append(dict(date=dt,place=loc,evidence=snippet.strip()))
        if method!='PDF' and (loc or last):notes.add('field')
        if last and ((dt and ref.get('date') and dt!=ref['date']) or (has_cn(loc) and ref.get('place') and not loc.endswith(ref['place']))):
            notes.add('conflict')
    return found,notes

def refine(info,ref,last):
    boxes=info['boxes']
    marks=set(info['warnings'])-{'conflict','columns'}
    heights=[b['h'] for b in boxes if len(b['t'])>=6]
    hh=statistics.median(heights or [.02])
    if last and not info['revised']:
        for b in boxes:
            # A signature may merge into one oversized detection directly above a printed label.
            m=re.search(r'\b(For the Government of(?: the)?|On behalf of)\b',b['t'],re.I)
            if m and m.start()>0 and b['h']>1.7*hh and b['c']<.8:
                adjacent=next((a for a in boxes if a is not b and a['t'].lower().startswith(m[1].lower()) and abs(a['y']+a['h']-b['y']-b['h'])<1.3*hh),None)
                if adjacent:
                    info['excluded'].append({'type':'signature','box':[b[k] for k in 'xywh']})
                    b.update(t=b['t'][m.start():],h=adjacent['h'],y=adjacent['y'])
                    marks.add('columns')
    if any(b['role']=='column' for b in boxes) and last and any(b['role']=='column' and (b['c']<.7 or b['w']>.53 or b['h']>hh*1.8) for b in boxes):marks.add('columns')
    if last and not info['revised']:corroborate(boxes,ref,marks)
    fields,fieldmarks=read_fields(boxes,last,ref,info['method'])
    info['fields']=fields
    if any(b.get('fieldCandidate') for b in boxes):marks.add('field')
    info['warnings']=sorted(marks | fieldmarks)
    info['characters']=len(plain(boxes))

def corroborate(boxes,ref,marks):
    """Do not infer a date from metadata. Keep competing readings for human review."""
    city=ref.get('place','').strip()
    if not city or not ref.get('date'):return
    for b in boxes:
        if b.get('corroborated'):
            marks.add('reference')
            continue
        text=b['t']
        alt=b.get('alternative','')
        if not alt:continue
        if has_cn(text):
            dt,orig=field(text)
            if not dt or dt!=ref['date'] or orig.endswith(city) or len(city)<3:continue
            options=[field(t)[1] for t in [text,alt]]
            # A faint marker at the end of a line can turn part of a name into a separate fragment.
            if orig and len(orig)<len(city) and city.endswith(orig) and any(len(o)==len(city) and o[1:]==city[1:] for o in options):
                corrected=re.sub(r'(日[在于])'+re.escape(orig)+r'(?=签署|签订)',r'\1'+city,text)
                if corrected!=text:
                    b.update(t=corrected,alternative=text+' / '+alt,corroborated=True)
                    marks.add('reference')
        elif b.get('fieldCandidate'):
            # A candidate supported by an exact date, matching OCR prefix and local city index.
            lookup=json.loads((RES/'Models/cities.json').read_text('utf8'))
            names={v for k,v in lookup.items() if k==city or (len(k)>=4 and len(k)==len(city) and k[:-1]==city[:-1])}
            nexttxt=' '.join(x['t'] for x in boxes if x['row']==b['row'])
            found,_=read_fields([dict(b,t=nexttxt)],True,{},'PP-OCRv5')
            if not any(f['date']==ref['date'] for f in found):continue
            matches=[]
            for name in names:
                for word in re.findall(r'[A-Za-z]{4,}',text+' '+alt):
                    a=word.lower();c=name.lower()
                    if a[:3]==c[:3] and SequenceMatcher(None,a,c).ratio()>=.55:matches.append((word,name))
            options=sorted({m[1] for m in matches})
            if len(options)!=1:
                if options:
                    marks.add('reference')
                    b['alternative']+=' / '+' · '.join(options)
                continue
            for word,name in matches:
                if word in text:
                    suggestion=re.sub(r'\b'+re.escape(word)+r'\b\s*(?=(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec))',name+' on ',text,flags=re.I)
                    if suggestion!=text:
                        b.update(t=suggestion,alternative=text+' / '+alt,corroborated=True)
                        marks.add('reference')
                        break

def compare_crops(model,img,b,alternate,confidence):
    """Check a single Han glyph substitution on three crops, excluding numbers and signing fields."""
    text=b['t']
    if confidence<.988 or b['c']<.81 or len(text)<8 or len(text)!=len(alternate) or STAMP.search(text):
        return False
    differences=[(a,c) for a,c in zip(text,alternate) if a!=c]
    if len(differences)!=1:return False
    a,c=differences[0]
    if not (has_cn(a) and has_cn(c)) or any(x in '〇零一二三四五六七八九十百千万亿不得无须需能应否第年月日款条' for x in (a,c)):return False
    scores=[confidence]
    for pad in (.09,.23):
        txt,score=model.predict(crop(img,b,pad))
        if txt!=alternate or score<.985:return False
        scores.append(score)
    b.update(t=alternate,alternative=text,c=min(scores),consensus=True)
    return True
