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
folder=Path('input');folder.mkdir(exist_ok=True)
def digest(b):return hashlib.sha256(b).hexdigest()
sizes=dict(boot=201326592,dtbo=25165824,vendor_boot=100663296,vbmeta=131072,vbmeta_system=131072)
hashes=['e4df49671a7195b7b2bf1c0a0aaa712625eb385f46d92991ca0fccb1c197d515','c2bd1990671e85f3d11b5c195ccacc717d3069f0ad616acd298de000786ba6ce','0ca0050eb28a3c92d74cd0741f69695867a5364ad7f848c529ae0c048e5ae71b','524966c3a357eadcf15411d79c2c9469d86098e071c5c81d2e0767cddc865edd','19257a52de8eafe1af783e2ca9e3a98e1a643533e567521bb5721939f9d0dcd5']
def info(z,n):
    x,=[i for i in z.infolist() if i.filename.split('/')[-1]==n+'.img']
    return x
for n,expected in zip(sizes,hashes):
    for z in zs:
        try:
            item=info(z,n);assert item.file_size<=sizes[n]
            data=z.read(item)
            padded=data.ljust(sizes[n],b'\0')
            assert digest(data if n=='dtbo' else padded)==expected
            (folder/(n+'.img')).write_bytes(padded)
            print(n,expected)
            break
        except Exception as e: print(type(e).__name__)
    else: raise RuntimeError(n)
# Read the sparse super entry in bounded parallel chunks. Never execute archive contents.
z=zs[0];item=info(z,'super')
assert item.compress_size==5196459501 and item.file_size==6319256968
start=item.header_offset
end=min(z.fp.n,start+item.compress_size+131072)
step=12<<20
def fetch(i):
    a=start+i*step
    for j in range(len(zs)*2):
        try:return zs[(i+j)%len(zs)].fp.get(a,min(a+step,end))
        except Exception as exc:print(i,type(exc).__name__)
    raise IOError(i)
with open('part.zip','w+b') as out,cf.ThreadPoolExecutor(8) as pool:
    out.truncate(z.fp.n)
    out.seek(z.start_dir);out.write(z.fp.get(z.start_dir,z.fp.n))
    out.seek(start)
    count=(end-start+step-1)//step
    for i in range(0,count,24):
        for chunk in pool.map(fetch,range(i,min(i+24,count))):out.write(chunk)
        print(i,count)
    out.flush()
with zipfile.ZipFile('part.zip') as archive,archive.open(item.filename) as src:
    magic,maj,minor,hs,cs,bs,blocks,chunks,crc=struct.unpack('<I4H4I',src.read(28))
    assert magic==0xed26ff3a and bs==4096 and hs==28 and cs==12 and bs*blocks==9663676416
    pos=0;regions=[];buf=bytearray();H=hashlib.sha256()
    for _ in range(chunks):
        tag,_,count,total=struct.unpack('<2H2I',src.read(12))
        assert tag in (0xcac1,0xcac2,0xcac3) and total==12+{0xcac1:count*bs,0xcac2:4,0xcac3:0}[tag]
        pattern=src.read(4) if tag==0xcac2 else bytes(4)
        for k in range(0,count,1024):
            length=bs*min(1024,count-k)
            b=src.read(length) if tag==0xcac1 else pattern*(length//4)
            assert len(b)==length
            H.update(b)
            if pos<262144:buf.extend(b[:262144-pos])
            if not regions and len(buf)==262144:
                h=buf[12288:];u32=lambda o:struct.unpack_from('<I',h,o)[0]
                hdr=u32(8);t=h[hdr:hdr+u32(44)]
                assert hashlib.sha256(t).digest()==h[48:80] and u32(88)==52 and u32(100)==24
                for j in range(u32(84)):
                    raw,attr,first,num,grp=struct.unpack_from('<36sIIII',t,u32(80)+52*j)
                    name=raw.rstrip(b'\0').decode()
                    if not name.endswith('_a'):continue
                    name=name[:-2]
                    assert name in ['mi_ext','odm','product','system','system_ext','vendor','vendor_dlkm']
                    dest=0
                    for l in range(first,first+num):
                        secs,typ,sector,dev=struct.unpack_from('<QIQI',t,u32(92)+24*l)
                        assert typ==0 and dev==0
                        regions.append((sector*512,(sector+secs)*512,name,dest))
                        dest+=secs*512
                    print('region',name,dest)
                    (folder/(name+'.img')).touch()
            for a,c,name,dest in regions:
                lo=max(pos,a);hi=min(pos+length,c)
                if lo<hi:
                    with (folder/(name+'.img')).open('r+b') as f:
                        f.seek(lo-a+dest);f.write(b[lo-pos:hi-pos])
            pos+=length
    assert pos==bs*blocks and not src.read(1)
    assert H.hexdigest()=='c427a1c290ae4a0afd21c43debcc7649b40a5e8dcc5b2262c80715f680a1404f'
    print('super raw SHA256',H.hexdigest())
for name,size in [('vendor',1585061888),('vendor_dlkm',28925952)]:
    f=folder/(name+'.img');assert f.stat().st_size==size
    with f.open('rb') as r:print(name,hashlib.file_digest(r,'sha256').hexdigest())
Path('part.zip').unlink()
