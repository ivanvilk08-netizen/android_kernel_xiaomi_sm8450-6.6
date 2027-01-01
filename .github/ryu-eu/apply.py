"""Marble 111.1 RYUOS EU261230. Exact source, reversible slot A extent switch."""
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
def flush(f):
    f.flush()
    os.fsync(f.fileno())
def write_check(f,a,src,length,expected):
    f.seek(a)
    require(copy_range(src,f,0,length)==expected,'Source changed')
    flush(f)
    require(copy_range(f,None,a,length)==expected,'Readback failed')
def hashbytes(b):return hashlib.sha256(b).hexdigest()
def img(d,n):return d/(n+'.img')
class Engine:
    def __init__(self,source,tmp,backup,serial,meta):
        self.src,self.tmp,self.backup=source,tmp,backup
        self.pin=tmp.parent/'marble1111-eu-backup.sha256'
        self.serial=hashbytes(serial.encode())
        self.meta=meta
        self.inputs=meta['inputs']
        self.files={}
    @contextlib.contextmanager
    def opened(self,write=False,simulation=False):
        with contextlib.ExitStack() as stack:
            for n,p in self.src.items():
                flags=(os.O_RDWR|os.O_EXCL if write else os.O_RDONLY)
                fd=os.open(p,flags)
                f=stack.enter_context(os.fdopen(fd,'r+b' if write else 'rb',buffering=0))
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
    def checkheader(self,restore=False):
        self.super.seek(0)
        data=bytearray(self.super.read(len(lp.SOURCE)))
        for off in e.copies:
            m=data[off:off+e.step]
            require(m==lp.SOURCE[off:off+e.step] or (restore and m==self.header),'Unexpected slot A LP metadata')
            data[off:off+e.step]=lp.SOURCE[off:off+e.step]
        require(data==lp.SOURCE,'Super layout differs from EU261230, stop')
    def original(self,restore=False):
        self.checkheader(restore)
        for n,(a,b) in e.old.items():
            require(copy_range(self.super,None,a,b)==self.inputs[n],n+' original content mismatch')
        if not restore:
            for n in physical:
                if n=='dtbo':
                    f=self.files[n]
                    f.seek(0)
                    d=hashlib.sha256(bytes.fromhex('39efa6fe2dfd7a3c762affa97c8d5c33fa056ee7f5137915215e83780b2dd56b'))
                    d.update(f.read(16964564))
                    require(d.hexdigest()=='a81edf4703669ab6f7928fe8605bf2836543e849de309bc2cf7942d18965a457','DTBO differs from EU AVB descriptor')
                elif n!='recovery':
                    require(copy_range(self.files[n],None,0,self.target[n][0])==self.inputs[n],n+' original content mismatch')
    def stage(self,z):
        print('Reconstructing kernel and driver images',flush=True)
        for n in physical+('vendor_dlkm',):
            with z.open(self.v+'/'+n) as r,img(self.tmp,n).open('xb') as w:shutil.copyfileobj(r,w,M)
        for n in set(lp.NAMES)-set(e.vendors):
            with img(self.tmp,n).open('xb') as w,z.open('common/'+n) as r:
                shutil.copyfileobj(r,w,M)
        pool=self.tmp/'blocks'
        with z.open('common/blocks') as r,pool.open('xb') as w:shutil.copyfileobj(r,w,M)
        table=z.read(self.v+'/map')
        start,size=e.old['vendor']
        require(len(table)*1024==size,'Wrong vendor block count')
        with pool.open('rb') as r,img(self.tmp,'vendor').open('xb') as w:
            for (i,) in struct.iter_unpack('<i',table):
                if i>=0:
                    require(i*4096<size,'Invalid source offset')
                    self.super.seek(start+i*4096)
                    b=self.super.read(4096)
                else:
                    r.seek((-1-i)*4096)
                    b=r.read(4096)
                require(len(b)==4096,'Incomplete vendor data')
                w.write(b)
        pool.unlink()
        self.verify_stage()
    def verify_stage(self):
        for n in physical+tuple(lp.NAMES):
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
        print('All images match the AVB-verified build',flush=True)
    def save(self):
        if self.backup.exists():
            self.validate(True)
            return
        out=self.backup.with_suffix('.partial')
        hashes={}
        with zipfile.ZipFile(out,'x',zipfile.ZIP_STORED) as z:
            for n in physical:
                with z.open(n+'.img','w') as w:
                    hashes[n]=copy_range(self.files[n],w,0,self.target[n][0])
            z.writestr('lp.bin',lp.SOURCE)
            z.writestr('record',json.dumps([self.serial,self.v,hashes,self.target['vbmeta'][1]]))
        with out.open('rb') as f:os.fsync(f.fileno())
        require(not self.backup.exists(),'Backup already exists')
        with self.pin.open('x') as pin:pin.write(lp.filehash(out))
        out.rename(self.backup)
        os.sync()
        self.validate(True)
    def validate(self,original=False):
        require(not self.backup.is_symlink() and self.backup.is_file(),'Backup missing')
        require(not self.pin.is_symlink() and self.pin.read_text()==lp.filehash(self.backup),'Backup fingerprint mismatch')
        with zipfile.ZipFile(self.backup) as z:
            identity,v,old,root=json.loads(z.read('record'))
            require(identity==self.serial and v in ('rootless','nova') and root==self.meta[v]['vbmeta'][1],'Backup does not match device or ZIP')
            if original:require(v==self.v,'Backup belongs to other variant')
            self.plan(v)
            require(z.read('lp.bin')==lp.SOURCE,'Wrong LP backup')
            for n in physical:
                size=self.target[n][0]
                require(z.getinfo(n+'.img').file_size==size,'Wrong backup size')
                with z.open(n+'.img') as f:require(copy_range(f,None,0,size)==old[n],n+' backup damaged')
                if n not in ('recovery','dtbo'):require(old[n]==self.inputs[n],n+' source mismatch')
                if original:require(copy_range(self.files[n],None,0,size)==old[n],n+' changed since backup')
            self.old=old
        print('Backup verified',lp.filehash(self.backup),flush=True)
    def switch(self,m):
        for a in e.copies:
            self.super.seek(a)
            require(self.super.write(m)==len(m),'LP short write')
            flush(self.super)
            self.super.seek(a)
            require(self.super.read(len(m))==m,'LP readback failed')
    def restore(self):
        self.original(True)
        self.validate()
        for n in physical:
            require(copy_range(self.files[n],None,0,self.target[n][0]) in (self.old[n],self.target[n][1]),'Other firmware detected '+n)
        self.rollback()
    def rollback(self):
        print('Restoring slot A',flush=True)
        with zipfile.ZipFile(self.backup) as z:
            self.switch(lp.SOURCE[e.base:e.base+e.step])
            for n in physical:
                with z.open(n+'.img') as r:
                    write_check(self.files[n],0,r,self.target[n][0],self.old[n])
        self.original()
        print('Original LP and images verified',flush=True)
    def install(self):
        self.original()
        self.validate(True)
        self.verify_stage()
        print('Writing unused extents only',flush=True)
        for n,(a,b) in self.spans.items():
            p=img(self.tmp,n)
            with p.open('rb') as f:write_check(self.super,a,f,b,lp.filehash(p))
        for n,ranges in e.readback(self.header).items():
            h=hashlib.sha256()
            for a,b in ranges:
                self.super.seek(a)
                while b:
                    chunk=self.super.read(min(M,b))
                    require(chunk,'Truncated extent')
                    h.update(chunk)
                    b-=len(chunk)
            require(h.hexdigest()==self.target[n][1],n+' extent readback failed')
        self.checkheader()
        try:
            self.switch(self.header)
            for n in physical:
                print('Checking write',n,flush=True)
                with img(self.tmp,n).open('rb') as f:write_check(self.files[n],0,f,*self.target[n])
        except BaseException:
            self.rollback()
            raise
        print('Slot A readback complete',flush=True)
if __name__=='__main__':
    archive,tmp,serial,mode,v=sys.argv[1:]
    paths={n:Path('/dev/block/by-name')/(n+'_a') for n in physical}
    paths['super']=Path('/dev/block/by-name/super')
    ctx=Engine(paths,Path(tmp),Path('/data/media/0/Download/Marble1111-EU-backup.zip'),serial,json.loads(Path(__file__).with_name('manifest.json').read_text()))
    with ctx.opened(mode in ('install','restore')):
        if mode=='prepare':
            ctx.plan(v)
            ctx.original()
            with zipfile.ZipFile(archive) as z:ctx.stage(z)
            ctx.save()
            (ctx.tmp/'backup.sha').write_text(lp.filehash(ctx.backup))
        elif mode=='check':
            ctx.validate()
            ctx.original(True)
            (ctx.tmp/'backup.sha').write_text(lp.filehash(ctx.backup))
        else:
            require(lp.filehash(ctx.backup)==(ctx.tmp/'backup.sha').read_text(),'Backup changed')
            if mode=='install':
                ctx.plan(v)
                ctx.install()
            elif mode=='restore':
                ctx.validate()
                ctx.restore()
            else:raise ValueError(mode)
