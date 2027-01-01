"""Read-only preflight and scratch build of RC2. No installation mode."""
import os,sys,stat,hashlib,struct,json,shutil,zipfile,contextlib
from pathlib import Path
import extent as e
import lp

if not __debug__: raise RuntimeError("Assertions required")
physical=('dtbo','vendor_boot','boot','vbmeta_system','recovery','vbmeta')
M=1<<20
def require(condition,msg):
    if not condition:raise ValueError(msg)
def copy_range(f,out,a,size):
    f.seek(a)
    h=hashlib.sha256()
    while size:
        b=f.read(min(size,M))
        require(b,'Short read')
        h.update(b)
        if out is not None: require(out.write(b)==len(b),'Short write')
        size-=len(b)
    return h.hexdigest()
def img(d,n):return d/(n+'.img')
class Engine:
    def __init__(self,source,tmp,meta):
        self.src,self.tmp,self.meta=source,tmp,meta
        self.inputs=meta['inputs']
        self.files={}
    @contextlib.contextmanager
    def opened(self,simulation=False):
        with contextlib.ExitStack() as stack:
            for n,p in self.src.items():
                flags=(os.O_RDONLY)
                fd=os.open(p,flags)
                f=stack.enter_context(os.fdopen(fd,'rb',buffering=0))
                self.files[n]=f
                require((stat.S_ISREG if simulation else stat.S_ISBLK)(os.fstat(fd).st_mode),n+' wrong type')
                size=lp.TOTAL if n=='super' else self.meta['nova'][n][0]
                require(f.seek(0,2)==size,n+' wrong capacity')
            require(len({(os.fstat(f.fileno()).st_ino if simulation else os.fstat(f.fileno()).st_rdev) for f in self.files.values()})==7,'Aliased partitions')
            yield self
    def plan(self,v):
        self.v=v
        self.target=self.meta[v]
        self.header,self.spans=e.layout({n:self.target[n][0] for n in lp.NAMES})
        self.super=self.files['super']
    def original(self):
        self.super.seek(0)
        data=self.super.read(len(lp.SOURCE))
        require(data==lp.SOURCE,'Unexpected LP metadata, cannot assume EU261230 layout')
        print('Slot A layout OK',flush=True)
        for n,(a,b) in e.old.items():
            require(copy_range(self.super,None,a,b)==self.inputs[n],n+' original content mismatch')
            print('Source OK',n,flush=True)
        for n in physical:
            f=self.files[n]
            if n=='dtbo':
                f.seek(0)
                d=hashlib.sha256(bytes.fromhex('39efa6fe2dfd7a3c762affa97c8d5c33fa056ee7f5137915215e83780b2dd56b'))
                d.update(f.read(16964564))
                require(d.hexdigest()=='a81edf4703669ab6f7928fe8605bf2836543e849de309bc2cf7942d18965a457','DTBO signed region differs from EU AVB')
                print('DTBO signed region OK',flush=True)
            elif n!='recovery':
                require(copy_range(f,None,0,self.target[n][0])==self.inputs[n],n+' original content mismatch')
                print('Source OK',n,flush=True)
        print('Source check passed. Existing Recovery unchanged.',flush=True)
    def stage(self,z):
        import rebuild
        self.done=set()
        rebuild.prepare(self,z,copy_range,img)
        assert self.done==set(physical+tuple(lp.NAMES))
        print('All images match the AVB-verified build',flush=True)
    def consume(self,n):
        if n in self.done:raise ValueError(n+' repeated')
        p=img(self.tmp,n)
        length=self.spans[n][1] if n in lp.NAMES else self.target[n][0]
        require(p.stat().st_size==length,'Staged size '+n)
        h=hashlib.sha256()
        if n in lp.NAMES and n not in e.vendors:
            a,b=e.old[n]
            self.super.seek(a)
            while b:
                data=self.super.read(min(M,b))
                require(data,'Short prefix')
                h.update(data)
                b-=len(data)
        with p.open('rb') as f:
            while data:=f.read(M):h.update(data)
        require(h.hexdigest()==self.target[n][1],'Staged SHA-256 '+n)
        p.unlink()
        self.done.add(n)
        print('Checked and released',n,flush=True)

if __name__=='__main__':
    archive,tmp,mode=sys.argv[1:]
    require(mode in ('quick','nova','rootless'),'Unknown check mode')
    paths={n:Path('/dev/block/by-name')/(n+'_a') for n in physical}
    paths['super']=Path('/dev/block/by-name/super')
    ctx=Engine(paths,Path(tmp),json.loads(Path(__file__).with_name('manifest.json').read_text()))
    with ctx.opened():
        ctx.plan('nova' if mode=='quick' else mode)
        ctx.original()
        if mode!='quick':
            with zipfile.ZipFile(archive) as z:ctx.stage(z)
            ctx.original()
    print('PASS',mode,'No flash. Boot not tested.',flush=True)
