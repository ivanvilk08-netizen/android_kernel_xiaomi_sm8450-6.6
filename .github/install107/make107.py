from pathlib import Path
import ast,copy,hashlib,io,json,subprocess,sys,zipfile
def sha(data): return hashlib.sha256(data).hexdigest()
here=Path(__file__).resolve().parent
base=Path('Marble107-AVB-Rehearsal-r2.zip')
dest=Path('Marble107-6.6.167-Templar-Migration-Test.zip')
assert __debug__ and sha(base.read_bytes())=='bbe57f015898611a120fb97bf9b808acd203e9c3ea798a50f08486e2aed9f7ba'
extension='stage/vendor_ext106.py'
launcher='META-INF/com/google/android/update-binary'
def replace(data,old,new):
    assert data.count(old)==1
    return data.replace(old,new)
with zipfile.ZipFile(base) as z:
    shell=z.read('install.sh')
    changed=(here/'install107.sh').read_bytes()
    for n in z.namelist():
        if n.startswith('stage/'):assert sha(z.read(n)).encode() in changed,n
    assert b'started=yes' in changed and b'save_backup' in changed
    subprocess.run(['sh','-n'],input=changed,check=True)
    stub=replace(z.read(launcher),sha(shell).encode()+b'  install.sh',sha(changed).encode()+b'  install.sh')
    changes={launcher:stub,'install.sh':changed}
    with zipfile.ZipFile(dest,'w') as out:
        for i in z.infolist():
            n=i.filename
            out.writestr(copy.copy(i),changes[n] if n in changes else z.read(n))
    with zipfile.ZipFile(dest) as out:
        assert out.testzip() is None and out.namelist()==z.namelist()
        for n in z.namelist():
            assert out.read(n)==(changes[n] if n in changes else z.read(n)),n
        out.extractall('trial107',['install.sh']+[n for n in out.namelist() if n.startswith('stage/')])
        sys.path.insert(0,str(Path('trial107/stage').resolve()))
        from vendor_ext106 import check_readback
        for variant in ('nova','rootless'):
            with zipfile.ZipFile(io.BytesIO(out.read(f'payload/{variant}/components.zip'))) as c:
                recipe=json.loads(c.read('recipe.json'))['filesystem']['vendor']
                expected={p:r['created_metadata'] for p,r in recipe.items() if 'created_metadata' in r}
                assert len(expected)==6
                for p,m in expected.items():assert sha(c.read(recipe[p]['payload']))==m['sha256']
            observed=copy.deepcopy(expected)
            for meta in observed.values():meta['xattrs']['security.selinux']+='00'
            check_readback({},expected,expected)
            check_readback({},expected,observed)
            def reject(data,original={}):
                try:check_readback(original,expected,data)
                except ValueError:return
                raise AssertionError('bad metadata or bytes accepted')
            p=next(iter(expected))
            reject(observed,{p:expected[p]})
            for k,v in [('uid',123),('gid',123),('mode',0),('sha256','0'*64),('mtime_ns',1),('nlink',2),
                         ('xattrs',{}),('xattrs',{'security.selinux':'00'}),
                         ('xattrs',{'security.selinux':observed[p]['xattrs']['security.selinux']+'00'})]:
                bad=copy.deepcopy(observed)
                bad[p][k]=v
                reject(bad)
            print(variant,'6 manifest hashes, exact and NUL variants, 10 rejection tests OK')
print(sha(dest.read_bytes()),dest)

