import shutil,zipfile,json,os
from pathlib import Path
import apply as a, lp,extent as e
from pathlib import Path as P
def simulate():
    disks=Path('test-disks').resolve()
    disks.mkdir()
    paths={n:disks/n for n in a.physical+('super',)}
    with paths['super'].open('wb') as f:
        f.truncate(lp.TOTAL)
        f.write(lp.SOURCE)
        for n,(offset,size) in e.old.items():
            f.seek(offset)
            with a.img(Path('input'),n).open('rb') as r:shutil.copyfileobj(r,f,a.M)
    for n in a.physical:
        p=a.img(Path('input'),n)
        if n=='recovery':
            with paths[n].open('wb') as f:
                f.write(b'ORIGINAL RECOVERY TEST FIXTURE')
                f.truncate(100663296)
        else:shutil.copyfile(p,paths[n])
    hashes={n:lp.filehash(paths[n]) for n in a.physical}
    with zipfile.ZipFile(P('Marble111.1-RYU-EU261230-Combined-RC2.zip')) as z:
        manifest=json.loads(z.read('stage/manifest.json'))
        for v in ('nova','rootless'):
            root=disks/v
            tmp=root/'tmp'
            tmp.mkdir(parents=True)
            ctx=a.Engine(paths,tmp,root/'backup.zip','fixture',manifest)
            with ctx.opened(True,True):
                ctx.plan(v)
                ctx.original()
                ctx.stage(z)
                ctx.save()
                # Reject touched LP and damaged backup, without committing.
                for path,fn in [(paths['super'],ctx.checkheader),(ctx.backup,ctx.validate)]:
                    with path.open('r+b') as t:
                        b=t.read(1)
                        t.seek(0);t.write(bytes([b[0]^1]));t.flush()
                        try:fn()
                        except ValueError:pass
                        else:raise AssertionError('Corruption accepted')
                        t.seek(0);t.write(b)
                ctx.install()
                for n in a.physical:assert lp.filehash(paths[n])==manifest[v][n][1]
                ctx.restore()
                assert all(lp.filehash(paths[n])==h for n,h in hashes.items())
                print(v,'install + restore and rejection checks passed')
            shutil.rmtree(root)
if __name__=='__main__':simulate()

