from pathlib import Path
import hashlib,io,json,os,re,subprocess,sys,tempfile,zipfile
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st
assert __debug__
with zipfile.ZipFile('Marble110-6.6.167-Combined.zip') as z:
 for variant in ['rootless','nova']:
  with zipfile.ZipFile(io.BytesIO(z.read(f'payload/{variant}/components.zip'))) as c, tempfile.TemporaryDirectory() as t:
    root=Path(t).resolve()
    v=json.loads(c.read('recipe.json'))['filesystem']['vendor']
    new={p for p,r in v.items() if 'created_metadata' in r}
    assert len(new)==6
    edges={}
    for p,r in v.items():
        data=st.recipes.payload(c,r)
        if data[:4]!=b'\x7fELF':continue
        assert data[4:6]==(b'\x01\x01' if p.startswith('lib/') else b'\x02\x01')
        assert int.from_bytes(data[18:20],'little')==(40 if p.startswith('lib/') else 183)
        f=root/'test.so'
        f.write_bytes(data)
        info=subprocess.check_output(['readelf','-d',str(f)],text=True,env=dict(os.environ,LC_ALL='C'))
        names={n for n in re.findall(r'\(NEEDED\).*?\[(.*?)\]',info) if 'lib64/'+n in new}
        if names:edges[p]=names
    assert edges=={p:set(v) for p,v in st.VENDOR_EDGES.items()},edges
    def repair():return st.repair_vendor(root,c,v)
    assert not repair()
    for p in edges.keys()-new:
        f=root/p
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes(st.recipes.payload(c,v[p]))
    assert set(repair())==new
    for p in new:(root/p).write_bytes(st.recipes.payload(c,v[p]))
    assert not repair()
    for p in new:
        f=root/p
        f.unlink()
        assert set(repair())=={p}
        f.write_bytes(b'ROM-specific')
        assert not repair() and f.read_bytes()==b'ROM-specific'
        f.write_bytes(st.recipes.payload(c,v[p]))
    f=root/'lib64/libmb_blfix.so'
    f.unlink()
    (root/'lib64/libsdmcore.so').write_bytes(b'unknown')
    assert not repair()
    print(variant,'ELF dependencies verified. Missing, existing, foreign and unknown consumer cases OK')
