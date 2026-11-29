import sys,glob,os,numpy as np
from PIL import Image
src,dst=sys.argv[1],sys.argv[2]
for f in sorted(glob.glob(src+'/*.png')):
    a=np.asarray(Image.open(f).convert('RGB')).astype(np.float32)
    m=a.max(axis=2)
    al=np.clip((m-14)*4.0,0,255)
    rgb=np.where(al[...,None]>0, np.clip(a*255/np.maximum(al[...,None],1),0,255),0)
    rgb=np.minimum(rgb,np.maximum(a,rgb*0)+ (255-a)*0) if False else np.clip(a/np.maximum(al[...,None]/255,1e-3),0,255)
    Image.fromarray(np.dstack([rgb,al]).astype(np.uint8)).save(os.path.join(dst,os.path.basename(f)),optimize=False,compress_level=1)
