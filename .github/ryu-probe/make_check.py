"""Derive a rehearsal-only archive from the checksum-pinned RC2 artifact."""
import sys,hashlib,zipfile,subprocess,re,copy
from pathlib import Path
src=Path(sys.argv[1])
dest=Path('Marble111.1-RYU-EU261230-CHECK-ONLY.zip')
with src.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()=='787bb5f9b1da21df884f3374e0fc3a4d4b208c0b38db363d8550a10bfb27deb9'
def sha(b):return hashlib.sha256(b).hexdigest()
stub='META-INF/com/google/android/update-binary'
with zipfile.ZipFile(src) as z:
    a=z.read('stage/apply.py').decode()
    def section(x,y):return a[a.index(x):a.index(y,a.index(x))]
    py='"""Read-only preflight and scratch build of RC2. No installation mode."""\n'
    py+=section('import os,','def flush(')+section('def img(', '    def __init__')
    py+='''    def __init__(self,source,tmp,meta):
        self.src,self.tmp,self.meta=source,tmp,meta
        self.inputs=meta['inputs']
        self.files={}
'''
    py+=section('    @contextlib.contextmanager','    def checkheader').replace('write=False,','').replace('os.O_RDWR|os.O_EXCL if write else os.O_RDONLY','os.O_RDONLY').replace("'r+b' if write else 'rb'","'rb'")
    py+='''    def original(self):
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
'''
    py+=section('    def stage(self,z):','    def save(self):')
    py+='''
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
            ctx.check_source_after=ctx.original()
    print('PASS',mode,'No flash. Boot not tested.',flush=True)
'''.replace('ctx.check_source_after=ctx.original()', 'ctx.original()')
    compile(py,'probe.py','exec')
    for bad in ['O_RDWR','O_WRONLY','def install','def restore','def switch','def rollback','self.super.write','r+b']:assert bad not in py
    s=z.read('install.sh').decode()
    def part(x,y):return s[s.index(x):s.index(y,s.index(x))]
    shell='''#!/system/bin/sh
set -o pipefail
umask 077
physical=/dev/block/by-name
mountinfo=/proc/self/mountinfo
meta_mounted=no
runtime_stage=
'''+part('ui() {','ui "Marble')+'''ui "Marble 111.1 EU261230 / CHECK ONLY / БЕЗ ПРОШИВКИ"
fail() {
    ui "STOP: $1"
    ui "No partition images written. Разделы не прошивались."
    exit 1
}
cleanup() {
    if test "$meta_mounted" = yes; then umount "$WORK/metadata" || true; fi
    if test -n "$runtime_stage"; then
        if grep -F " $runtime_stage/" "$mountinfo" >/dev/null; then
            ui "Temporary mount still active. Cleanup skipped."
        else
            rm -rf -- "$runtime_stage"
        fi
    fi
}
trap cleanup EXIT
'''+part('mkdir "$WORK/bin"','zipsum() {')+part('size() {','logical() {')+part('metadata_path() {','serial=$(getprop')+part('metadata=$(readlink','test "$(df -Pk')+'''
case "$(choose 'Check only / Без прошивки' 'Quick / Проверить исходные разделы' 'Build in temporary files / Пробная сборка')" in
    up) mode=quick;;
    down)
        case "$(choose 'Build only / Без записи' 'Rootless' 'Nova')" in
            up) mode=rootless;;
            down) mode=nova;;
            *) fail "Cancelled";;
        esac;;
    *) fail "Cancelled";;
esac
free=$(df -Pk "$runtime_stage" | awk 'END{print $4}')
case "$free" in ''|*[!0-9]*) fail "Free space unknown";; esac
test "$free" -ge 262144 || fail "Quick check requires 256 MiB free"
test "$mode" = quick || test "$free" -ge 4718592 || fail "Scratch build requires 4.5 GiB free"
'''+part('unzip -p "$ZIPFILE" checks.sha256','guard() {')+'''
snapshot_idle || fail "OTA state changed"
ui "Checking $mode. No flash. Please wait."
marble-python "$runtime_stage/stage/probe.py" "$ZIPFILE" "$runtime_stage" "$mode" 2>&1 | while IFS= read -r line; do ui "$line"; done || fail "Check failed"
snapshot_idle || fail "OTA state changed"
ui "PASS $mode / Проверка завершена. Ядро и TWRP не изменены."
exit 0
'''
    for bad in ['lp unmap','apply.py','started=yes','lptools','run_eu','dd of=']:assert bad not in shell
    sums=z.read('checks.sha256')
    new=sums.replace((sha(z.read('stage/apply.py'))+'  stage/apply.py').encode(),(sha(py.encode())+'  stage/probe.py').encode())
    assert new!=sums and sha(sums) in shell
    shell=shell.replace(sha(sums),sha(new)).encode()
    subprocess.run(['sh','-n'],input=shell,check=True)
    old=sha(z.read('install.sh')).encode()+b'  install.sh'
    assert z.read(stub).count(old)==1
    changes={'install.sh':shell,'checks.sha256':new,stub:z.read(stub).replace(old,sha(shell).encode()+b'  install.sh')}
    with zipfile.ZipFile(dest,'w') as out:
        for i in z.infolist():
            info=copy.copy(i)
            n=i.filename
            if n=='stage/apply.py':
                info.filename='stage/probe.py'
                out.writestr(info,py.encode())
            else:out.writestr(info,changes[n] if n in changes else z.read(i))
with zipfile.ZipFile(dest) as out:
    assert not out.testzip() and 'stage/apply.py' not in out.namelist()
    assert len(set(out.namelist()))==len(out.namelist())
    for line in out.read('checks.sha256').decode().splitlines():
        h,n=line.split('  ',1)
        assert sha(out.read(n))==h,n
    assert (sha(out.read('install.sh'))+'  install.sh').encode() in out.read(stub)
assert dest.stat().st_size<294000000
with dest.open('rb') as f:print(dest,dest.stat().st_size,hashlib.file_digest(f,'sha256').hexdigest())
