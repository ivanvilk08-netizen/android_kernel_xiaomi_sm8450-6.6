"""Compare AArch64 executable ELF sections independently of signatures."""
import hashlib,io,struct,sys,zipfile
from pathlib import PurePosixPath

def executable(b):
    assert b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',b,18)[0]==183
    off=struct.unpack_from('<Q',b,40)[0]
    width,num=struct.unpack_from('<HH',b,58)
    assert width==64 and num>0
    h=hashlib.sha256()
    for i in range(num):
        _,kind,flags,_,start,size=struct.unpack_from('<IIQQQQ',b,off+width*i)
        if kind==1 and flags&4:
            assert start+size<=len(b)
            h.update(struct.pack('<Q',size))
            h.update(b[start:start+size])
    return h.hexdigest()

def extract(path,v):
    out={}
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(io.BytesIO(z.read('payload/'+v+'/components.zip'))) as c:
        for name in c.namelist():
            if not name.startswith('files/'):continue
            data=c.read(name)
            if data[:4]!=b'\x7fELF' or b'vermagic=' not in data:continue
            import re
            k=re.search(rb'\x00name=([a-zA-Z0-9_]+)\x00',data)[1].decode()
            code=executable(data)
            assert out.setdefault(k,code)==code
    assert len(out)==441,len(out)
    return out

for v in ('rootless','nova'):
    a,b=(extract(p,v) for p in sys.argv[1:])
    assert a.keys()==b.keys()
    diff=sorted(k for k in a if a[k]!=b[k])
    print("CODE_DIFF",v,len(diff),diff[:45],flush=True)
    for group in [('goodix','berlin'),('sde','msm_drm','msm_disp','display'),('wlan','qca','cnss')]:
        assert any(token in k.lower() for k in diff for token in group),group
