"""PDFium reader and ReportLab text layers. PDFium is serialized within a process."""
from functools import cached_property, lru_cache
import os,io,re,math,threading,unicodedata
from pathlib import Path
import numpy as np
import pypdfium2 as pdf
from PIL import Image
from reportlab import rl_config
rl_config.useA85=0  # Keep JPEG streams binary, skipping slow, larger ASCII85.
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

RES=Path(os.environ.get("MERCURY_RESOURCES",Path(__file__).resolve().parent))
LOCK=threading.RLock()

class Page:
    def __init__(self, page):
        self.p=page
        self.width,self.height=page.get_size()
        self.rotation=page.get_rotation()
        self.rect=self
        self.origin=page.get_bbox()
    def transform(self,rect):
        a,b,c,d=rect
        x0,y0,x1,y1=self.origin
        if self.rotation==90:return b-y0,a-x0,d-y0,c-x0
        if self.rotation==180:return x1-c,b-y0,x1-a,d-y0
        if self.rotation==270:return y1-d,x1-c,y1-b,x1-a
        return a-x0,y1-d,c-x0,y1-b
    def raster(self,edge,gray=True):
        bitmap=self.p.render(scale=edge/max(self.width,self.height),grayscale=gray,rev_byteorder=not gray)
        try:return bitmap.to_numpy().copy().squeeze()
        finally:bitmap.close()
    @cached_property
    def large(self):
        for obj in self.p.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]):
            a,b,c,d=obj.get_bounds()
            if (c-a)*(d-b)>.08*self.width*self.height and math.prod(obj.get_px_size())>180000:return True
        return False
    def get_drawings(self):
        for o in self.p.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_PATH]):
            x,y,x2,y2=self.transform(o.get_bounds())
            if x2-x<=3 or y2-y<=3:
                yield {'items':[('l',((x+x2)/2,y),((x+x2)/2,y2)) if x2-x<=3 else ('l',(x,(y+y2)/2),(x2,(y+y2)/2))]}
    @cached_property
    def spans(self):
        result=[]
        chars=[]
        def finish():
            if chars:
                text=''.join(item[0] for item in chars).strip()
                if text:
                    box=[min(v[1][0] for v in chars),min(v[1][1] for v in chars),max(v[1][2] for v in chars),max(v[1][3] for v in chars)]
                    result.append(dict(text=text,bbox=box,size=box[3]-box[1],flags=0))
                chars.clear()
        tp=self.p.get_textpage()
        try:
            for index in range(tp.count_chars()):
                code=pdf.raw.FPDFText_GetUnicode(tp,index)
                if code in (10,13):finish();continue
                if not code or code>0x10ffff or 0xd800<=code<=0xdfff:continue
                ch=chr(code)
                if ch.isspace():
                    if chars and chars[-1][0]!=' ':chars.append((' ',chars[-1][1]))
                    continue
                try:box=self.transform(tp.get_charbox(index,loose=True))
                except Exception:continue
                a,b,c,d=box
                if a>=c or b>=d:continue
                if chars:
                    prev=chars[-1][1]
                    h=prev[3]-prev[1]
                    if a-prev[2]>1.25*h or abs((b+d-prev[1]-prev[3])/2)>.54*h or d-b<.70*h or h<.70*(d-b):finish()
                chars.append((ch,box))
            finish()
        finally:tp.close()
        return result
    def get_text(self,kind='text',flags=0):
        if kind=='dict':return {'blocks':[{'lines':[{'spans':[s]} for s in self.spans]}]}
        return '\n'.join(s['text'] for s in self.spans)
    def lines(self):
        for s in self.spans:
            x,y,x2,y2=s['bbox']
            yield dict(t=s['text'],x=x,y=y,w=x2-x,h=y2-y,c=1.)
    def __del__(self):
        if hasattr(self,'p'):self.p.close()

class Document:
    def __init__(self,path):
        self.doc=pdf.PdfDocument(str(path))
        self.needs_pass=False
        self.page_count=len(self.doc)
    def __len__(self):return len(self.doc)
    def __getitem__(self,i):return Page(self.doc[i])
    def close(self):self.doc.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

@lru_cache(maxsize=1)
def fonts():
    for name,file in [('MChinese','noto.ttf'),('MLatin','NotoSans.ttf'),('MArabic','NotoSansArabic.ttf')]:
        pdfmetrics.registerFont(TTFont(name,str(RES/'Models'/file)))

def render_pdf(doc,pages,path,facsimile):
    fonts()
    out=Canvas(str(path),pageCompression=1)
    out.setCreator('Mercury')
    for i,info in enumerate(pages):
        w,h=info['width'],info['height']
        out.setPageSize((w,h))
        if facsimile:
            pix=doc[i].raster(2380,False)
            buffer=io.BytesIO()
            Image.fromarray(pix).save(buffer,'JPEG',quality=95,subsampling=0)
            buffer.seek(0)
            out.drawImage(ImageReader(buffer),0,0,width=w,height=h)
        else:
            out.setLineWidth(max(.35,w/1300))
            for grid in info.get('grid',[]):
                for cell in grid['cells']:
                    x,y,r,b=cell['rect']
                    out.rect(x*w,(1-b)*h,(r-x)*w,(b-y)*h)
        for box in info['boxes']:
            text=box['t'].replace('\t',' ')
            if not text.strip():continue
            font='MArabic' if re.search('[\u0600-\u06ff]',text) else 'MChinese' if re.search('[\u3000-\u9fff\uff00-\uffef]',text) else 'MLatin'
            size=max(.1,box['h']*h*.79)
            width=pdfmetrics.stringWidth(text,font,size)
            if width<=0:continue
            line=out.beginText(box['x']*w,h*(1-box['y']-.79*box['h']))
            line.setFont(font,size)
            line.setHorizScale(100*box['w']*w/width)
            if facsimile:line.setTextRenderMode(3)
            line.textOut(text)
            out.drawText(line)
        out.showPage()
    out.save()
