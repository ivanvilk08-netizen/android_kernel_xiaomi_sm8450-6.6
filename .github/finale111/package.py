"""Bind the staged installer to this run and keep all validated binary payloads."""
from pathlib import Path
import copy,hashlib,zipfile,sys,json,subprocess,os
if not __debug__: raise RuntimeError('Assertions required')
base=Path('../recovery68r2/Marble107-AVB-Rehearsal.zip')
dest=Path('Marble111-6.6.167-Finale.zip')
def sha(data): return hashlib.sha256(data).hexdigest()
def bind(data,token,value):
    assert data.count(token)==1
    return data.replace(token,value.encode())
stub='META-INF/com/google/android/update-binary'
with zipfile.ZipFile(base) as z:
    assert len(set(z.namelist()))==len(z.namelist())
    config=json.loads(z.read('profile.json'))
    assert config['patch_overlay_commit']==os.environ['BUILD_SHA']
    assert str(config['developer_actions_run'])==os.environ['BUILD_ID']
    assert sha(z.read('stage/stage.py'))=='5b44ed51f746eed18971529bd0d5febfd8bb330018c5e112495de8eafc893fc4'
    stage=bind(Path('combined_stage.py').read_bytes(),b'__PROFILE111__',sha(z.read('profile.json')))
    compile(stage,'stage.py','exec')
    shell=bind(Path('combined.sh').read_bytes(),b'__STAGE111__',sha(stage))
    subprocess.run(['sh','-n'],input=shell,check=True)
    old=sha(z.read('install.sh')).encode()+b'  install.sh'
    assert z.read(stub).count(old)==1
    launcher=z.read(stub)
    for marker in [b'Marble 6.6.167 / 106 - starting',b'Marble 106 installer exit',b'/tmp/Marble106-']:
        assert launcher.count(marker)==1
        launcher=launcher.replace(marker,marker.replace(b'106',b'111'))
    changes={stub:launcher.replace(old,sha(shell).encode()+b'  install.sh'),'stage/stage.py':stage,'install.sh':shell}
    assert len({sha(z.read('kernels/'+v)) for v in ('nova','rootless')})==2
    for name in z.namelist():
        if name.startswith('stage/'):
            data=changes[name] if name in changes else z.read(name)
            assert sha(data).encode() in shell,name
    z.extractall('trial',[n for n in z.namelist() if n.startswith('stage/')])
    Path('trial/stage/stage.py').write_bytes(stage)
    Path('trial/install.sh').write_bytes(shell)
    sys.path.insert(0,str(Path('trial/stage').resolve()))
    from inventory import report
    notes=report(base)
    with zipfile.ZipFile(dest,'w') as dst:
        for entry in z.infolist():
            n=entry.filename
            dst.writestr(copy.copy(entry),changes[n] if n in changes else z.read(n))
        entry=zipfile.ZipInfo('notices/Marble-111.md',(2027,1,1,0,0,0))
        dst.writestr(entry,notes)
    with zipfile.ZipFile(dest) as dst:
        assert dst.namelist()==z.namelist()+['notices/Marble-111.md']
        assert dst.read('notices/Marble-111.md')==notes
        for n in z.namelist():
            assert dst.read(n)==(changes[n] if n in changes else z.read(n)),n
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
