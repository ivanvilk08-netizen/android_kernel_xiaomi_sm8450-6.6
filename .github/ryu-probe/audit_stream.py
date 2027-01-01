import shutil,zipfile,json,os
from pathlib import Path
import probe as a, lp,extent as e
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
    hashes={n:lp.filehash(p) for n,p in paths.items()}
    with zipfile.ZipFile('Marble111.1-RYU-EU261230-Stream-CHECK-ONLY.zip') as z:
        manifest=json.loads(z.read('stage/manifest.json'))
        for v in ('nova','rootless'):
            tmp=Path('trial').resolve()/v
            tmp.mkdir()
            ctx=a.Engine(paths,tmp,manifest)
            with ctx.opened(simulation=True):
                assert all(not f.writable() for f in ctx.files.values())
                ctx.plan(v)
                if v=='nova':
                    with paths['super'].open('r+b') as t:
                        b=t.read(1);t.seek(0);t.write(bytes([b[0]^1]));t.flush()
                        try:ctx.original()
                        except ValueError as err:assert 'Unexpected LP' in str(err)
                        else:raise AssertionError('Changed LP accepted')
                        t.seek(0);t.write(b)
                    print('Changed LP rejected')
                ctx.original()
                assert not hasattr(ctx,'install') and not hasattr(ctx,'switch')
                print('Start build',v,flush=True)
                ctx.stage(z)
                assert not list(tmp.iterdir())
                assert len(ctx.done)==13
                ctx.original()
            assert all(lp.filehash(p)==hashes[n] for n,p in paths.items())
            print('Source byte identity OK',v,flush=True)
            shutil.rmtree(tmp)
simulate()
