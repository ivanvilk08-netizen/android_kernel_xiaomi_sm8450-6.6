import zipfile,hashlib,copy,subprocess
from pathlib import Path
src=Path('Marble111.1-RYU-EU261230-CHECK-ONLY.zip')
out=Path('Marble111.1-RYU-EU261230-Stream-CHECK-ONLY.zip')
root=Path(__file__).parent
def sha(data):return hashlib.sha256(data).hexdigest()
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert digest(src)=='cbb5def1559539da69438c2247f618c785752bda7b14c25c1227c0ac42a3d5f3'
stub='META-INF/com/google/android/update-binary'
with zipfile.ZipFile(src) as z, zipfile.ZipFile(out,'w') as result:
    updates={'stage/'+n+'.py':(root/(n+'2.py')).read_bytes() for n in ('rebuild','probe')}
    updates['stage/stream.py']=(root/'stream.py').read_bytes()
    updates['runtime/bin/marble-erofs']=Path('marble-erofs').read_bytes()
    updates['runtime/bin/marble-vendor']=b'#!/system/bin/sh\nexec "$MARBLE_RUNTIME/lib/ld-linux-aarch64.so.1" --library-path "$MARBLE_RUNTIME/lib" "$MARBLE_RUNTIME/bin/marble-erofs" --workers=2 "$@"\n'
    checks=z.read('checks.sha256').decode()
    for n,b in updates.items():
        if n.endswith('.py'):compile(b,n,'exec')
        elif n.endswith('marble-vendor'):subprocess.run(['sh','-n'],input=b,check=True)
        else:assert b.startswith(b'\x7fELF') and b[18:20]==b'\xb7\x00'
        if n in z.namelist():
            old=sha(z.read(n))+'  '+n
            assert checks.count(old)==1
            checks=checks.replace(old,sha(b)+'  '+n)
        else:checks+=sha(b)+'  '+n+'\n'
    updates['checks.sha256']=checks.encode()
    shell=z.read('install.sh').decode().replace('4718592','2097152').replace('4.5 GiB','2 GiB').replace('EU261230 / CHECK ONLY','EU261230 STREAM / CHECK ONLY')
    assert '2097152' in shell and '4.5 GiB' not in shell
    shell=shell.replace('marble-python mkfs.erofs lz4 openssl','marble-python mkfs.erofs marble-vendor lz4 openssl')
    updates['install.sh']=shell.replace(sha(z.read('checks.sha256')),sha(checks.encode())).encode()
    subprocess.run(['sh','-n'],input=updates['install.sh'],check=True)
    old=sha(z.read('install.sh')).encode()+b'  install.sh'
    assert z.read(stub).count(old)==1
    updates[stub]=z.read(stub).replace(old,sha(updates['install.sh']).encode()+b'  install.sh')
    for i in z.infolist():
        n=i.filename
        result.writestr(copy.copy(i),updates[n] if n in updates else z.read(i))
    for name in ('stage/stream.py','runtime/bin/marble-erofs','runtime/bin/marble-vendor','notices/erofs-source.tar.gz','notices/compile.sh'):
        i=copy.copy(z.getinfo('stage/probe.py'))
        i.filename=name
        result.writestr(i,updates[name] if name in updates else (root/'compile.sh').read_bytes() if name.endswith('.sh') else Path('erofs-source.tar.gz').read_bytes())
with zipfile.ZipFile(out) as z:
    assert not z.testzip() and 'stage/apply.py' not in z.namelist()
    assert len(z.namelist())==len(set(z.namelist()))
    for line in z.read('checks.sha256').decode().splitlines():
        h,n=line.split('  ',1)
        assert sha(z.read(n))==h,n
    assert (sha(z.read('install.sh'))+'  install.sh').encode() in z.read(stub)
    assert sha(z.read('checks.sha256')).encode() in z.read('install.sh')
assert out.stat().st_size<=294000000
print('Stream ZIP',out.stat().st_size,digest(out))
