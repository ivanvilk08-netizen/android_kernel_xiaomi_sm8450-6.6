"""Rebuild existing ProjectRYU LP metadata for regular image files only."""
from pathlib import Path
import struct,hashlib,base64,zlib,subprocess,shutil
SOURCE=zlib.decompress(base64.b64decode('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'))
assert hashlib.sha256(SOURCE).hexdigest()=='c12822d24b09b11e766683767c70e5a4d6294e64129bbb5328ab9b77365ee097'
TOTAL=9663676416
ALIGN=1048576
NAMES=['odm','product','system','system_ext','vendor','vendor_dlkm','mi_ext']
def digest(b):return hashlib.sha256(b).digest()
def meta(b):
    assert len(b)==405504 and b[:12288]==SOURCE[:12288]
    for g in [b[4096:8192],b[8192:12288]]:
        assert g[8:40]==digest(g[:8]+bytes(32)+g[40:52])
    m=b[12288:77824]
    assert b[12288:]==m*6 and m[:12]==b'0PLA\n\0\2\0\0\1\0\0'
    assert m[12:44]==digest(m[:12]+bytes(32)+m[44:256])
    t=m[256:256+struct.unpack_from('<I',m,44)[0]]
    assert digest(t)==m[48:80]
    tables=[]
    for j,(count,sz) in enumerate([(14,52),(7,24),(3,48),(1,64)]):
        a,c,s=struct.unpack_from('<III',m,80+12*j)
        assert c==count and sz==s and a+c*s<=len(t)
        tables.append(a)
    po,eo,go,do=tables
    assert struct.unpack_from('<QIIQ',t,do)==(2048,ALIGN,0,TOTAL)
    assert struct.unpack_from('<Q',t,go+48+40)[0]==TOTAL
    layout={}
    end=ALIGN
    for i,name in enumerate(NAMES):
        for j,suffix in enumerate(['_a','_b']):
            raw,attr,idx,c,group=struct.unpack_from('<36sIIII',t,po+(2*i+j)*52)
            assert raw.rstrip(b'\0').decode()==name+suffix and attr==0 and idx==i+j and c==1-j and group==1+j
        count,typ,start,dev=struct.unpack_from('<QIQI',t,eo+24*i)
        assert typ==dev==0 and start*512>=end and start*512%ALIGN==0 and count>0 and count%8==0
        layout[name]=(start*512,count*512)
        end=(count+start)*512
    assert end<=TOTAL
    return layout,eo,len(t)

def header(sizes):
    old,eo,ts=meta(SOURCE)
    m=bytearray(SOURCE[12288:77824])
    pos=ALIGN
    for i,n in enumerate(NAMES):
        pos=(pos+ALIGN-1)//ALIGN*ALIGN
        assert sizes[n]%4096==0 and sizes[n]>=old[n][1]
        struct.pack_into('<QIQI',m,256+eo+i*24,sizes[n]//512,0,pos//512,0)
        pos+=sizes[n]
    m[48:80]=digest(m[256:256+ts])
    m[12:44]=digest(m[:12]+bytes(32)+m[44:256])
    rebuilt=SOURCE[:12288]+bytes(m)*6
    new,_,_=meta(rebuilt)
    assert {n:l for n,(_,l) in new.items()}==sizes
    return rebuilt,new

def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def pack(folder,dest,work):
    parts={n:folder/(n+'.img') for n in NAMES}
    sizes={n:p.stat().st_size for n,p in parts.items()}
    hdr,layout=header(sizes)
    assert not dest.exists()
    raw=work/'super.raw'
    with raw.open('xb') as f:
        f.truncate(TOTAL);f.seek(0);f.write(hdr)
        for n,(offset,size) in layout.items():
            f.seek(offset)
            with parts[n].open('rb') as fp:shutil.copyfileobj(fp,f,2**20)
    subprocess.run(['img2simg',raw,dest],check=True)
    raw.unlink()
    subprocess.run(['simg2img',dest,raw],check=True)
    assert raw.stat().st_size==TOTAL
    with raw.open('rb') as f:
        result,_,_=meta(f.read(len(hdr)))
        assert result==layout
        for n,(offset,size) in result.items():
            f.seek(offset)
            h=hashlib.sha256()
            for i in range(0,size,2**20):
                buf=f.read(min(size-i,2**20))
                assert buf
                h.update(buf)
            assert h.hexdigest()==filehash(parts[n]),n
            print('super readback verified',n,offset,size,h.hexdigest())
    raw.unlink()
    return layout
