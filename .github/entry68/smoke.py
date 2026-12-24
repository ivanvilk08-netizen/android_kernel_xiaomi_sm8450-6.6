"""Run only inside a disposable, device-free CI chroot."""
from pathlib import Path
import tempfile, subprocess, zipfile, shutil, os

def run(root,expected,archive='/input with spaces.zip',fd=11):
    logs=root/'data/media/0/Download'
    before=set(logs.glob('*.log'))
    args=['chroot',str(root),'/updater','3',str(fd),archive]
    result=subprocess.run(['bash','-c',f'exec {fd}>&1; exec "$@"','test',*args],capture_output=True,timeout=25)
    text=result.stdout.decode(errors='replace')
    print(text.strip(),result.stderr.decode(errors='replace')[:400],flush=True)
    assert result.returncode==1 and expected in text and '68r1 - starting' in text
    assert not list((root/'tmp').glob('marble-install.*'))
    new=set(logs.glob('*.log'))-before
    if logs.is_dir():
        assert len(new)==1
        data=new.pop().read_text(errors='replace')
        assert expected in data and 'installer exit 1' in data
    else:
        assert expected in next((root/'tmp').glob('*.log')).read_text(errors='replace')

with tempfile.TemporaryDirectory() as td:
    r=Path(td)
    for d in ('tmp','sbin','dev','data/media/0/Download'):
        (r/d).mkdir(parents=True,exist_ok=True)
    (r/'dev/null').touch()
    shutil.copy('updater',r/'updater')
    shutil.copy('Marble68r1.zip',r/'input with spaces.zip')
    with zipfile.ZipFile(r/'bad.zip','w') as bad,zipfile.ZipFile('Marble68r1.zip') as good:
        for path in ('install.sh','tools/zipstore','tools/marble-tool','tools/lptools'):
            bad.writestr(path,good.read(path)+(b'#ch\n' if path=='install.sh' else b''))
    run(r,'ZIP cannot be read','/missing.zip')
    run(r,'Startup file verification failed','/bad.zip')
    run(r,'Recovery getprop is unavailable',fd=3)
    # No Android shell, no unzip or BusyBox on PATH. The property fixture uses
    # a separate interpreter. No real block devices exist in this test.
    shutil.copy('busybox',r/'sbin/busybox')
    (r/'sbin/busybox').chmod(0o755)
    prop=r/'sbin/getprop'
    def properties(slot,sku,lock):
        prop.write_text("""#!/sbin/busybox sh
case "$1" in
 ro.boot.slot) echo """+slot+""";;
 ro.product.device) echo """+sku+""";;
 ro.boot.flash.locked) echo """+lock+""";;
 ro.boot.serialno) echo TESTONLY;;
esac
""")
        prop.chmod(0o755)
    properties('a','different','0')
    run(r,'Unsupported device different')
    properties('b','marble','1')
    run(r,'Unlocked bootloader required')
    properties('a','marble','0')
    run(r,'Cannot inspect physical super')
    shutil.rmtree(r/'data')
    shutil.rmtree(r/'tmp')
    (r/'tmp').mkdir()
    run(r,'Cannot inspect physical super')
    print('All early failures visible. Temporary and persistent logs verified.')
