import zipfile,io,os,re,hashlib,urllib.request as u,concurrent.futures as cf
v='EU261230'
path=f'/project/projectzk/ProjectRYU/RYU-{v[:2]}/RYUOS3/RYUOS_MARBLE_OS3.0.5.0.VMRCNXM_{v}.zip'
class Range(io.RawIOBase):
    def __init__(self,url):
        self.url=url
        self.pos=0
        self.tail=self.get(-131072,None)
    def get(self,a,b):
        r=u.Request(self.url,headers={'Range':'bytes='+ (str(a) if b is None else f'{a}-{b-1}'),'User-Agent':'curl/8.5.0'})
        with u.urlopen(r,timeout=75) as f:
            assert f.status==206 and f.url.startswith("https://"),f.status
            m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',f.headers['Content-Range'])
            lo,hi,n=map(int,m.groups())
            assert 4500000000<n<7000000000 and lo==(a if a>=0 else n+a) and hi+1==(b or n)
            self.n=n
            d=f.read(hi-lo+2)
            assert len(d)==hi-lo+1
            return d
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,o,w=0):
        self.pos=[0,self.pos,self.n][w]+o
        if self.pos<0:raise OSError()
        return self.pos
    def read(self,s=-1):
        a=self.pos;b=self.n if s<0 else min(self.n,a+s)
        if b<=a:return b''
        assert b-a<300000000
        d=self.tail[a-self.n:][:b-a] if a>=self.n-len(self.tail) else self.get(a,b)
        self.pos=b
        return d
def test(host):
    try:
        f=Range("https://"+host+path)
        z=zipfile.ZipFile(f)
        print(host,f.n,len(z.filelist))
        return z
    except Exception as e:print(host,type(e).__name__,str(e)[:90])
with cf.ThreadPoolExecutor(5) as pool:
    zs=[z for z in pool.map(test,['downloads.sourceforge.net']+[x+'.dl.sourceforge.net' for x in ('netix','phoenixnap','pilotfiber','master','deac-riga','gigenet')]) if z]
assert zs
from pathlib import Path
import struct
zs=[z for z in zs if z.fp.n==5377470447 and len(z.filelist)==39]
assert zs
import struct,base64,zlib
for z in zs:
    try:
        item,=[i for i in z.infolist() if i.filename.endswith('/super.img') or i.filename=='super.img']
        with z.open(item) as f: stream=f.read(2097152)
        break
    except Exception as exc:print(str(exc))
magic,maj,minor,hs,cs,bs,blocks,chunks,crc=struct.unpack_from('<I4H4I',stream)
assert magic==0xed26ff3a and bs==4096 and hs==28 and cs==12
data=bytearray(); off=hs
while len(data)<1048576:
    tag,_,count,total=struct.unpack_from('<2H2I',stream,off)
    length=min(count*bs,1048576-len(data))
    if tag==0xcac1:data.extend(stream[off+cs:off+cs+length])
    elif tag==0xcac2:data.extend(stream[off+cs:off+cs+4]*(length//4))
    elif tag==0xcac3:data.extend(bytes(length))
    else:raise ValueError(tag)
    assert total>=cs
    off+=total
size,slots,bs=struct.unpack_from('<III',data,4096+40)
print("Geometry",size,slots,bs)
length=12288+2*slots*size
assert length<=len(data)
data=data[:length]
print('Header',hashlib.sha256(data).hexdigest())
print('LP_ZLIB',base64.b64encode(zlib.compress(data,9)).decode())
for slot in range(slots*2):
    h=data[12288+size*slot:12288+size*(slot+1)]
    print("SLOT",slot,hashlib.sha256(h).hexdigest(),h[:12].hex())
    if slot or h[:4]!=b'0PLA':continue
    u=lambda o:struct.unpack_from('<I',h,o)[0]
    t=h[u(8):u(8)+u(44)]
    for n,fmt in enumerate(['<36sIIII','<QIQI','<36sIQ','<QIIQ36sI']):
        offset,count,sz=struct.unpack_from('<III',h,80+n*12)
        for k in range(count):
            print("record",n,k,[x.rstrip(b'\0') if type(x)==bytes else x for x in struct.unpack_from(fmt,t,offset+k*sz)])
