"""Rebuild an internal integration ZIP from a pinned 106 or recovery-r1 input.
Does not publish or write any partitions. Only the installer layer changes.
"""
import copy
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
LAUNCHER = 'META-INF/com/google/android/update-binary'
EXTRA = 'stage/vendor_ext106.py'
BASES = {'55d70c62ef5798f2447da03dd39be75f81bed1d56c3846635112854726865481',
         '0f74ba09dd22e04cfeec468a43f2a09c8f2a7de744329f73aaf6ebcf3c0ee598'}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def run(base, dest, trial):
    if checksum(base) not in BASES or not __debug__:
        raise ValueError('Expected pinned Marble 106 source and active checks')
    trial.mkdir()
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp, zipfile.ZipFile(base) as src:
        root=Path(tmp)
        names=src.namelist()
        assert len(names)==len(set(names)) and EXTRA not in names
        scripts=sorted(n for n in names if n.startswith('stage/'))
        assert len(scripts)==7
        src.extractall(root,scripts+['install.sh'])
        subprocess.run([sys.executable,HERE/'apply_ext106.py',root/'stage'],check=True)
        subprocess.run([sys.executable,HERE/'preflight_ext106.py',root],check=True)
        shell=(root/'install.sh').read_text()
        from boot106 import patch
        from patch107 import adjust
        shell=adjust(root,patch(shell))
        checks=''
        for n in scripts+[EXTRA]:
            data=(root/n).read_bytes()
            compile(data,n,'exec')
            checks+=f'    test "$(sum "$WORK/{n}")" = "{digest(data)}" || fail "Damaged installer: {n}"\n'
        anchor='    if ! unzip -q "$ZIPFILE" \'notices/*\''
        assert shell.count(anchor)==1
        shell=shell.replace(anchor,checks+anchor)
        subprocess.run(['sh','-n'],input=shell,text=True,check=True)
        old=digest(src.read('install.sh')).encode()+b'  install.sh\n'
        new=digest(shell.encode()).encode()+b'  install.sh\n'
        updater=src.read(LAUNCHER)
        assert updater.count(old)==1
        changes={LAUNCHER:updater.replace(old,new),'install.sh':shell.encode(),
                 'stage/stage.py':(root/'stage/stage.py').read_bytes(),EXTRA:(root/EXTRA).read_bytes()}
        temp=root/'integration.zip'
        with zipfile.ZipFile(temp,'x') as out:
            for info in src.infolist():
                n=info.filename
                out.writestr(copy.copy(info),changes[n] if n in changes else src.read(n))
            item=copy.copy(src.getinfo('stage/stage.py'))
            item.filename=EXTRA
            out.writestr(item,changes[EXTRA])
        with zipfile.ZipFile(temp) as checked:
            assert checked.namelist()==names+[EXTRA]
            assert checked.testzip() is None
            for n in checked.namelist():
                assert checked.read(n)==(changes[n] if n in changes else src.read(n)),n
                if n in names:
                    assert checked.getinfo(n).compress_type==src.getinfo(n).compress_type
            for n in ['install.sh','tools/busybox','tools/marble-tool','tools/lptools','tools/zipstore']:
                assert (digest(checked.read(n))+'  '+Path(n).name+'\n').encode() in checked.read(LAUNCHER)
            checked.extractall(trial,scripts+[EXTRA,'install.sh'])
        harness='fail(){ exit 33; }\n'+shell[shell.index('sum() {'):shell.index('zipsum() {')]+checks
        def verify(folder):
            return subprocess.run(['sh'],input=harness,text=True,env={'WORK':str(folder),'PATH':'/usr/bin:/bin'}).returncode
        assert verify(trial)==0
        (root/EXTRA).write_bytes(b'changed')
        assert verify(root)==33
        import os
        os.link(temp,dest)
        print('Verified installer, corruption rejection and unchanged payloads:',len(names)-3)
        print(checksum(dest),dest.name)

if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
