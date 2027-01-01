"""EU261230 append-only logical layout, slot A only."""
import struct
from lp import SOURCE,meta,ALIGN,TOTAL,NAMES,digest
old,_,_=meta(SOURCE)
base=12288
step=65536
copies=(base+step*3,base)
vendors=('vendor','vendor_dlkm')
def layout(sizes):
    m=bytearray(SOURCE[base:base+step])
    assert [struct.unpack_from('<III',m,j) for j in (80,92,104,116)]==[(0,14,52),(728,7,24),(896,3,48),(1040,1,64)]
    ex=bytearray()
    start=max(a+b for a,b in old.values())
    spans={}
    for i,n in enumerate(NAMES):
        a,b=old[n]
        length=sizes[n] if n in vendors else sizes[n]-b
        assert (n not in vendors or length==b) and length>0 and length%4096==0
        start=(start+ALIGN-1)//ALIGN*ALIGN
        spans[n]=(start,length)
        entries=[(start,length)] if n in vendors else [(a,b),(start,length)]
        pos=256+104*i+40
        struct.pack_into('<II',m,pos,len(ex)//24,len(entries))
        for off,size in entries: ex.extend(struct.pack('<QIQI',size//512,0,off//512,0))
        struct.pack_into('<II',m,pos+52,len(ex)//24,0)
        start+=length
    assert start<=TOTAL and len(ex)==288
    m[256+728:256+896]=ex
    del m[step:]
    for off,num in [(44,1224),(96,12),(104,1016),(116,1160)]:
        struct.pack_into('<I',m,off,num)
    m[48:80]=digest(m[256:256+1224])
    m[12:44]=digest(m[:12]+bytes(32)+m[44:256])
    return bytes(m),spans
def readback(m):
    assert len(m)==step and digest(m[:12]+bytes(32)+m[44:256])==m[12:44]
    assert digest(m[256:256+struct.unpack_from('<I',m,44)[0]])==m[48:80]
    t=m[256:]
    parts={}
    po,count,stride=struct.unpack_from('<III',m,80)
    eo,c,es=struct.unpack_from('<III',m,92)
    for i in range(count):
        raw,attr,idx,k,group=struct.unpack_from('<36sIIII',t,po+i*stride)
        name=raw.rstrip(b'\0').decode()
        assert name==NAMES[i//2]+('_b' if i%2 else '_a') and group==1+i%2 and not attr
        assert idx+k<=c
        if i%2:
            assert k==0
            continue
        parts[name[:-2]]=[]
        for j in range(idx,idx+k):
            size,kind,loc,dev=struct.unpack_from('<QIQI',t,eo+es*j)
            assert kind==dev==0 and (loc+size)*512<=TOTAL
            parts[name[:-2]].append((loc*512,size*512))
    return parts
