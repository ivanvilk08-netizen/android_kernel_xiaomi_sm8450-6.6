from pathlib import Path
import tempfile,subprocess,re,sys,zipfile
import space73
if len(sys.argv)>1:
 with zipfile.ZipFile(sys.argv[1]) as z:
  stage=z.read("stage/stage.py").decode()
  sh=z.read("install.sh").decode()
else:
 stage=space73.stage(Path('oldstage.py').read_text())
 sh=space73.shell(Path('oldinstall.sh').read_text())
compile(stage,'stage','exec')
MiB=1048576
def avb(*args):return int(args[args.index('--partition_size')+1])-69632
exec(stage[stage.index('def minimum_hash_partition_size'):stage.index('def stage(')])
class D: hash_algorithm='sha256'
def reject(f):
 try:f()
 except ValueError:return
 raise AssertionError("Invalid LP budget accepted")
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 def capture(v,slot='_a',group='_a'):
  (d/'lp-device').write_text(slot+' 9663676416\n')
  (d/'lp-space').write_text('Best group seems to be qti_dynamic_partitions'+group+'\nFree space: '+str(v)+'\n')
 def plan(growth,raw=1500*MiB):return vendor_plan(d,raw,1602580480,growth,D())
 capture(2151968768)
 assert vendor_donor_size(1500*MiB,1602580480,2940928,D())==1599434752
 assert plan(2940928)==1602580480 and plan(3145728)==1602580480
 capture(0)
 assert plan(2940928)==1599434752
 reject(lambda:plan(2940928,1602580480-131072))
 capture(2*MiB,'_b','_b')
 assert plan(2940928)==1602580480-MiB
 capture(2940928)
 assert plan(2940928)==1602580480
 capture(12*MiB,'_a','_b');reject(lambda:plan(2940928))
 for v in ['-5','oops','1099511627776','0\nFree space: 12']:
  capture(v);reject(lambda:plan(2940928))
 assert plan(0)==1602580480
 capture(2151968768)
 (d/'super').touch()
 (d/'partitions').write_text('vendor 1602580480 test\nvendor_dlkm 29564928 test\n')
 (d/'vendor.img').touch()
 (d/'vendor.img').open('wb').truncate(1602580480)
 mock=r'''
WORK=$PWD
storage_stage=$PWD
physical=$PWD
mode=install
slot=_a
staged_mode=overwrite-vendor
want_vendor=1602580480
want=32505856
ui(){ echo "$*"; }
fail(){ echo "$*" >&2; exit 1; }
lp(){ test "$1" = free || exit 25; cat lp-space; }
device(){ echo "$1"; }
size(){ awk -v n="$1" '$1==n{print $2}' partitions; }
blockdev(){ echo "$ro"; }
'''+sh[sh.index('sum() {'):sh.index('size() {')]+sh[sh.index('capture_space() {'):sh.index('show_space() {')]+sh[sh.index('resize_vendor() {'):sh.index('save_backup() {')]
 def test(code,err=None):
  r=subprocess.run(['bash','-c',mock+'\n'+code],cwd=d,text=True,capture_output=True)
  assert (r.returncode==0 if not err else r.returncode==1 and err in r.stderr),r
 test('ro=0; check_resize_plan; resize_vendor')
 test('ro=1; check_resize_plan','cannot write super')
 test('ro=1; want=29564928; check_resize_plan')
 test('lp(){ echo changed; }; ro=0; check_resize_plan','allocation changed')
 print('Marble 71 screenshot regression, exact fit, partial space, full super, slots, read-only and changed metadata passed')
