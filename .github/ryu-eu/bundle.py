import hashlib,struct,zipfile,subprocess,json,shutil
from pathlib import Path
import extent as e
import lp
def sha(data): return hashlib.sha256(data).hexdigest()
here=Path(__file__).parent
variants=['nova','rootless']
source=Path('input')
dest=Path("Marble111.1-RYU-EU261230-Combined-RC2.zip")
stub='META-INF/com/google/android/update-binary'
def build():
    meta={'inputs':{p.stem:lp.filehash(p) for p in source.glob('*.img')}}
    with zipfile.ZipFile('base.zip') as base, zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        def add(n,b):
            z.writestr(n,b)
            return sha(b)
        for n in base.namelist():
            if n in (stub,'install.sh') or n.endswith('/'):continue
            if n=='stage/recipes.py':
                add(n,Path('stage/recipes.py').read_bytes())
            elif n=='recovery/skyward-v4-nova':
                add(n,base.read(n))
            else:
                z.writestr(base.getinfo(n),base.read(n))
        for v in variants:
            d=Path('work')/v
            meta[v]={n.stem:[n.stat().st_size,lp.filehash(n)] for n in d.glob('*.img')}
            for n in ('vbmeta','vbmeta_system'):
                z.write(d/(n+'.img'),v+'/'+n)
        for n in ['lp.py','extent.py','apply.py','rebuild.py']:add('stage/'+n,(here/n).read_bytes())
        add('stage/manifest.json',json.dumps(meta,sort_keys=True).encode())
        shell=(here/'entry.sh').read_text()
        with zipfile.ZipFile('base.zip') as orig:
            sums=[]
            for n in z.namelist():
                if n.startswith(('stage/','runtime/')):
                    data=Path(n).read_bytes() if n=='stage/recipes.py' else orig.read(n) if n in orig.namelist() else (here/n[6:]).read_bytes() if n!='stage/manifest.json' else json.dumps(meta,sort_keys=True).encode()
                    sums.append(sha(data)+'  '+n)
        shell=shell.replace('__CHECKS__',add('checks.sha256',('\n'.join(sums)+'\n').encode())).encode()
        subprocess.run(['sh','-n'],input=shell,check=True)
        launcher=base.read(stub)
        old=sha(base.read('install.sh')).encode()+b'  install.sh'
        assert launcher.count(old)==1
        z.writestr(base.getinfo(stub),launcher.replace(old,sha(shell).encode()+b'  install.sh'))
        z.writestr(base.getinfo('install.sh'),shell)
    with zipfile.ZipFile(dest) as z:
        assert not z.testzip() and len(set(z.namelist()))==len(z.namelist())
        assert not any(n.endswith('.pem') for n in z.namelist())
    print('ZIP',dest.stat().st_size,lp.filehash(dest))
if __name__=='__main__':build()


assert dest.stat().st_size<=294000000, dest.stat().st_size
