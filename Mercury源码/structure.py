"""Style-free publication blocks. Coordinates are only used to reconstruct logical reading order."""
import re,statistics,collections
def compact(s):return re.sub(r'\s+','',s)
def vector(p):
    W,H=p.rect.width,p.rect.height
    if p.rotation:return [],[]
    horizontals=[];verticals=[]
    for path in p.get_drawings():
        for item in path['items']:
            if item[0]=='l':
                x,y=item[1];X,Y=item[2]
            elif item[0]=='re':
                x,y,X,Y=item[1]
            else:continue
            if abs(y-Y)<2 and abs(x-X)>W*.04:horizontals.append((min(x,X)/W,y/H,max(x,X)/W))
            if abs(x-X)<2 and abs(y-Y)>H*.018:verticals.append((x/W,min(y,Y)/H,max(y,Y)/H))
    return horizontals,verticals

def raster_rules(img):
    import cv2 as cv,numpy as np
    h,w=img.shape
    k=min(1.,1250/h)
    pix=cv.resize(img,None,fx=k,fy=k,interpolation=cv.INTER_AREA)
    h,w=pix.shape
    ink=(pix<165).astype('uint8')
    out=[]
    for vert in (False,True):
        kernel=(max(18,h//45),1) if vert else (1,max(30,w//14))
        strokes=cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones(kernel,'uint8'))
        contours,_=cv.findContours(strokes,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        lines=[]
        for c in contours:
            x,y,dx,dy=cv.boundingRect(c)
            if vert and dx<=8:lines.append(((x+dx/2)/w,y/h,(y+dy)/h))
            if not vert and dy<=8:lines.append((x/w,(y+dy/2)/h,(x+dx)/w))
        out.append(lines)
    return out

def split_note(hs,vs):
    options=[y for x,y,end in hs if .62<y<.955 and .055<x<.34 and .12<end-x<.52 and not any(x-.007<u<end+.007 and top-.006<=y<=bot+.006 for u,top,bot in vs)]
    return max(options,default=None)

def scan_mask(img):
    hs,vs=raster_rules(img)
    y=split_note(hs,vs)
    import numpy as np, cv2 as cv
    h,w=img.shape
    if not y:
        # Hairlines can disappear when a scan is downscaled. Detect them before resizing.
        lines=cv.morphologyEx((img<224).astype('uint8'),cv.MORPH_OPEN,np.ones((1,max(20,w//9)),'uint8'))
        segs=[]
        for contour in cv.findContours(lines,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
            x,top,dx,dy=cv.boundingRect(contour)
            if dy<.004*h:segs.append((x/w,top/h,(x+dx)/w))
        y=split_note(segs,vs)
    if not y:return img,None
    tail=img[round(y*h):]
    # Confirm small marginal lines, not a signature underline or a full body paragraph.
    def heights(area):
        v=(np.sum(area[:,int(w*.1):int(w*.90)]<145,axis=1)>w*.008).astype('uint8')
        e=np.diff(np.r_[0,v,0].astype(int))
        return [b-a for a,b in zip(np.where(e==1)[0],np.where(e==-1)[0]) if h*.004<b-a<h*.05]
    foot=heights(tail);body=heights(img[:round(y*h)])
    if len(foot)>=2 and body and statistics.median(foot)<.83*statistics.median(body):
        img=img.copy();img[round(h*y):]=255
        return img,y
    return img,None

def grids(hs,vs):
    def unique(values):
        out=[]
        for x in sorted(values):
            if not out or x-out[-1]>.004:out.append(x)
        return out
    tables=[]
    for a,y,b in sorted(hs,key=lambda l:l[1]):
        if b-a<.16 or any(t['rect'][0]-.01<=a<t['rect'][2] and t['rect'][1]-.004<=y<t['rect'][3]-.002 for t in tables):continue
        endings=[v for u,v,z in hs if v>y+.022 and abs(a-u)<.009 and abs(b-z)<.009]
        if not endings:continue
        def spans(x,bot):
            segs=sorted((top,end) for u,top,end in vs if abs(u-x)<.007)
            pos=y
            for top,end in segs:
                if top<=pos+.006:pos=max(pos,end)
            return pos>=bot-.006
        bottom=max((end for end in endings if spans(a,end) and spans(b,end)),default=0)
        if not bottom:continue
        xs=unique([a,b]+[x for x,t,d in vs if a+.006<x<b-.006 and t<bottom-.006 and d>y+.006])
        ys=unique([y,bottom]+[v for u,v,z in hs if y+.004<v<bottom-.004 and u>=a-.008 and z<=b+.008])
        if not 3<=len(xs)<=60 or not 3<=len(ys)<=250:continue
        if (bottom-y)>.85 and (len(xs)<4 or len(ys)<6):continue
        occupied=set();cells=[]
        for r in range(len(ys)-1):
            for c in range(len(xs)-1):
                if (r,c) in occupied:continue
                x=(xs[c]+xs[c+1])/2;mid=(ys[r]+ys[r+1])/2
                rr=r+1;cc=c+1
                while rr<len(ys)-1 and not any(abs(v-ys[rr])<.004 and u-.003<x<z+.003 for u,v,z in hs):rr+=1
                while cc<len(xs)-1 and not any(abs(u-xs[cc])<.006 and v-.003<mid<z+.003 for u,v,z in vs):cc+=1
                occupied.update((i,j) for i in range(r,rr) for j in range(c,cc))
                cells.append(dict(row=r,col=c,rowspan=rr-r,colspan=cc-c,rect=[xs[c],ys[r],xs[cc],ys[rr]]))
        tables.append(dict(rect=[a,y,b,bottom],rows=len(ys)-1,cols=len(xs)-1,cells=cells))
    return tables

def annotate(page,p,img=None):
    boxes=page['boxes']
    hs,vs=vector(p)
    if not hs and page['method']!='PDF':
        if img is None:
            import numpy as np,pymupdf as pdf
            s=2380/max(p.rect.width,p.rect.height)
            pix=p.get_pixmap(matrix=pdf.Matrix(s,s),colorspace=pdf.csGRAY)
            img=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width)
        hs,vs=raster_rules(img)
    cutoff=split_note(hs,vs)
    if cutoff and page['method']=='PDF':
        sizes=[s for b in p.get_text('dict',flags=0)['blocks'] for l in b.get('lines',[]) for s in l['spans'] if s['text'].strip()]
        low=[s for s in sizes if s['bbox'][1]/p.rect.height>cutoff]
        median=statistics.median([s['size'] for s in sizes if s['bbox'][1]/p.rect.height<cutoff] or [1])
        if not any(s['size']<median*.77 and s['text'].strip().isdigit() for s in low):cutoff=None
    elif img is not None:
        _, cutoff = scan_mask(img)
        if not cutoff:
            cutoff = next((x['box'][1] for x in page.get('excluded',[]) if x['type']=='footnote'), None)
    if cutoff and not page.get('revised'):
        removed=[b for b in boxes if b['y']+.5*b['h']>cutoff]
        if removed:
            page['excluded'].append(dict(type='footnote',box=[0,cutoff,1,1-cutoff]))
            boxes[:]=[b for b in boxes if b not in removed]
        if page['method']=='PDF':
            for s in sizes:
                if not (s['bbox'][1]/p.rect.height<cutoff and s['size']<median*.73 and s['text'].strip().isdigit()):continue
                x=s['bbox'][0]/p.rect.width;y=s['bbox'][1]/p.rect.height
                for b in list(boxes):
                    if (abs(b['y']-y)<.008 and b['x']-.01<=x<=b['x']+b['w']+.01 and b['t'].endswith(s['text'].strip())):
                        b['t']=b['t'][:-len(s['text'].strip())].rstrip()
                        if not b['t']:boxes.remove(b)
                        break
        else:
            boxes[:]=[b for b in boxes if not(b['h']<.009 and b['t'].strip().isdigit())]
    if page['method']!='PDF' and not page.get('revised') and (cutoff or any(d['type']=='footnote' for d in page['excluded'])):
        for b in boxes:
            b['t']=re.sub(r'(?<=[，。；,;])\s*[¹²³⁴⁵⁶⁷⁸⁹0-9’′\x27]{1,2}$','',b['t'])
    page['grid']=grids(hs,vs)
    page['blocks']=blocks(page)
    page['characters']=len(text(page['blocks']))
    return page

def blocks(p):
    placed=set();out=[]
    for t in p.get('grid',[]):
        cells=[];filled=0
        for entry in t['cells']:
            a,y,b,v=entry['rect']
            hits=[]
            for i,box in enumerate(p['boxes']):
                if i in placed:continue
                x=box['x']+.5*box['w'];yy=box['y']+.5*box['h']
                if a<=x<=b and y<=yy<=v:
                    placed.add(i);hits.append(box)
            bands=collections.defaultdict(list)
            for hit in hits:bands[hit['row']].append(hit['t'])
            lines=[''.join(line) for line in bands.values()]
            if lines:filled+=1
            cells.append(dict(row=entry['row'],col=entry['col'],rowspan=entry['rowspan'],colspan=entry['colspan'],lines=lines))
        if filled:out.append((t['rect'][1],dict(type='table',rows=t['rows'],cols=t['cols'],cells=cells)))
    bands=collections.defaultdict(list)
    for i,b in enumerate(p['boxes']):
        if i not in placed:bands[b['row']].append(b)
    left=min((b['x'] for row in bands.values() for b in row if b['role']=='body'),default=.1)
    for group in bands.values():
        b=group[0];title=any(x['role']=='heading' for x in group)
        if len(group)>1 and not title and any(x['x']-prev['x']-prev['w']>.052 for prev,x in zip(group,group[1:])):
            item=dict(type='columns',columns=[x['t'] for x in group])
        else:
            content=(' ' if title else '').join(x['t'] for x in group)
            item=dict(type='heading' if title else 'paragraph',lines=[content],indent=bool(b['x']>left+.036 and not title))
        out.append((b['y'],item))
    result=[]
    for _,b in sorted(out,key=lambda x:x[0]):
        if (result and b['type']==result[-1]['type']=='paragraph' and not b['indent'] and
            not re.match(r'^(?:[（(]?\d+[.)、．]|[一二三四五六七八九十]+、|第.{1,7}条)',b['lines'][0])):
            result[-1]['lines']+=b['lines']
        else:result.append(b)
    return result

def text(blocks):
    lines=[]
    for b in blocks:
        if b['type']=='table':
            rows=[['']*b['cols'] for _ in range(b['rows'])]
            for cell in b['cells']:rows[cell['row']][cell['col']]=' '.join(cell['lines'])
            lines.extend('\t'.join(row) for row in rows)
        elif b['type']=='columns':lines.append('\t'.join(b['columns']))
        else:lines.append(('　　' if b.get('indent') else '')+'\n'.join(b['lines']))
    return '\n'.join(lines)
