"""Portable DB text detector. The recognizer and geometry are shared across platforms."""
import os
from pathlib import Path
import numpy as np
from scipy import ndimage
from image_ops import resize,components

class Detector:
    def __init__(self,assets):
        import onnxruntime as ort
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=2
        opts.log_severity_level=3
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.model=ort.InferenceSession(str(assets/'Models/detection.onnx'),opts,providers=['CPUExecutionProvider'])
    def detect(self,img,reader):
        h,w=img.shape
        scale=min(1,(1216 if min(h,w)>1000 else 1536)/max(w,h))
        ph,pw=[max(32,round(n*scale/32)*32) for n in (h,w)]
        px=resize(img,(pw,ph)).astype(np.float32)/255
        x=np.stack([(px-mean)/sd for mean,sd in zip((.485,.456,.406),(.229,.224,.225))])
        scores=self.model.run(None,{self.model.get_inputs()[0].name:x[None]})[0][0,0]
        lines=[]
        for a,b,width,height in components(scores>.3):
            if min(width,height)<3 or np.max(scores[b:b+height,a:a+width])<.6:continue
            pad=min(height,width)*.55
            left,top=max(0,int((a-pad)*w/pw)),max(0,int((b-pad)*h/ph))
            right=min(w,round((a+width+pad)*w/pw))
            bottom=min(h,round((b+height+pad)*h/ph))
            if right<=left or bottom<=top:continue
            text,c=reader.predict(img[top:bottom,left:right])
            if text and c>.42:lines.append(dict(t=text,x=left,y=top,w=right-left,h=bottom-top,c=c))
        return lines

class WinTesseract:
    def __init__(self,lang,alternate,data):
        import tesserocr
        self.api=tesserocr.PyTessBaseAPI(path=str(data),lang=lang,psm=6 if alternate else 3)
    def read(self,img):
        h,w=img.shape
        self.api.SetImageBytes(img.tobytes(),w,h,1,w)
        self.api.SetSourceResolution(max(70,int(max(w,h)/11)))
        self.api.Recognize()
        it=self.api.GetIterator()
        out=[]
        if it:
            import tesserocr
            level=tesserocr.RIL.TEXTLINE
            while True:
                try:
                    v=it.GetUTF8Text(level).strip()
                    x,y,x2,y2=it.BoundingBox(level)
                    if v:out.append(dict(t=v,x=x,y=y,w=x2-x,h=y2-y,c=it.Confidence(level)/100))
                except (RuntimeError,TypeError):pass
                if not it.Next(level):break
        return out
    def close(self):self.api.End()
