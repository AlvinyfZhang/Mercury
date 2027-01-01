"""Raster operations on single-channel page images."""
import numpy as np
from PIL import Image
from scipy import ndimage

def resize(image,size=None,fx=1.,fy=1.,**kwargs):
    if size is None:size=(max(1,round(image.shape[1]*fx)),max(1,round(image.shape[0]*fy)))
    return np.asarray(Image.fromarray(image).resize(size,Image.Resampling.BILINEAR))

def components(mask):
    labels,_=ndimage.label(mask,structure=np.ones((3,3),dtype=np.uint8))
    for y,x in ndimage.find_objects(labels):
        yield x.start,y.start,x.stop-x.start,y.stop-y.start

def strokes(mask,kernel):
    return components(ndimage.grey_opening(mask,size=kernel))
