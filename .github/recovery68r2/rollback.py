from pathlib import Path
import tempfile,subprocess,shutil,hashlib,zipfile,os
with tempfile.TemporaryDirectory() as d:
 d=Path(d)
 with zipfile.ZipFile('Marble68r2.zip') as archive:
  script=archive.read('install.sh').decode()
  for f in ('install.sh','tools/lptools','tools/marble-tool','tools/busybox'):
   (d/Path(f).name).write_bytes(archive.read(f))
 (d/'zipstore').write_text("""#!/usr/bin/env python3
import sys,zipfile
with zipfile.ZipFile(sys.argv[1],'x',zipfile.ZIP_STORED) as z:
 for src,name in zip(sys.argv[2::2],sys.argv[3::2]):z.write(src,name)
""")
 (d/'zipstore').chmod(0o700)
 (d/'MarbleKernelBackups').mkdir()
 names=script.split('parts="')[1].split('"')[0].split()
 assert len(names)==7
 idx=script.index
 mock="""set -eo pipefail
WORK=$PWD
storage=$PWD
serial=SAMPLE
ui() { echo "$*"; }
fail() { echo "$*" >&2; exit 1; }
device() { printf '%s/%s.fixture' "$PWD" "$1"; }
size() { stat -c %s "$1"; }
sync() { true; }
"""+script[idx('parts="'):idx('started=no')]+script[idx('sum() {'):idx('size() {')]+script[idx('save_backup() {'):idx('test "$(id -u)"')]+"""
"""
 def run(code,z,slot='_a',error=None):
  result=subprocess.run(['bash','-c',mock+code],cwd=d,env=dict(os.environ,slot=slot,ZIPFILE=str(z.resolve())),text=True,capture_output=True)
  if error is not None:
   assert result.returncode and error in result.stderr,result
   print('rejected',error)
  else:assert result.returncode==0,result
 sizes={'vendor_dlkm':24576,'vendor':8192}
 for n in names:(d/(n+'.fixture')).write_bytes((n.encode()+b'-test')*512)
 (d/'targets').write_text(''.join(f'{n} {sizes.get(n,(d/(n+".fixture")).stat().st_size)} dummy\n' for n in names))
 run('save_backup',Path('Marble68r2.zip'))
 z,=(d/'MarbleKernelBackups').glob('*.zip')
 restore=script[idx('if unzip -p "$ZIPFILE" restore.txt'):idx('    option=$(choose "恢复')]+'''else exit 19; fi'''
 (d/'targets').write_text('')
 run(restore,z)
 with zipfile.ZipFile(z) as backup:
  for name in names:
   assert backup.read('images/'+name+'.img')==(d/(name+'.fixture')).read_bytes()
  bad=d/'bad.zip'
  with zipfile.ZipFile(bad,'w') as f:
   for item in backup.namelist():f.writestr(item,backup.read(item)+(b'x' if item=='images/boot.img' else b''))
 for n,size in sizes.items():(d/(n+'.fixture')).write_bytes(bytes(size))
 run(restore,z)
 print('accepted original and resized layouts, seven files verified')
 run(restore,z,'_b','another device or slot')
 run(restore,bad,error='Corrupt restore entry: boot')
 (d/'vendor.fixture').write_bytes(b'size mismatch')
 run(restore,z,error='Restore size mismatch: vendor')
