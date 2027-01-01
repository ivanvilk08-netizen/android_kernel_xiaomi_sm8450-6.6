from pathlib import Path
import copy,hashlib,zipfile,sys,json,subprocess
if not __debug__: raise RuntimeError('Assertions required')
base=Path('Marble108-6.6.167-Combined-Test.zip')
dest=Path('Marble110-6.6.167-Combined-RC1.zip')
def sha(data): return hashlib.sha256(data).hexdigest()
assert sha(base.read_bytes())=='face11577f81fede10c3073548fd6a1ae1203f77082299457e8c1609b15c4b5c'
stub='META-INF/com/google/android/update-binary'
shell=Path('combined.sh').read_bytes()
stage=Path('combined_stage.py').read_bytes()
subprocess.run(['sh','-n'],input=shell,check=True)
with zipfile.ZipFile(base) as z:
    assert len(set(z.namelist()))==len(z.namelist())
    old=sha(z.read('install.sh')).encode()+b'  install.sh'
    assert z.read(stub).count(old)==1
    changes={stub:z.read(stub).replace(old,sha(shell).encode()+b'  install.sh'),'stage/stage.py':stage,'install.sh':shell}
    with zipfile.ZipFile(dest,'w') as dst:
        for entry in z.infolist():
            n=entry.filename
            data=changes[n] if n in changes else z.read(n)
            if n.startswith('stage/'): assert sha(data).encode() in shell,n
            dst.writestr(copy.copy(entry),data)
    with zipfile.ZipFile(dest) as dst:
        assert z.namelist()==dst.namelist()
        for n in z.namelist():
            assert dst.read(n)==(changes[n] if n in changes else z.read(n)),n
        dst.extractall('trial',['install.sh']+[n for n in dst.namelist() if n.startswith('stage/')])
sys.path.insert(0,str(Path('trial/stage').resolve()))
import stage as st
for n in ['boot','vendor_boot','dtbo']:
    p=Path('trial',n+'.img')
    p.write_bytes(b'x'*8192)
    identity=st.staged_identity(p)
    p.write_bytes(p.read_bytes()+bytes(8192))
    st.check_signed_prefix(p,identity,16384)
    for data in [p.read_bytes()[:-1],b'1'+bytes(16383)]:
        p.write_bytes(data)
        try:st.check_signed_prefix(p,identity,16384)
        except ValueError:continue
        raise AssertionError(n)
print(sha(dest.read_bytes()),dest)
